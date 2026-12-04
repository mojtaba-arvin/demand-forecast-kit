"""Collect Linux host and cgroup resource telemetry during a single-host soak."""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import socket
import time
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def read_cpu_counters(proc_root: Path = Path("/proc")) -> tuple[int, int]:
    """Return aggregate Linux CPU total and idle counters from /proc/stat."""
    lines = (proc_root / "stat").read_text(encoding="utf-8").splitlines()
    cpu_line = next((line for line in lines if line.startswith("cpu ")), None)
    if cpu_line is None:
        raise RuntimeError("/proc/stat does not contain aggregate CPU counters")
    values = [int(value) for value in cpu_line.split()[1:]]
    if len(values) < 4:
        raise RuntimeError("/proc/stat aggregate CPU counters are incomplete")
    total = sum(values[:8])
    idle = values[3] + (values[4] if len(values) > 4 else 0)
    return total, idle


def read_memory_bytes(proc_root: Path = Path("/proc")) -> dict[str, int]:
    """Read host memory totals and available bytes from /proc/meminfo."""
    values: dict[str, int] = {}
    for line in (proc_root / "meminfo").read_text(encoding="utf-8").splitlines():
        fields = line.split()
        if len(fields) >= 2 and fields[0].endswith(":"):
            multiplier = 1024 if len(fields) > 2 and fields[2] == "kB" else 1
            values[fields[0][:-1]] = int(fields[1]) * multiplier
    total = values.get("MemTotal")
    available = values.get("MemAvailable")
    if total is None or available is None or total <= 0:
        raise RuntimeError("/proc/meminfo is missing MemTotal or MemAvailable")
    return {"total_bytes": total, "available_bytes": available}


def read_disk_counters(proc_root: Path = Path("/proc")) -> dict[str, dict[str, int]]:
    """Read per-device completed read/write byte counters from /proc/diskstats."""
    counters: dict[str, dict[str, int]] = {}
    for line in (proc_root / "diskstats").read_text(encoding="utf-8").splitlines():
        fields = line.split()
        if len(fields) < 10:
            continue
        name = fields[2]
        counters[name] = {
            "read_bytes": int(fields[5]) * 512,
            "write_bytes": int(fields[9]) * 512,
        }
    return counters


def _optional_integer(path: Path) -> int | None:
    try:
        value = path.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    if value == "max" or not value:
        return None
    try:
        return int(value)
    except ValueError:
        return None


def read_cgroup_metrics(cgroup_root: Path = Path("/sys/fs/cgroup")) -> dict[str, int | None]:
    """Read cgroup-v2 resource counters when the host exposes them."""
    cpu_usage: int | None = None
    try:
        for line in (cgroup_root / "cpu.stat").read_text(encoding="utf-8").splitlines():
            fields = line.split()
            if len(fields) == 2 and fields[0] == "usage_usec":
                cpu_usage = int(fields[1])
                break
    except OSError:
        pass
    return {
        "memory_current_bytes": _optional_integer(cgroup_root / "memory.current"),
        "memory_max_bytes": _optional_integer(cgroup_root / "memory.max"),
        "cpu_usage_usec": cpu_usage,
        "pids_current": _optional_integer(cgroup_root / "pids.current"),
        "pids_max": _optional_integer(cgroup_root / "pids.max"),
    }


def collect_snapshot(
    state_dir: Path,
    *,
    proc_root: Path = Path("/proc"),
    cgroup_root: Path = Path("/sys/fs/cgroup"),
    monotonic_seconds: float | None = None,
) -> dict[str, Any]:
    """Capture one host, cgroup, disk, and durable-state filesystem sample."""
    state_path = state_dir.expanduser().resolve()
    if not state_path.is_dir():
        raise ValueError("state_dir must exist and be a directory")
    filesystem = shutil.disk_usage(state_path)
    memory = read_memory_bytes(proc_root)
    total_cpu, idle_cpu = read_cpu_counters(proc_root)
    return {
        "timestamp": datetime.now(UTC).isoformat(),
        "monotonic_seconds": time.monotonic() if monotonic_seconds is None else monotonic_seconds,
        "cpu": {"total_ticks": total_cpu, "idle_ticks": idle_cpu},
        "memory": memory,
        "cgroup": read_cgroup_metrics(cgroup_root),
        "disk": read_disk_counters(proc_root),
        "filesystem": {
            "path": str(state_path),
            "total_bytes": filesystem.total,
            "used_bytes": filesystem.used,
            "free_bytes": filesystem.free,
        },
    }


def percentile(values: Sequence[float], quantile: float) -> float | None:
    """Return an interpolated percentile, or None when no intervals exist."""
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * quantile
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * fraction


