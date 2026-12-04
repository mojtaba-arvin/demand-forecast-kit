"""Read-only SQLite file health and bounded process-local transaction telemetry."""

from __future__ import annotations

import sqlite3
import struct
import sys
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

    def checkpoint_probe(
        self, role: str, *, busy: bool | None = None, failed: bool = False
    ) -> None:
        with self._lock:
            counters = self._counters[role]
            counters["checkpoint_probes"] += 1
            counters.setdefault("checkpoint_probe_busy", 0)
            counters.setdefault("checkpoint_probe_errors", 0)
            if busy is True:
                counters["checkpoint_probe_busy"] += 1
            if failed:
                counters["checkpoint_probe_errors"] += 1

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


def _read_wal_index_checkpoint_state(database: Path) -> dict[str, Any]:
    """Read WAL progress from SQLite's shared-memory index without checkpointing.

    The first 136 bytes of the -shm file contain two WalIndexHdr copies and
    WalCkptInfo. This format is documented in SQLite's WAL-mode file format.
    """
    wal_path = Path(f"{database}-wal")
    shm_path = Path(f"{database}-shm")
    try:
        wal_size = wal_path.stat().st_size
    except FileNotFoundError:
        return {
            "available": True,
            "probe_mode": "wal_file_absent",
            "busy": None,
            "busy_available": False,
            "log_frames": 0,
            "checkpointed_frames": 0,
            "pending_frames": 0,
            "checkpoint_incomplete": False,
        }
    except OSError:
        return {"available": False, "reason": "wal_file_unreadable"}
    if wal_size == 0:
        return {
            "available": True,
            "probe_mode": "wal_file_empty",
            "busy": None,
            "busy_available": False,
            "log_frames": 0,
            "checkpointed_frames": 0,
            "pending_frames": 0,
            "checkpoint_incomplete": False,
        }

    try:
        with wal_path.open("rb") as handle:
            wal_header = handle.read(32)
        if len(wal_header) != 32:
            return {"available": False, "reason": "wal_header_incomplete"}
        magic, version, page_size = struct.unpack(">III", wal_header[:12])
        if magic not in {0x377F0682, 0x377F0683} or version != 3007000:
            return {"available": False, "reason": "wal_header_unsupported"}
        if page_size == 1:
            page_size = 65536
        if page_size not in {512, 1024, 2048, 4096, 8192, 16384, 32768, 65536}:
            return {"available": False, "reason": "wal_page_size_invalid"}
        expected_big_end_cksum = 1 if magic == 0x377F0683 else 0
        available_frames = max(0, (wal_size - 32) // (24 + page_size))
        if not shm_path.exists():
            return {"available": False, "reason": "wal_index_missing"}

        snapshot: bytes | None = None
        for _ in range(3):
            first = shm_path.read_bytes()
            second = shm_path.read_bytes()
            if len(second) >= 136 and first[:136] == second[:136]:
                snapshot = second[:136]
                break
            time.sleep(0.005)
        if snapshot is None:
            return {"available": False, "reason": "wal_index_unstable"}
        shm_snapshot = snapshot

        native_endian = "<" if sys.byteorder == "little" else ">"

        def read_u32(data: bytes, offset: int) -> int:
            return struct.unpack_from(f"{native_endian}I", data, offset)[0]

        def read_header(offset: int) -> dict[str, Any]:
            header = shm_snapshot[offset : offset + 48]
            checksum_endian = "big" if header[13] else "little"
            checksum_1 = 0
            checksum_2 = 0
            for position in range(0, 40, 8):
                word_1 = int.from_bytes(header[position : position + 4], checksum_endian)
                word_2 = int.from_bytes(header[position + 4 : position + 8], checksum_endian)
                checksum_1 = (checksum_1 + word_1 + checksum_2) & 0xFFFFFFFF
                checksum_2 = (checksum_2 + word_2 + checksum_1) & 0xFFFFFFFF
            stored_checksum = (read_u32(header, 40), read_u32(header, 44))
            stored_page_size = struct.unpack_from(f"{native_endian}H", header, 14)[0]
            stored_page_size = 65536 if stored_page_size == 1 else stored_page_size
            mx_frame = read_u32(header, 16)
            return {
                "valid": (
                    read_u32(header, 0) == 3007000
                    and header[12] == 1
                    and header[13] == expected_big_end_cksum
                    and stored_page_size == page_size
                    and header[32:40] == wal_header[16:24]
                    and mx_frame <= available_frames
                    and stored_checksum == (checksum_1, checksum_2)
                ),
                "change": read_u32(header, 8),
                "mx_frame": mx_frame,
            }

        first_header = read_header(0)
        second_header = read_header(48)
        valid_headers = [header for header in (first_header, second_header) if header["valid"]]
        if not valid_headers:
            return {"available": False, "reason": "wal_index_header_invalid"}
        if len(valid_headers) == 1 or shm_snapshot[:48] == shm_snapshot[48:96]:
            selected_header = valid_headers[0]
        else:
            change_delta = (second_header["change"] - first_header["change"]) & 0xFFFFFFFF
            selected_header = (
                second_header
                if second_header["valid"] and 0 < change_delta < 0x80000000
                else first_header
            )
        log_frames = int(selected_header["mx_frame"])
        checkpointed_frames = read_u32(shm_snapshot, 96)
        checkpoint_attempted = read_u32(shm_snapshot, 128)
        if checkpointed_frames > log_frames or checkpoint_attempted > log_frames:
            return {"available": False, "reason": "wal_checkpoint_progress_invalid"}
        return {
            "available": True,
            "probe_mode": "wal_index_read",
            "busy": None,
            "busy_available": False,
            "log_frames": log_frames,
            "checkpointed_frames": checkpointed_frames,
            "pending_frames": log_frames - checkpointed_frames,
            "checkpoint_incomplete": checkpoint_attempted > checkpointed_frames,
        }
    except OSError:
        return {"available": False, "reason": "wal_index_unreadable"}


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
            checkpoint = _read_wal_index_checkpoint_state(resolved)
            result["checkpoint"] = checkpoint
            PROCESS_SQLITE_METRICS.checkpoint_probe(
                role,
                busy=checkpoint.get("busy"),
                failed=not bool(checkpoint.get("available")),
            )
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
