from __future__ import annotations

import unittest

from bench.export_bencher_bmf import build_bmf


class BencherBmfTests(unittest.TestCase):
    def setUp(self) -> None:
        self.report = {
            "workloads": {
                "cli_cold_start": {
                    "median_seconds": 1.0,
                    "p95_seconds": 1.2,
                    "samples_seconds": [0.8, 1.0, 1.2],
                },
                "parquet_scan_validation": {
                    "median_seconds": 2.0,
                    "p95_seconds": 2.4,
                    "samples_seconds": [1.8, 2.0, 2.4],
                },
                "statistical_series_throughput": {
                    "median_seconds": 3.0,
                    "p95_seconds": 3.4,
                    "series_count": 300,
                    "series_per_second": 100.0,
                    "samples_seconds": [2.8, 3.0, 3.4],
                },
                "api_forecast_latency": {
                    "median_seconds": 0.01,
                    "p95_seconds": 0.02,
                    "p99_seconds": 0.03,
                    "samples_seconds": [0.01, 0.02, 0.03],
                },
                "streaming_scan_memory": {
                    "peak_rss_bytes": 4096,
                    "samples_peak_rss_bytes": [3072, 4096, 5120],
                },
            }
        }

    def test_builds_stable_bmf_benchmarks_and_sample_bounds(self) -> None:
        result = build_bmf(self.report)

        self.assertEqual(len(result), 5)
        self.assertEqual(
            result["demand-forecast::cli-cold-start"][0]["measures"]["median_seconds"],
            {"value": 1.0, "lower_value": 0.8, "upper_value": 1.2},
        )
        self.assertEqual(
            result["demand-forecast::streaming-scan-memory"][0]["measures"]["peak_rss_bytes"],
            {"value": 4096.0, "lower_value": 3072.0, "upper_value": 5120.0},
        )
        self.assertEqual(
            result["demand-forecast::statistical-series-throughput"][0]["measures"][
                "series_per_second"
            ]["value"],
            100.0,
        )

    def test_rejects_non_finite_measurements(self) -> None:
        self.report["workloads"]["cli_cold_start"]["median_seconds"] = float("nan")
        with self.assertRaises(ValueError):
            build_bmf(self.report)

    def test_rejects_missing_workload(self) -> None:
        del self.report["workloads"]["api_forecast_latency"]
        with self.assertRaises(ValueError):
            build_bmf(self.report)


if __name__ == "__main__":
    unittest.main()
