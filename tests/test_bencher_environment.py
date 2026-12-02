from __future__ import annotations

import unittest

from bench.run_bencher_benchmark import environment_bmf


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

        self.assertEqual(
            result["demand-forecast::environment::bencher-cloud-intel-v1-shared-intel-xeon-platinum-x86-64"]["cpu_count"],
            {"value": 4.0},
        )
        self.assertEqual(
            result["demand-forecast::environment::intel-xeon-platinum-x86-64"]["memory_bytes"],
            {"value": float(48 * 1024**3)},
        )

    def test_missing_environment_fields_are_not_fabricated(self) -> None:
        self.assertEqual(environment_bmf({}, None), {})


if __name__ == "__main__":
    unittest.main()
