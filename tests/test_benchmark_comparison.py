from __future__ import annotations

import pytest

from bench.compare_baselines import compare


def make_report(seconds: float, *, machine: str = "x86_64") -> dict[str, object]:
    return {
        "profile": "smoke",
        "environment": {"python": "3.13", "machine": machine},
        "workloads": {
            "cli_cold_start": {
                "median_seconds": seconds,
                "command": ["demand-forecast", "--help"],
            },
            "parquet_scan_validation": {
                "median_seconds": seconds * 2,
                "rows": 10_000,
                "series_count_in_file": 1_000,
                "file_sha256": "stable-dataset-hash",
            },
        },
    }


def test_benchmark_comparison_flags_only_regressions_above_tolerance() -> None:
    result = compare(make_report(1.06), make_report(1.0), tolerance=0.05)
    assert result["regressions"] == ["cli_cold_start", "parquet_scan_validation"]


def test_benchmark_comparison_rejects_incompatible_environment_and_profile() -> None:
    with pytest.raises(ValueError, match="environments differ"):
        compare(make_report(1.0), make_report(1.0, machine="arm64"))
    baseline = make_report(1.0)
    baseline["profile"] = "full"
    with pytest.raises(ValueError, match="profiles differ"):
        compare(make_report(1.0), baseline)


def test_benchmark_comparison_rejects_mismatched_workload_identity() -> None:
    current = make_report(1.0)
    baseline = make_report(1.0)
    baseline["workloads"]["parquet_scan_validation"]["rows"] = 20_000  # type: ignore[index]
    with pytest.raises(ValueError, match="differs at rows"):
        compare(current, baseline)


def test_benchmark_comparison_rejects_invalid_tolerance() -> None:
    with pytest.raises(ValueError, match="tolerance"):
        compare(make_report(1.0), make_report(1.0), tolerance=1.0)


def make_github_hosted_report(
    seconds: float,
    *,
    memory_bytes: int = 16_000_000_000,
    runner_name: str = "GitHub Actions 1",
    cpu_model: str = "AMD EPYC 7763 64-Core Processor",
    kernel_release: str = "7.0.0-1020-azure",
) -> dict[str, object]:
    report = make_report(seconds)
    report["environment"] = {
        "reference_runner_label": "github-hosted-linux-x64",
        "memory_bytes": memory_bytes,
        "cpu_model": cpu_model,
        "cpu_count": 4,
        "machine": "x86_64",
        "python": "3.13.18",
        "dependencies": {"polars": "1.44.2"},
        "runner_image": {
            "kernel_release": kernel_release,
            "os_release": {"ID": "debian", "PRETTY_NAME": "Debian GNU/Linux 13 (trixie)"},
        },
        "runner": {"RUNNER_OS": "Linux", "RUNNER_ARCH": "X64", "RUNNER_NAME": runner_name},
    }
    return report


def test_github_hosted_comparison_allows_memory_reservation_drift_and_runner_name() -> None:
    current = make_github_hosted_report(
        1.0, memory_bytes=16_000_000_000, runner_name="runner-current"
    )
    baseline = make_github_hosted_report(
        1.0, memory_bytes=16_050_000_000, runner_name="runner-baseline"
    )
    result = compare(current, baseline)
    assert result["regressions"] == []


def test_github_hosted_comparison_rejects_memory_class_mismatch() -> None:
    current = make_github_hosted_report(1.0, memory_bytes=16_200_000_000)
    baseline = make_github_hosted_report(1.0, memory_bytes=16_000_000_000)
    with pytest.raises(ValueError, match="1% GitHub-hosted compatibility tolerance"):
        compare(current, baseline)


def test_github_hosted_comparison_keeps_cpu_and_kernel_exact() -> None:
    baseline = make_github_hosted_report(1.0)
    cpu_mismatch = make_github_hosted_report(1.0, cpu_model="different-cpu")
    with pytest.raises(ValueError, match="environments differ"):
        compare(cpu_mismatch, baseline)
    kernel_mismatch = make_github_hosted_report(1.0, kernel_release="6.9.0")
    with pytest.raises(ValueError, match="environments differ"):
        compare(kernel_mismatch, baseline)



def make_calibrated_report(seconds: float) -> dict[str, object]:
    report = make_report(seconds)
    report["baseline_type"] = "calibrated-performance-baseline"
    report["sample_count"] = 10
    report["workload_sha256"] = "same-workload-fingerprint"
    report["seed"] = 20261124
    for workload in report["workloads"].values():
        workload["calibrated_tolerance"] = 0.10
    return report


def test_calibrated_baseline_uses_per_workload_tolerance_not_global_default() -> None:
    baseline = make_calibrated_report(1.0)
    current = make_calibrated_report(1.08)
    result = compare(current, baseline, tolerance=0.05)
    assert result["regressions"] == []
    assert all(item["tolerance"] == 0.10 for item in result["workloads"].values())


def test_calibrated_baseline_flags_only_changes_above_calibrated_tolerance() -> None:
    baseline = make_calibrated_report(1.0)
    current = make_calibrated_report(1.11)
    result = compare(current, baseline, tolerance=0.20)
    assert result["regressions"] == ["cli_cold_start", "parquet_scan_validation"]
    assert all(item["tolerance"] == 0.10 for item in result["workloads"].values())


def test_calibrated_baseline_rejects_different_seed_or_workload_fingerprint() -> None:
    baseline = make_calibrated_report(1.0)
    current = make_calibrated_report(1.0)
    current["seed"] = 20261125
    with pytest.raises(ValueError, match="seed differs"):
        compare(current, baseline)
    current["seed"] = baseline["seed"]
    current["workload_sha256"] = "different-workload-fingerprint"
    with pytest.raises(ValueError, match="workload_sha256 differs"):
        compare(current, baseline)
