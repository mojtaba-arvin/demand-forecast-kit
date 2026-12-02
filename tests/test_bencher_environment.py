from __future__ import annotations

import unittest
from unittest.mock import patch

from bench.run_bencher_benchmark import environment_bmf, execution_bmf


class BencherEnvironmentMetricsTests(unittest.TestCase):
    def test_environment_fingerprint_is_visible_in_benchmark_name(self) -> None:
        result = environment_bmf(
            {
                "cpu_model": "Intel Xeon Platinum",
                "machine": "x86_64",
                "cpu_count": 4,
                "bencher_testbed": "bencher-cloud-intel-v1-shared",
            },
            48 * 1024**3,
        )

        environment_metrics = result[
            "demand-forecast::environment::bencher-cloud-intel-v1-shared-intel-xeon-platinum-x86-64"
        ][0]["measures"]
        self.assertEqual(environment_metrics["cpu_count"], {"value": 4.0})
        self.assertEqual(
            environment_metrics["memory_bytes"],
            {"value": float(48 * 1024**3)},
        )

    def test_missing_environment_fields_are_not_fabricated(self) -> None:
        self.assertEqual(environment_bmf({}, None), {})

    def test_workflow_run_identity_is_exported_as_numeric_provenance(self) -> None:
        values = {
            "GITHUB_WORKFLOW": "Reproducible performance benchmarks",
            "GITHUB_EVENT_NAME": "pull_request",
            "GITHUB_RUN_ID": "46967512656",
            "GITHUB_RUN_ATTEMPT": "1",
        }
        with patch.dict("os.environ", values, clear=False):
            result = execution_bmf()

        self.assertEqual(
            result["demand-forecast::execution::reproducible-performance-benchmarks-pull-request"][
                0
            ]["measures"],
            {
                "github_run_id": {"value": 46967512656.0},
                "github_run_attempt": {"value": 1.0},
            },
        )


if __name__ == "__main__":
    unittest.main()
