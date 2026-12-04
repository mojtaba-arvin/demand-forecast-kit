"""Read-only SQLite file health and bounded process-local transaction telemetry."""

from __future__ import annotations

import sqlite3
import time
from collections import defaultdict
from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from typing import Any


class SQLiteProcessMetrics:
    """Bounded process-local counters; never attach tenant or SQL-value labels."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._counters: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        self._durations: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0, float("inf"), 0.0])
        self._connection_durations: dict[str, list[float]] = defaultdict(
            lambda: [0.0, 0.0, float("inf"), 0.0]
        )

    @staticmethod
    def _is_busy(error: BaseException) -> bool:
        return isinstance(error, sqlite3.OperationalError) and any(
            marker in str(error).lower() for marker in ("locked", "busy")
        )

    def connection_opened(self, role: str) -> None:
        with self._lock:
            self._counters[role]["connections_opened"] += 1

    def connection_failed(self, role: str, error: BaseException) -> None:
        with self._lock:
            self._counters[role]["connections_failed"] += 1
            if self._is_busy(error):
                self._counters[role]["busy_errors"] += 1

    def transaction_finished(
        self,
        role: str,
        duration_seconds: float,
        *,
        outcome: str,
        error: BaseException | None = None,
    ) -> None:
        with self._lock:
            self._counters[role][f"transactions_{outcome}"] += 1
            if error is not None:
                self._counters[role]["operation_errors"] += 1
                if self._is_busy(error):
                    self._counters[role]["busy_errors"] += 1
            values = self._durations[role]
            values[0] += 1.0
            values[1] += duration_seconds
            values[2] = min(values[2], duration_seconds)
            values[3] = max(values[3], duration_seconds)

    def operation_failed(self, role: str, error: BaseException) -> None:
        with self._lock:
            self._counters[role]["operation_errors"] += 1
            if self._is_busy(error):
                self._counters[role]["busy_errors"] += 1

    def connection_closed(self, role: str, duration_seconds: float) -> None:
        with self._lock:
            values = self._connection_durations[role]
            values[0] += 1.0
            values[1] += duration_seconds
            values[2] = min(values[2], duration_seconds)
            values[3] = max(values[3], duration_seconds)

    def checkpoint_probe(self, role: str, *, busy: bool = False, failed: bool = False) -> None:
        with self._lock:
            self._counters[role]["checkpoint_probes"] += 1
            if busy:
                self._counters[role]["checkpoint_probe_busy"] += 1
            if failed:
                self._counters[role]["checkpoint_probe_errors"] += 1

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            roles = sorted(
                set(self._counters) | set(self._durations) | set(self._connection_durations)
            )
            result: dict[str, Any] = {}
            for role in roles:
                values = self._durations.get(role, [0.0, 0.0, float("inf"), 0.0])
                connection_values = self._connection_durations.get(
                    role, [0.0, 0.0, float("inf"), 0.0]
                )
                result[role] = {
                    "counters": dict(sorted(self._counters.get(role, {}).items())),
                    "transaction_duration_seconds": {
                        "count": int(values[0]),
                        "sum": values[1],
                        "min": values[2] if values[0] else None,
                        "max": values[3] if values[0] else None,
                    },
                    "connection_duration_seconds": {
                        "count": int(connection_values[0]),
                        "sum": connection_values[1],
                        "min": connection_values[2] if connection_values[0] else None,
                        "max": connection_values[3] if connection_values[0] else None,
                    },
                }
            return result

    def reset(self) -> None:
        """Reset metrics for deterministic tests; not exposed through the HTTP API."""
        with self._lock:
            self._counters.clear()
            self._durations.clear()
            self._connection_durations.clear()


PROCESS_SQLITE_METRICS = SQLiteProcessMetrics()


def _pragma_scalar(connection: sqlite3.Connection, statement: str) -> Any:
    row = connection.execute(statement).fetchone()
    if row is None:
        raise sqlite3.DatabaseError("SQLite metadata pragma returned no row")
    return row[0]


@contextmanager
def tracked_connection(
    database: str | Path,
    role: str,
    *,
    timeout: float = 15.0,
    setup_sql: tuple[str, ...] = (),
) -> Generator[sqlite3.Connection]:
    """Open a row-mapped connection and record commit/rollback/error timings."""
    started = time.perf_counter()
    try:
        connection = sqlite3.connect(str(database), timeout=timeout)
    except sqlite3.Error as exc:
        PROCESS_SQLITE_METRICS.connection_failed(role, exc)
        raise
    PROCESS_SQLITE_METRICS.connection_opened(role)
    connection.row_factory = sqlite3.Row
    transaction_started = False
    failure_recorded = False
    try:
        for statement in setup_sql:
            connection.execute(statement)
        with connection:
            try:
                yield connection
            except Exception as exc:
                transaction_started = connection.in_transaction
                if transaction_started:
                    PROCESS_SQLITE_METRICS.transaction_finished(
                        role,
                        time.perf_counter() - started,
                        outcome="rolled_back",
                        error=exc,
                    )
                else:
                    PROCESS_SQLITE_METRICS.operation_failed(role, exc)
                failure_recorded = True
                raise
            else:
                transaction_started = connection.in_transaction
        if transaction_started:
            PROCESS_SQLITE_METRICS.transaction_finished(
                role, time.perf_counter() - started, outcome="committed"
            )
    except Exception as exc:
        if not failure_recorded:
            if transaction_started:
                PROCESS_SQLITE_METRICS.transaction_finished(
                    role,
                    time.perf_counter() - started,
                    outcome="rolled_back",
                    error=exc,
                )
            else:
                PROCESS_SQLITE_METRICS.operation_failed(role, exc)
        raise
    finally:
        connection.close()
        PROCESS_SQLITE_METRICS.connection_closed(role, time.perf_counter() - started)


def collect_database_health(database: Path, role: str) -> dict[str, Any]:
    """Read SQLite metadata and WAL checkpoint state without writing or checkpointing."""
    resolved = database.expanduser().resolve()
    wal_path = Path(f"{resolved}-wal")
    shm_path = Path(f"{resolved}-shm")
    result: dict[str, Any] = {
        "database": role,
        "read_only": True,
        "database_bytes": resolved.stat().st_size,
        "wal_bytes": wal_path.stat().st_size if wal_path.exists() else 0,
        "shm_bytes": shm_path.stat().st_size if shm_path.exists() else 0,
        "sqlite_version": sqlite3.sqlite_version,
    }
    try:
        connection = sqlite3.connect(f"{resolved.as_uri()}?mode=ro", uri=True, timeout=0.25)
    except sqlite3.Error:
        result["snapshot_error"] = "sqlite_connection_unavailable"
        return result
    try:
        connection.execute("PRAGMA query_only=ON")
        journal_mode = str(_pragma_scalar(connection, "PRAGMA journal_mode")).lower()
        page_count = int(_pragma_scalar(connection, "PRAGMA page_count"))
        page_size = int(_pragma_scalar(connection, "PRAGMA page_size"))
        freelist_count = int(_pragma_scalar(connection, "PRAGMA freelist_count"))
        result.update(
            {
                "journal_mode": journal_mode,
                "page_count": page_count,
                "page_size": page_size,
                "logical_bytes": page_count * page_size,
                "freelist_pages": freelist_count,
                "freelist_bytes": freelist_count * page_size,
                "wal_autocheckpoint_pages": int(
                    _pragma_scalar(connection, "PRAGMA wal_autocheckpoint")
                ),
            }
        )
        if journal_mode == "wal":
            try:
                checkpoint_connection = sqlite3.connect(
                    f"{resolved.as_uri()}?mode=rw", uri=True, timeout=0.25
                )
                try:
                    checkpoint = checkpoint_connection.execute(
                        "PRAGMA wal_checkpoint(NOOP)"
                    ).fetchone()
                finally:
                    checkpoint_connection.close()
                if checkpoint is None:
                    raise sqlite3.DatabaseError("checkpoint status was not returned")
                busy, log_frames, checkpointed_frames = (int(value) for value in checkpoint)
                result["checkpoint"] = {
                    "available": True,
                    "probe_mode": "NOOP",
                    "busy": bool(busy),
                    "log_frames": log_frames,
                    "checkpointed_frames": checkpointed_frames,
                    "pending_frames": (
                        max(0, log_frames - checkpointed_frames)
                        if log_frames >= 0 and checkpointed_frames >= 0
                        else None
                    ),
                }
                PROCESS_SQLITE_METRICS.checkpoint_probe(role, busy=bool(busy))
            except sqlite3.Error:
                PROCESS_SQLITE_METRICS.checkpoint_probe(role, failed=True)
                result["checkpoint"] = {
                    "available": False,
                    "reason": "noop_probe_unavailable",
                }
        else:
            result["checkpoint"] = {"available": False, "reason": "wal_not_enabled"}
    except sqlite3.Error:
        result["snapshot_error"] = "sqlite_metadata_unavailable"
    finally:
        connection.close()
    return result


DATABASE_ROLES = {
    "runs.sqlite": "runs",
    "operations.sqlite": "operations",
    "policies.sqlite": "policies",
    "models.sqlite": "models",
}


def collect_sqlite_status(state_dir: str | Path) -> dict[str, Any]:
    """Return bounded, tenant-neutral status for known application databases."""
    root = Path(state_dir).expanduser().resolve()
    databases: list[dict[str, Any]] = []
    for filename, role in DATABASE_ROLES.items():
        path = root / filename
        if not path.is_file():
            continue
        try:
            databases.append(collect_database_health(path, role))
        except OSError:
            databases.append(
                {
                    "database": role,
                    "read_only": True,
                    "snapshot_error": "database_file_unavailable",
                }
            )
    return {
        "schema_version": 1,
        "timestamp": datetime.now(UTC).isoformat(),
        "read_only": True,
        "tenant_labels_included": False,
        "thresholds_enforced": False,
        "databases": databases,
        "process_metrics": PROCESS_SQLITE_METRICS.snapshot(),
    }
