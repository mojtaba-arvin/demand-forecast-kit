from __future__ import annotations

from pathlib import Path

import pytest

from bench.collect_host_metrics import (
    collect_snapshot,
    read_cpu_counters,
    read_disk_counters,
    read_memory_bytes,
    summarize_snapshots,
)


def _write_linux_fixture(root: Path) -> tuple[Path, Path, Path]:
    proc = root / "proc"
    cgroup = root / "cgroup"
    state = root / "state"
    proc.mkdir()
    cgroup.mkdir()
    state.mkdir()
    (proc / "stat").write_text("cpu 100 0 50 850 0 0 0 0 0 0\n", encoding="utf-8")
    (proc / "meminfo").write_text(
        "MemTotal: 1000 kB\nMemAvailable: 250 kB\n", encoding="utf-8"
    )
    (proc / "diskstats").write_text(
        "8 0 sda 1 0 10 0 2 0 20 0\n", encoding="utf-8"
    )
    (cgroup / "memory.current").write_text("50\n", encoding="utf-8")
    (cgroup / "memory.max").write_text("100\n", encoding="utf-8")
    (cgroup / "cpu.stat").write_text("usage_usec 1000\nuser_usec 600\nsystem_usec 400\n")
    (cgroup / "pids.current").write_text("2\n", encoding="utf-8")
    (cgroup / "pids.max").write_text("max\n", encoding="utf-8")
    return proc, cgroup, state


def test_readers_capture_linux_cpu_memory_and_disk_counters(tmp_path: Path) -> None:
    proc, _, _ = _write_linux_fixture(tmp_path)
    assert read_cpu_counters(proc) == (1000, 850)
    assert read_memory_bytes(proc) == {
        "total_bytes": 1_024_000,
        "available_bytes": 256_000,
    }
    assert read_disk_counters(proc) == {
        "sda": {"read_bytes": 5120, "write_bytes": 10240}
    }


def test_snapshot_and_summary_report_host_and_cgroup_saturation_signals(
    tmp_path: Path,
) -> None:
    proc, cgroup, state = _write_linux_fixture(tmp_path)
    first = collect_snapshot(state, proc_root=proc, cgroup_root=cgroup, monotonic_seconds=1.0)
    (proc / "stat").write_text("cpu 150 0 75 900 0 0 0 0 0 0\n", encoding="utf-8")
    (proc / "diskstats").write_text(
        "8 0 sda 2 0 20 0 4 0 40 0\n", encoding="utf-8"
    )
    (cgroup / "memory.current").write_text("75\n", encoding="utf-8")
    (cgroup / "cpu.stat").write_text("usage_usec 101000\nuser_usec 60600\nsystem_usec 40400\n")
    second = collect_snapshot(state, proc_root=proc, cgroup_root=cgroup, monotonic_seconds=3.0)

    report = summarize_snapshots([first, second])
    assert report["intervals"] == 1
    assert report["host_cpu_utilization_percent"]["p50"] == 50.0
    assert report["host_memory_used_percent"]["p50"] == 75.0
    assert report["cgroup_memory_used_percent"]["max"] == 75.0
    assert report["cgroup_cpu_cores_used"]["max"] == 0.05
    assert report["disk_read_bytes_per_second"]["sda"]["max"] == 2560.0
    assert report["disk_write_bytes_per_second"]["sda"]["max"] == 5120.0
    assert report["thresholds_enforced"] is False


def test_snapshot_requires_an_existing_state_directory(tmp_path: Path) -> None:
    proc, cgroup, _ = _write_linux_fixture(tmp_path)
    with pytest.raises(ValueError, match="state_dir"):
        collect_snapshot(tmp_path / "missing", proc_root=proc, cgroup_root=cgroup)
