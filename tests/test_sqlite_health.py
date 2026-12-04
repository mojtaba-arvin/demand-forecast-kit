from __future__ import annotations

import sqlite3
import struct
import sys
from pathlib import Path

import pytest

from demand_forecast_kit.sqlite_health import (
    PROCESS_SQLITE_METRICS,
    _read_wal_index_checkpoint_state,
    collect_database_health,
    collect_sqlite_status,
    tracked_connection,
)


def _write_wal_index_files(
    tmp_path: Path,
    *,
    mx_frame: int = 0,
    n_backfill: int = 0,
    n_backfill_attempted: int = 0,
    corrupt_headers: bool = False,
    different_headers: bool = False,
    big_end_cksum: bool = False,
) -> tuple[Path, Path]:
    database = tmp_path / "synthetic.sqlite"
    page_size = 4096
    salt = b"12345678"
    wal_header = bytearray(32)
    magic = 0x377F0683 if big_end_cksum else 0x377F0682
    struct.pack_into(">III", wal_header, 0, magic, 3007000, page_size)
    wal_header[16:24] = salt
    wal_path = Path(f"{database}-wal")
    wal_path.write_bytes(bytes(wal_header) + bytes(mx_frame * (24 + page_size)))

    native_endian = "<" if sys.byteorder == "little" else ">"

    def make_header(change: int) -> bytearray:
        header = bytearray(48)
        struct.pack_into(f"{native_endian}I", header, 0, 3007000)
        struct.pack_into(f"{native_endian}I", header, 8, change)
        header[12] = 1
        header[13] = 1 if big_end_cksum else 0
        struct.pack_into(f"{native_endian}H", header, 14, page_size)
        struct.pack_into(f"{native_endian}I", header, 16, mx_frame)
        header[32:40] = salt
        checksum_1 = 0
        checksum_2 = 0
        checksum_endian = "big" if big_end_cksum else "little"
        for position in range(0, 40, 8):
            word_1 = int.from_bytes(header[position : position + 4], checksum_endian)
            word_2 = int.from_bytes(header[position + 4 : position + 8], checksum_endian)
            checksum_1 = (checksum_1 + word_1 + checksum_2) & 0xFFFFFFFF
            checksum_2 = (checksum_2 + word_2 + checksum_1) & 0xFFFFFFFF
        struct.pack_into(f"{native_endian}I", header, 40, checksum_1)
        struct.pack_into(f"{native_endian}I", header, 44, checksum_2)
        return header

    first_header = make_header(1)
    second_header = make_header(2 if different_headers else 1)
    if corrupt_headers:
        first_header[40] ^= 1
        second_header[40] ^= 1
    shm = bytearray(136)
    shm[:48] = first_header
    shm[48:96] = second_header
    struct.pack_into(f"{native_endian}I", shm, 96, n_backfill)
    struct.pack_into(f"{native_endian}I", shm, 128, n_backfill_attempted)
    shm_path = Path(f"{database}-shm")
    shm_path.write_bytes(shm)
    return database, shm_path


def test_wal_index_reader_handles_absent_and_empty_wal_files(tmp_path: Path) -> None:
    absent = tmp_path / "absent.sqlite"
    assert _read_wal_index_checkpoint_state(absent)["probe_mode"] == "wal_file_absent"

    empty = tmp_path / "empty.sqlite"
    Path(f"{empty}-wal").touch()
    assert _read_wal_index_checkpoint_state(empty)["probe_mode"] == "wal_file_empty"


@pytest.mark.parametrize(
    ("wal_bytes", "expected_reason"),
    [
        (b"short", "wal_header_incomplete"),
        (struct.pack(">III", 0, 3007000, 4096) + bytes(20), "wal_header_unsupported"),
        (
            struct.pack(">III", 0x377F0682, 3007000, 1234) + bytes(20),
            "wal_page_size_invalid",
        ),
    ],
)
def test_wal_index_reader_rejects_invalid_wal_headers(
    tmp_path: Path, wal_bytes: bytes, expected_reason: str
) -> None:
    database = tmp_path / "invalid.sqlite"
    Path(f"{database}-wal").write_bytes(wal_bytes)
    assert _read_wal_index_checkpoint_state(database)["reason"] == expected_reason


