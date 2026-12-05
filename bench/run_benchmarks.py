"""Reproducible offline performance workloads; no targets are asserted as achieved."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
import uuid
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, distributions, version
from pathlib import Path
from typing import Any

import polars as pl

from demand_forecast_kit.api import create_app
from demand_forecast_kit.data import scan_history, validate_history
from demand_forecast_kit.models.seasonal_naive import SeasonalNaiveAdapter
from demand_forecast_kit.run_service import RunService


def _measure(operation: Any, repeats: int) -> dict[str, Any]:
    samples: list[float] = []
    for _ in range(repeats):
        started = time.perf_counter()
        operation()
        samples.append(time.perf_counter() - started)
    ordered = sorted(samples)
    p95_index = min(len(ordered) - 1, int(0.95 * len(ordered)))
    return {
        "samples_seconds": samples,
        "median_seconds": statistics.median(samples),
        "p95_seconds": ordered[p95_index],
    }


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_parquet(path: Path, rows: int, series_count: int, seed: int) -> str:
    row = pl.int_range(0, rows, eager=True)
    frame = (
        pl.DataFrame({"row": row})
        .with_columns(
            ("sku-" + (pl.col("row") % series_count).cast(pl.String)).alias("series_id"),
            (pl.lit(datetime(2020, 1, 1)) + pl.duration(days=pl.col("row") // series_count)).alias(
                "timestamp"
            ),
            (((pl.col("row") * (17 + seed)) % 23).cast(pl.Float64)).alias("demand"),
        )
        .select("series_id", "timestamp", "demand")
    )
    frame.write_parquet(path, compression="zstd")
    return _sha256(path)


def _streaming_memory(path: Path, repeats: int) -> dict[str, Any]:
    """Measure peak RSS in independent child processes within this workflow run."""
    child = """
