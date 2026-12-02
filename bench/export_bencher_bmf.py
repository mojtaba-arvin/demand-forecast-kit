"""Convert the reproducible benchmark report into Bencher Metric Format (BMF)."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any


def _metric(value: Any, samples: list[Any] | None = None) -> dict[str, float]:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("benchmark metrics must be finite numbers")
    result = {"value": number}
    if samples:
        values = [float(sample) for sample in samples]
        if not all(math.isfinite(sample) for sample in values):
            raise ValueError("benchmark samples must be finite numbers")
        result["lower_value"] = min(values)
        result["upper_value"] = max(values)
    return result


def build_bmf(report: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    workloads = report["workloads"]
    result: dict[str, list[dict[str, Any]]] = {}

    for source_key in (
        "cli_cold_start",
        "parquet_scan_validation",
        "statistical_series_throughput",
        "api_forecast_latency",
        "streaming_scan_memory",
    ):
        if source_key not in workloads:
            raise ValueError(f"missing workload: {source_key}")

    cli = workloads["cli_cold_start"]
    result["demand-forecast::cli-cold-start"] = [
        {
            "measures": {
                "median_seconds": _metric(cli["median_seconds"], cli.get("samples_seconds")),
                "p95_seconds": _metric(cli["p95_seconds"]),
            }
        }
    ]

    parquet = workloads["parquet_scan_validation"]
    result["demand-forecast::parquet-scan-validation"] = [
        {
            "measures": {
                "median_seconds": _metric(
                    parquet["median_seconds"], parquet.get("samples_seconds")
                ),
                "p95_seconds": _metric(parquet["p95_seconds"]),
            }
        }
    ]

    series = workloads["statistical_series_throughput"]
    series_samples = series.get("samples_seconds", [])
    series_count = float(series["series_count"])
    throughput_samples = [series_count / float(sample) for sample in series_samples]
    result["demand-forecast::statistical-series-throughput"] = [
        {
            "measures": {
                "median_seconds": _metric(series["median_seconds"], series_samples),
                "p95_seconds": _metric(series["p95_seconds"]),
                "series_per_second": _metric(
                    series["series_per_second"], throughput_samples
                ),
            }
        }
    ]

    api = workloads["api_forecast_latency"]
    result["demand-forecast::api-forecast-latency"] = [
        {
            "measures": {
                "median_seconds": _metric(
                    api["median_seconds"], api.get("samples_seconds")
                ),
                "p95_seconds": _metric(api["p95_seconds"]),
                "p99_seconds": _metric(api["p99_seconds"]),
            }
        }
    ]

    memory = workloads["streaming_scan_memory"]
    result["demand-forecast::streaming-scan-memory"] = [
        {
            "measures": {
                "peak_rss_bytes": _metric(
                    memory["peak_rss_bytes"], memory.get("samples_peak_rss_bytes")
                ),
            }
        }
    ]
    return result


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit("usage: export_bencher_bmf.py INPUT_REPORT OUTPUT_BMF")
    source = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    metrics = build_bmf(source)
    target = Path(sys.argv[2])
    target.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(metrics, sort_keys=True, indent=2, allow_nan=False)
    target.write_text(serialized + "\n", encoding="utf-8")
    print(f"bencher_bmf={target} benchmarks={len(metrics)}")


if __name__ == "__main__":
    main()