def test_wal_index_reader_rejects_missing_or_invalid_shared_memory_index(
    tmp_path: Path,
) -> None:
    database = tmp_path / "missing.sqlite"
    wal_header = struct.pack(">III", 0x377F0682, 3007000, 4096) + bytes(20)
    Path(f"{database}-wal").write_bytes(wal_header)
    assert _read_wal_index_checkpoint_state(database)["reason"] == "wal_index_missing"

    invalid_directory = tmp_path / "invalid"
    invalid_directory.mkdir()
    invalid_database, _ = _write_wal_index_files(invalid_directory, corrupt_headers=True)
    assert _read_wal_index_checkpoint_state(invalid_database)["reason"] == (
        "wal_index_header_invalid"
    )


@pytest.mark.parametrize(
    ("n_backfill", "n_backfill_attempted"),
    [(1, 0), (0, 1)],
)
def test_wal_index_reader_rejects_invalid_checkpoint_progress(
    tmp_path: Path, n_backfill: int, n_backfill_attempted: int
) -> None:
    database, _ = _write_wal_index_files(
        tmp_path, n_backfill=n_backfill, n_backfill_attempted=n_backfill_attempted
    )
    assert _read_wal_index_checkpoint_state(database)["reason"] == (
        "wal_checkpoint_progress_invalid"
    )


def test_wal_index_reader_supports_big_endian_checksums(tmp_path: Path) -> None:
    database, _ = _write_wal_index_files(tmp_path, mx_frame=1, big_end_cksum=True)
    result = _read_wal_index_checkpoint_state(database)
    assert result["available"] is True
    assert result["log_frames"] == 1


def test_wal_index_reader_selects_newer_valid_header(tmp_path: Path) -> None:
    database, _ = _write_wal_index_files(tmp_path, mx_frame=1, different_headers=True)
    result = _read_wal_index_checkpoint_state(database)
    assert result["available"] is True
    assert result["probe_mode"] == "wal_index_read"
    assert result["log_frames"] == 1


def test_wal_index_reader_reports_unstable_and_unreadable_snapshots(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database, shm_path = _write_wal_index_files(tmp_path)
    original_read_bytes = Path.read_bytes
    calls = 0

    def unstable_read(path: Path) -> bytes:
        nonlocal calls
        data = original_read_bytes(path)
        if path == shm_path:
            calls += 1
            changed = bytearray(data)
            changed[0] ^= calls & 1
            return bytes(changed)
        return data

    monkeypatch.setattr(Path, "read_bytes", unstable_read)
    assert _read_wal_index_checkpoint_state(database)["reason"] == "wal_index_unstable"

    def unreadable_read(path: Path) -> bytes:
        if path == shm_path:
            raise OSError("unreadable")
        return original_read_bytes(path)

    monkeypatch.setattr(Path, "read_bytes", unreadable_read)
    assert _read_wal_index_checkpoint_state(database)["reason"] == "wal_index_unreadable"


def test_checkpoint_probe_metrics_include_zero_counters_and_record_failures() -> None:
    PROCESS_SQLITE_METRICS.reset()
    PROCESS_SQLITE_METRICS.checkpoint_probe("operations", busy=False, failed=False)
    initial = PROCESS_SQLITE_METRICS.snapshot()["operations"]["counters"]
    assert initial == {
        "checkpoint_probe_busy": 0,
        "checkpoint_probe_errors": 0,
        "checkpoint_probes": 1,
    }

    PROCESS_SQLITE_METRICS.checkpoint_probe("operations", busy=True, failed=True)
    counters = PROCESS_SQLITE_METRICS.snapshot()["operations"]["counters"]
    assert counters["checkpoint_probes"] == 2
    assert counters["checkpoint_probe_busy"] == 1
    assert counters["checkpoint_probe_errors"] == 1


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
