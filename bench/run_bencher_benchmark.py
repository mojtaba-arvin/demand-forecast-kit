"""Run the benchmark suite on a remote Bencher Bare Metal runner and emit BMF JSON."""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
from pathlib import Path
from typing import Any

try:
    from bench.export_bencher_bmf import build_bmf
    from bench.run_benchmarks import run
except ModuleNotFoundError:
    from export_bencher_bmf import build_bmf
    from run_benchmarks import run


def _memory_bytes() -> int | None:
    try:
        return int(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES"))
    except (AttributeError, OSError, ValueError):
        return None


def _slug(value: str) -> str:
    normalized = re.sub(r"[^a-z0-9]+", "-", value.casefold()).strip("-")
    return normalized[:80] or "unknown"


def environment_bmf(environment: dict[str, Any], memory_bytes: int | None) -> dict[str, dict[str, dict[str, float]]]:
    cpu_model = str(environment.get("cpu_model") or environment.get("processor") or "unknown")
    machine = str(environment.get("machine") or "unknown")
    cpu_count = environment.get("cpu_count")
    testbed = str(environment.get("bencher_testbed") or "unassigned")
    name = (
        f"demand-forecast::environment::{_slug(testbed)}-"
        f"{_slug(cpu_model)}-{_slug(machine)}"
    )
    measures: dict[str, dict[str, float]] = {}
    if cpu_count is not None:
        measures["cpu_count"] = {"value": float(cpu_count)}
    if memory_bytes is not None:
        measures["memory_bytes"] = {"value": float(memory_bytes)}
    return {name: measures} if measures else {}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=("smoke", "full"), default="smoke")
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    if args.repeats < 3:
        parser.error("repeats must be >= 3")

    report = run(args.profile, Path("/tmp/bencher-benchmark.json"), args.repeats)
    metrics = build_bmf(report)
    metrics.update(environment_bmf(report["environment"], _memory_bytes()))
    serialized = json.dumps(metrics, sort_keys=True, allow_nan=False)
    json.loads(serialized)
    sys.stdout.write(serialized + "\n")


if __name__ == "__main__":
    main()