import json
import platform
import resource
import sys
import polars as pl
from demand_forecast_kit.data import scan_history
count = scan_history(sys.argv[1]).select(pl.len()).collect(engine="streaming").item()
rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
print(
    json.dumps(
        {
            "row_count": int(count),
            "peak_rss_bytes": int(rss if platform.system() == "Darwin" else rss * 1024),
        }
    )
)
"""
    samples: list[int] = []
    row_count: int | None = None
    for _ in range(repeats):
        completed = subprocess.run(
            [sys.executable, "-c", child, str(path)],
            check=True,
            capture_output=True,
            text=True,
        )
        result = json.loads(completed.stdout)
        observed_rows = int(result["row_count"])
        if row_count is not None and observed_rows != row_count:
            raise RuntimeError("streaming memory repetitions observed inconsistent row counts")
        row_count = observed_rows
        samples.append(int(result["peak_rss_bytes"]))
    if row_count is None:
        raise RuntimeError("streaming memory benchmark produced no samples")
    return {
        "row_count": row_count,
        "peak_rss_bytes": int(statistics.median(samples)),
        "samples_peak_rss_bytes": samples,
        "repeats": repeats,
    }


def _benchmark_series(series_count: int, history_size: int, horizon: int) -> None:
    adapter = SeasonalNaiveAdapter(season_length=7)
    for index in range(series_count):
        history = tuple(float((step * 17 + index) % 23) for step in range(history_size))
        adapter.predict(
            f"sku-{index}",
            history,
            horizon=horizon,
            quantile_levels=(0.1, 0.5, 0.9),
            seed=42,
        )


def _api_forecast(requests: int, state_dir: Path) -> dict[str, Any]:
    from fastapi.testclient import TestClient

    app = create_app(RunService(state_dir))
    with TestClient(app) as client:
        latencies: list[float] = []
        history = [float((index * 7) % 13) for index in range(56)]
        for index in range(requests):
            started = time.perf_counter()
            response = client.post(
                "/v1/forecasts",
                json={
                    "series_id": f"api-bench-{index}",
                    "history": history,
                    "horizon": 7,
                    "season_length": 7,
                },
            )
            latencies.append(time.perf_counter() - started)
            if response.status_code != 200:
                raise RuntimeError(f"forecast endpoint returned {response.status_code}")
    ordered = sorted(latencies)
    return {
        "requests": requests,
        "samples_seconds": latencies,
        "median_seconds": statistics.median(latencies),
        "p50_seconds": statistics.median(latencies),
        "p95_seconds": ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))],
        "p99_seconds": ordered[min(len(ordered) - 1, int(0.99 * len(ordered)))],
    }


def _package_version(name: str) -> str | None:
    try:
        return version(name)
    except PackageNotFoundError:
        return None


def _memory_bytes() -> int | None:
    try:
        return int(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES"))
    except (AttributeError, OSError, ValueError):
        return None


def _cpu_model() -> str | None:
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.exists():
        for line in cpuinfo.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.lower().startswith(("model name", "hardware")) and ":" in line:
                return line.split(":", 1)[1].strip()
    return platform.processor() or None


def _dependency_versions() -> dict[str, str]:
    found: dict[str, str] = {}
    for distribution in distributions():
        name = distribution.metadata.get("Name")
        if name:
            found[name.casefold()] = distribution.version
    return dict(sorted(found.items()))


def _runner_image_metadata() -> dict[str, Any]:
    try:
        os_release = platform.freedesktop_os_release()
    except OSError:
        os_release = {}
    return {
        "os_release": {
            name: os_release.get(name) for name in ("ID", "VERSION_ID", "PRETTY_NAME", "BUILD_ID")
        },
        "kernel_release": platform.release(),
    }


def _environment_metadata() -> dict[str, Any]:
    return {
        "python": platform.python_version(),
        "implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "cpu_model": _cpu_model(),
        "cpu_count": os.cpu_count(),
        "memory_bytes": _memory_bytes(),
        "polars": pl.__version__,
        "dependencies": _dependency_versions(),
        "runner_image": _runner_image_metadata(),
        "reference_runner_label": os.environ.get("REFERENCE_RUNNER_LABEL"),
        "bencher_testbed": os.environ.get("BENCHER_TESTBED"),
        "runner": {
            name: os.environ.get(name)
            for name in ("RUNNER_OS", "RUNNER_ARCH", "RUNNER_NAME", "ImageOS", "ImageVersion")
        },
    }


def run(profile: str, output: Path, repeats: int) -> dict[str, Any]:
    full = profile == "full"
    rows = 10_000_000 if full else 10_000
    series_count = 100_000 if full else 1_000
    history_size = 56
    horizon = 14
    api_requests = 1_000 if full else 100
    seed = 20261124
    workload_definition = {
        "profile": profile,
        "rows": rows,
        "series_count": series_count,
        "history_size": history_size,
        "horizon": horizon,
        "api_requests": api_requests,
        "seed": seed,
        "repeats": repeats,
    }
    workload_sha256 = hashlib.sha256(
        json.dumps(workload_definition, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    execution_id = uuid.uuid4().hex

    with tempfile.TemporaryDirectory(prefix="demand-forecast-bench-") as directory:
        root = Path(directory)
        parquet_path = root / "history.parquet"
        print(f"stage=generate_dataset rows={rows} series={series_count}", flush=True)
        dataset_sha = _write_parquet(parquet_path, rows, min(series_count, 10_000), seed)

        print("stage=parquet_scan_validation", flush=True)
        parquet_result = _measure(
            lambda: validate_history(scan_history(parquet_path)),
            repeats,
        )
        print("stage=streaming_scan_memory", flush=True)
        memory_result = _streaming_memory(parquet_path, repeats)
        quality = validate_history(scan_history(parquet_path))
        if not quality.is_valid or quality.row_count != rows or memory_result["row_count"] != rows:
            raise RuntimeError("generated Parquet benchmark workload failed validation")

        print(f"stage=statistical_series_throughput series={series_count}", flush=True)
        series_result = _measure(
            lambda: _benchmark_series(series_count, history_size, horizon),
            repeats,
        )

        print("stage=cli_cold_start", flush=True)
        cli_result = _measure(
            lambda: subprocess.run(
                ["demand-forecast", "--help"],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            ),
            repeats,
        )
        print(f"stage=api_forecast_latency requests={api_requests}", flush=True)
        api_result = _api_forecast(api_requests, root / "api-state")
        print("stage=benchmark_complete", flush=True)

        return {
            "schema_version": 2,
            "execution_id": execution_id,
            "created_at": datetime.now(UTC).isoformat(),
            "profile": profile,
            "seed": seed,
            "workload_sha256": workload_sha256,
            "source_revision": os.environ.get("GITHUB_SHA"),
            "execution": {
                "mode": os.environ.get("EXECUTION_MODE", "github-actions"),
                "workflow_run_id": os.environ.get("GITHUB_RUN_ID") or None,
                "workflow_run_attempt": os.environ.get("GITHUB_RUN_ATTEMPT"),
                "workflow": os.environ.get("GITHUB_WORKFLOW"),
                "event": os.environ.get("GITHUB_EVENT_NAME"),
                "ref": os.environ.get("GITHUB_REF"),
                "external_batch_id": os.environ.get("EXTERNAL_BATCH_ID"),
                "external_run_id": os.environ.get("EXTERNAL_RUN_ID"),
            },
            "environment": {
                **_environment_metadata(),
                "reference_image": os.environ.get("REFERENCE_IMAGE_DIGEST"),
                "host_os": os.environ.get("REFERENCE_HOST_OS"),
                "host_os_release": os.environ.get("REFERENCE_HOST_OS_RELEASE"),
                "host_arch": os.environ.get("REFERENCE_HOST_ARCH"),
                "docker_version": os.environ.get("REFERENCE_DOCKER_VERSION"),
            },
            "workloads": {
                "cli_cold_start": {
                    **cli_result,
                    "repeats": repeats,
                    "command": ["demand-forecast", "--help"],
                },
                "parquet_scan_validation": {
                    **parquet_result,
                    "rows": rows,
                    "series_count_in_file": min(series_count, 10_000),
                    "file_sha256": dataset_sha,
                    "file_size_bytes": parquet_path.stat().st_size,
                    "quality_report": {
                        "row_count": quality.row_count,
                        "series_count": quality.series_count,
                    },
                },
                "statistical_series_throughput": {
                    **series_result,
                    "series_count": series_count,
                    "history_size": history_size,
                    "horizon": horizon,
                    "adapter": "seasonal-naive",
                    "series_per_second": series_count / series_result["median_seconds"],
                },
                "api_forecast_latency": api_result,
                "streaming_scan_memory": {
                    **memory_result,
                    "rows": rows,
                },
            },
            "interpretation": {
                "performance_targets_enforced": False,
                "reason": (
                    "Reference-runner variance and baseline stability must be characterized first."
                ),
                "comparison_requires_matching_environment": True,
            },
        }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=("smoke", "full"), default="smoke")
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--output", type=Path, default=Path("artifacts/performance-baseline.json"))
    args = parser.parse_args()
    if args.repeats < 3:
        parser.error("repeats must be >= 3 to characterize run-to-run variance")
    result = run(args.profile, args.output, args.repeats)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, sort_keys=True, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(f"benchmark_artifact={args.output}")
    print(f"dataset_sha256={result['workloads']['parquet_scan_validation']['file_sha256']}")


if __name__ == "__main__":
    main()
