from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from demand_forecast_kit.sqlite_health import (
    PROCESS_SQLITE_METRICS,
    collect_database_health,
    collect_sqlite_status,
    tracked_connection,
)


def test_wal_health_snapshot_does_not_checkpoint_or_modify_database(tmp_path: Path) -> None:
    database = tmp_path / "operations.sqlite"
    writer = sqlite3.connect(database)
    writer.execute("PRAGMA journal_mode=WAL")
    writer.execute("CREATE TABLE events (event_id INTEGER PRIMARY KEY, payload TEXT NOT NULL)")
    writer.executemany(
        "INSERT INTO events(payload) VALUES (?)",
        [(f"event-{index}",) for index in range(20)],
    )
    writer.commit()
    wal_path = Path(f"{database}-wal")
    wal_bytes_before = wal_path.stat().st_size
    database_mtime_before = database.stat().st_mtime_ns
    wal_mtime_before = wal_path.stat().st_mtime_ns
    PROCESS_SQLITE_METRICS.reset()

    snapshot = collect_database_health(database, "operations")

    assert snapshot["journal_mode"] == "wal"
    assert snapshot["database_bytes"] > 0
    assert snapshot["wal_bytes"] == wal_bytes_before
    assert snapshot["checkpoint"]["available"] is True
    assert snapshot["checkpoint"]["probe_mode"] == "wal_index_read"
    assert snapshot["checkpoint"]["busy"] is None
    assert snapshot["checkpoint"]["busy_available"] is False
    assert snapshot["checkpoint"]["checkpoint_incomplete"] is False
    assert snapshot["checkpoint"]["pending_frames"] == (
        snapshot["checkpoint"]["log_frames"] - snapshot["checkpoint"]["checkpointed_frames"]
    )
    counters = PROCESS_SQLITE_METRICS.snapshot()["operations"]["counters"]
    assert counters["checkpoint_probes"] == 1
    assert counters["checkpoint_probe_errors"] == 0
    assert wal_path.stat().st_size == wal_bytes_before
    assert database.stat().st_mtime_ns == database_mtime_before
    assert wal_path.stat().st_mtime_ns == wal_mtime_before
    writer.close()


def test_non_wal_database_reports_checkpoint_as_not_applicable(tmp_path: Path) -> None:
    database = tmp_path / "runs.sqlite"
    with sqlite3.connect(database) as connection:
        connection.execute("CREATE TABLE runs (run_id INTEGER PRIMARY KEY)")

    snapshot = collect_database_health(database, "runs")

    assert snapshot["journal_mode"] != "wal"
    assert snapshot["checkpoint"] == {"available": False, "reason": "wal_not_enabled"}


def test_tracked_connections_count_commits_rollbacks_and_busy_errors(tmp_path: Path) -> None:
    PROCESS_SQLITE_METRICS.reset()
    database = tmp_path / "operations.sqlite"
    with sqlite3.connect(database) as connection:
        connection.execute(
            "CREATE TABLE events (event_id INTEGER PRIMARY KEY, payload TEXT NOT NULL)"
        )

    with tracked_connection(database, "operations") as connection:
        connection.execute("INSERT INTO events(payload) VALUES ('committed')")

    with (
        pytest.raises(RuntimeError, match="force rollback"),
        tracked_connection(database, "operations") as connection,
    ):
        connection.execute("INSERT INTO events(payload) VALUES ('rolled back')")
        raise RuntimeError("force rollback")

    blocker = sqlite3.connect(database, timeout=0.1)
    blocker.execute("BEGIN IMMEDIATE")
    try:
        with (
            pytest.raises(sqlite3.OperationalError, match="locked"),
            tracked_connection(database, "operations", timeout=0.01) as connection,
        ):
            connection.execute("INSERT INTO events(payload) VALUES ('busy')")
    finally:
        blocker.rollback()
        blocker.close()

    metrics = PROCESS_SQLITE_METRICS.snapshot()["operations"]
    counters = metrics["counters"]
    assert counters["connections_opened"] == 3
    assert counters["transactions_committed"] == 1
    assert counters["transactions_rolled_back"] == 2
    assert counters["busy_errors"] == 1
    assert metrics["transaction_duration_seconds"]["count"] == 3
    assert metrics["connection_duration_seconds"]["count"] == 3


def test_status_is_tenant_neutral_and_only_lists_known_database_roles(tmp_path: Path) -> None:
    with sqlite3.connect(tmp_path / "runs.sqlite") as connection:
        connection.execute("CREATE TABLE runs (run_id INTEGER PRIMARY KEY)")
    with sqlite3.connect(tmp_path / "operations.sqlite") as connection:
        connection.execute("CREATE TABLE operations (operation_id INTEGER PRIMARY KEY)")
    with sqlite3.connect(tmp_path / "tenant-private.sqlite") as connection:
        connection.execute("CREATE TABLE private_data (value TEXT)")

    status = collect_sqlite_status(tmp_path)

    assert status["read_only"] is True
    assert status["tenant_labels_included"] is False
    assert {item["database"] for item in status["databases"]} == {"runs", "operations"}
    assert "tenant-private" not in str(status)