def summarize_snapshots(snapshots: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Derive CPU and per-device I/O rates without hiding counter resets."""
    cpu_percent: list[float] = []
    read_rates: dict[str, list[float]] = {}
    write_rates: dict[str, list[float]] = {}
    cgroup_cpu_rates: list[float] = []
    cgroup_memory_percent: list[float] = []
    host_memory_percent: list[float] = []
    for snapshot in snapshots:
        memory = snapshot["memory"]
        host_memory_percent.append(
            100.0 * (memory["total_bytes"] - memory["available_bytes"]) / memory["total_bytes"]
        )
        cgroup = snapshot["cgroup"]
        current = cgroup["memory_current_bytes"]
        maximum = cgroup["memory_max_bytes"]
        if current is not None and maximum is not None and maximum > 0:
            cgroup_memory_percent.append(100.0 * current / maximum)

    for previous, current in zip(snapshots, snapshots[1:], strict=False):
        elapsed = float(current["monotonic_seconds"]) - float(previous["monotonic_seconds"])
        if elapsed <= 0:
            continue
        previous_cpu, current_cpu = previous["cpu"], current["cpu"]
        total_delta = current_cpu["total_ticks"] - previous_cpu["total_ticks"]
        idle_delta = current_cpu["idle_ticks"] - previous_cpu["idle_ticks"]
        if total_delta > 0 and 0 <= idle_delta <= total_delta:
            cpu_percent.append(100.0 * (total_delta - idle_delta) / total_delta)
        previous_cgroup = previous["cgroup"]["cpu_usage_usec"]
        current_cgroup = current["cgroup"]["cpu_usage_usec"]
        if previous_cgroup is not None and current_cgroup is not None:
            delta = current_cgroup - previous_cgroup
            if delta >= 0:
                cgroup_cpu_rates.append(delta / 1_000_000 / elapsed)
        previous_disk, current_disk = previous["disk"], current["disk"]
        for device in set(previous_disk) & set(current_disk):
            for field, rates in (
                ("read_bytes", read_rates),
                ("write_bytes", write_rates),
            ):
                delta = current_disk[device][field] - previous_disk[device][field]
                if delta >= 0:
                    rates.setdefault(device, []).append(delta / elapsed)

    def distribution(values: Sequence[float]) -> dict[str, float | None]:
        return {
            "p50": percentile(values, 0.50),
            "p95": percentile(values, 0.95),
            "max": max(values) if values else None,
        }

    return {
        "intervals": max(0, len(snapshots) - 1),
        "host_cpu_utilization_percent": distribution(cpu_percent),
        "host_memory_used_percent": distribution(host_memory_percent),
        "cgroup_memory_used_percent": distribution(cgroup_memory_percent),
        "cgroup_cpu_cores_used": distribution(cgroup_cpu_rates),
        "disk_read_bytes_per_second": {
            device: distribution(rates) for device, rates in sorted(read_rates.items())
        },
        "disk_write_bytes_per_second": {
            device: distribution(rates) for device, rates in sorted(write_rates.items())
        },
        "thresholds_enforced": False,
    }


def run_monitor(
    state_dir: Path,
    *,
    duration_seconds: float,
    interval_seconds: float,
) -> dict[str, Any]:
    """Collect a bounded host telemetry time series."""
    if not 1 <= duration_seconds <= 86_400:
        raise ValueError("duration_seconds must be between 1 and 86400")
    if not 0.25 <= interval_seconds <= 60:
        raise ValueError("interval_seconds must be between 0.25 and 60")
    started_at = datetime.now(UTC)
    started = time.monotonic()
    deadline = started + duration_seconds
    snapshots: list[dict[str, Any]] = []
    while True:
        snapshots.append(collect_snapshot(state_dir))
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        time.sleep(min(interval_seconds, remaining))
    elapsed = time.monotonic() - started
    return {
        "schema_version": 1,
        "started_at": started_at.isoformat(),
        "elapsed_seconds": elapsed,
        "profile": {
            "duration_seconds": duration_seconds,
            "interval_seconds": interval_seconds,
        },
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "kernel": platform.release(),
            "machine": platform.machine(),
            "processor": platform.processor() or "unknown",
            "cpu_count": os.cpu_count(),
            "hostname": socket.gethostname(),
            "state_dir": str(state_dir.expanduser().resolve()),
        },
        "summary": summarize_snapshots(snapshots),
        "samples": snapshots,
        "thresholds_enforced": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", default="state")
    parser.add_argument("--duration-seconds", type=float, default=300)
    parser.add_argument("--interval-seconds", type=float, default=5)
    parser.add_argument("--output", default="artifacts/host-resource-metrics.json")
    args = parser.parse_args()
    try:
        report = run_monitor(
            Path(args.state_dir),
            duration_seconds=args.duration_seconds,
            interval_seconds=args.interval_seconds,
        )
    except (OSError, RuntimeError, ValueError) as exc:
        parser.error(str(exc))
    output = Path(args.output).expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({"report": str(output), "summary": report["summary"]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
