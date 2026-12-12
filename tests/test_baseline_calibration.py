from __future__ import annotations

from copy import deepcopy
from typing import Any, cast

import pytest

from bench.calibrate_baseline import calibrate
from bench.compare_baselines import compare


def make_artifact(index: int, *, seconds: float = 1.0) -> dict[str, object]:
    return {
        "schema_version": 2,
        "execution_id": f"run-{index}",
        "execution": {
            "workflow_run_id": str(1000 + index),
            "workflow_run_attempt": "1",
            "workflow": "Reproducible performance benchmarks",
            "event": "workflow_dispatch",
            "ref": "refs/tags/benchmark-reference-2026-12-12",
        },
        "profile": "full",
        "source_revision": "a" * 40,
        "workload_sha256": "workload-hash",
        "seed": 42,
        "environment": {
            "python": "3.13.1",
            "machine": "x86_64",
            "cpu_model": "reference-cpu",
            "cpu_count": 4,
            "memory_bytes": 16_000_000_000,
            "dependencies": {"polars": "1.0.0", "fastapi": "0.115.0"},
            "runner_image": {
                "os_release": {"ID": "ubuntu", "PRETTY_NAME": "Ubuntu 24.04"},
                "kernel_release": "6.8.0",
            },
            "reference_runner_label": "github-hosted-linux-x64",
            "runner": {
                "RUNNER_OS": "Linux",
                "RUNNER_ARCH": "X64",
                "RUNNER_NAME": "reference-runner-01",
                "ImageVersion": None,
            },
        },
        "workloads": {
            "cli_cold_start": {
                "median_seconds": seconds,
                "samples_seconds": [seconds * 0.9, seconds, seconds * 1.1],
                "command": ["demand-forecast", "--help"],
            },
            "parquet_scan_validation": {
                "median_seconds": seconds * 2,
                "samples_seconds": [seconds * 1.8, seconds * 2, seconds * 2.2],
                "rows": 10_000_000,
                "series_count_in_file": 10_000,
                "file_sha256": "dataset-hash",
            },
            "statistical_series_throughput": {
                "median_seconds": seconds * 3,
                "samples_seconds": [seconds * 2.7, seconds * 3, seconds * 3.3],
                "series_count": 100_000,
                "history_size": 56,
                "horizon": 14,
                "adapter": "seasonal-naive",
            },
            "api_forecast_latency": {
                "median_seconds": seconds * 4,
                "samples_seconds": [seconds * 3.6, seconds * 4, seconds * 4.4],
                "requests": 1_000,
            },
            "streaming_scan_memory": {
                "peak_rss_bytes": seconds * 1024,
                "samples_peak_rss_bytes": [seconds * 900, seconds * 1024, seconds * 1100],
                "rows": 10_000_000,
            },
        },
    }


def test_calibration_requires_ten_independent_full_runs() -> None:
    with pytest.raises(ValueError, match="at least 10"):
        calibrate([make_artifact(index) for index in range(9)])


def test_calibration_rejects_duplicate_execution_ids_and_environment_mismatch() -> None:
    reports = [make_artifact(index) for index in range(10)]
    duplicate = deepcopy(reports)
    duplicate[1]["execution_id"] = duplicate[0]["execution_id"]  # type: ignore[index]
    with pytest.raises(ValueError, match="distinct execution_id"):
        calibrate(duplicate)

    mismatch = deepcopy(reports)
    mismatch[1]["environment"]["cpu_model"] = "different-cpu"  # type: ignore[index]
    with pytest.raises(ValueError, match="environments differ"):
        calibrate(mismatch)


def test_calibration_rejects_different_source_or_workload() -> None:
    reports = [make_artifact(index) for index in range(10)]
    changed_source = deepcopy(reports)
    changed_source[1]["source_revision"] = "b" * 40
    with pytest.raises(ValueError, match="source revisions differ"):
        calibrate(changed_source)

    changed_workload = deepcopy(reports)
    changed_workload[1]["workload_sha256"] = "other-workload"
    with pytest.raises(ValueError, match="workload fingerprints differ"):
        calibrate(changed_workload)


def test_calibration_summarizes_within_run_and_between_run_variance() -> None:
    values = [0.90, 0.95, 1.00, 1.00, 1.00, 1.00, 1.00, 1.05, 1.10, 1.20]
    baseline = calibrate([make_artifact(i, seconds=value) for i, value in enumerate(values)])
    assert baseline["sample_count"] == 10
    workload = baseline["workloads"]["cli_cold_start"]
    assert workload["median_seconds"] == 1.0
    assert workload["calibrated_tolerance"] > 0.05
    assert workload["sample_count"] == 10
    assert workload["between_run"]["robust_sigma"] > 0
    assert workload["within_run"]["median_sample_count"] == 3
    assert workload["within_run"]["median_absolute_deviation"] > 0
    assert len(workload["within_run"]["runs"]) == 10


def test_stable_between_run_variance_retains_five_percent_floor() -> None:
    baseline = calibrate([make_artifact(index) for index in range(10)])
    for workload in baseline["workloads"].values():
        assert workload["calibrated_tolerance"] == 0.05


def test_calibration_captures_api_request_and_repeated_rss_samples() -> None:
    baseline = calibrate([make_artifact(index) for index in range(10)])
    api = baseline["workloads"]["api_forecast_latency"]
    memory = baseline["workloads"]["streaming_scan_memory"]
    assert api["within_run"]["median_sample_count"] == 3
    assert memory["within_run"]["median_sample_count"] == 3
    assert memory["peak_rss_bytes"] == 1024


def test_calibration_rejects_missing_within_run_samples() -> None:
    reports = [make_artifact(index) for index in range(10)]
    del reports[0]["workloads"]["streaming_scan_memory"]["samples_peak_rss_bytes"]  # type: ignore[index]
    with pytest.raises(ValueError, match="within-run samples"):
        calibrate(reports)


def test_calibration_rejects_unsupported_runner_class() -> None:
    reports = [make_artifact(index) for index in range(10)]
    reports[0]["environment"]["reference_runner_label"] = None  # type: ignore[index]
    with pytest.raises(ValueError, match="GitHub-hosted Linux x64"):
        calibrate(reports)


def test_github_hosted_calibration_ignores_ephemeral_runner_instance_name() -> None:
    reports = [make_artifact(index) for index in range(10)]
    for index, report in enumerate(reports):
        runner = report["environment"]["runner"]  # type: ignore[index]
        runner["RUNNER_NAME"] = f"GitHub Actions {index}"
    baseline = calibrate(reports)
    assert baseline["sample_count"] == 10
    assert baseline["execution_mode"] == "github-actions"


def test_github_hosted_calibration_allows_memory_reservation_drift_within_one_percent() -> None:
    reports = [make_artifact(index) for index in range(10)]
    for index, report in enumerate(reports):
        report["environment"]["memory_bytes"] = (
            16_000_000_000 + index * 1_000_000  # type: ignore[index]
        )
    baseline = calibrate(reports)
    assert baseline["environment_compatibility"]["memory_relative_tolerance"] == 0.01


def test_github_hosted_calibration_rejects_memory_class_mismatch() -> None:
    reports = [make_artifact(index) for index in range(10)]
    reports[1]["environment"]["memory_bytes"] = 16_200_000_000  # type: ignore[index]
    with pytest.raises(ValueError, match="1% GitHub-hosted compatibility tolerance"):
        calibrate(reports)


def test_github_hosted_calibration_rejects_hardware_or_image_mismatch() -> None:
    reports = [make_artifact(index) for index in range(10)]
    reports[1]["environment"]["cpu_model"] = "different-cpu"  # type: ignore[index]
    with pytest.raises(ValueError, match="environments differ"):
        calibrate(reports)

    kernel_mismatch = [make_artifact(index) for index in range(10)]
    environment = cast(dict[str, Any], kernel_mismatch[1]["environment"])
    runner_image = cast(dict[str, Any], environment["runner_image"])
    runner_image["kernel_release"] = "6.9.0"
    with pytest.raises(ValueError, match="environments differ"):
        calibrate(kernel_mismatch)


def test_calibration_rejects_duplicate_run_ids() -> None:
    reports = [make_artifact(index) for index in range(10)]
    reports[1]["execution"]["workflow_run_id"] = reports[0]["execution"]["workflow_run_id"]  # type: ignore[index]
    with pytest.raises(ValueError, match="distinct GitHub Actions workflow runs"):
        calibrate(reports)


def test_calibration_rejects_artifacts_without_workflow_run_provenance() -> None:
    reports = [make_artifact(index) for index in range(10)]
    del reports[0]["execution"]  # type: ignore[misc]
    with pytest.raises(ValueError, match="execution workflow"):
        calibrate(reports)


def test_calibration_rejects_mixed_workflow_context() -> None:
    reports = [make_artifact(index) for index in range(10)]
    reports[1]["execution"]["ref"] = "refs/heads/other"  # type: ignore[index]
    with pytest.raises(ValueError, match="same source ref"):
        calibrate(reports)


def test_calibration_requires_manual_workflow_dispatch() -> None:
    reports = [make_artifact(index) for index in range(10)]
    reports[0]["execution"]["event"] = "pull_request"  # type: ignore[index]
    with pytest.raises(ValueError, match="manual workflow_dispatch"):
        calibrate(reports)


def test_comparator_uses_per_workload_calibrated_tolerance() -> None:
    baseline = make_artifact(100)
    baseline["baseline_type"] = "calibrated-performance-baseline"
    baseline["sample_count"] = 10
    for workload in baseline["workloads"].values():
        workload["calibrated_tolerance"] = 0.05
    baseline["workloads"]["cli_cold_start"]["calibrated_tolerance"] = 0.15  # type: ignore[index]
    current = make_artifact(101, seconds=1.10)
    result = compare(current, baseline, tolerance=0.05)
    assert result["workloads"]["cli_cold_start"]["regressed"] is False
    assert result["workloads"]["cli_cold_start"]["tolerance"] == 0.15


def test_calibration_rejects_invalid_measurements() -> None:
    reports = [make_artifact(index) for index in range(10)]
    reports[0]["workloads"]["cli_cold_start"]["median_seconds"] = float("nan")  # type: ignore[index]
    with pytest.raises(ValueError, match="non-positive or non-finite"):
        calibrate(reports)


def test_comparator_rejects_calibrated_baseline_provenance_mismatch() -> None:
    current = make_artifact(101)
    baseline = make_artifact(100)
    baseline["baseline_type"] = "calibrated-performance-baseline"
    baseline["sample_count"] = 10
    baseline["workload_sha256"] = "expected-workload"
    with pytest.raises(ValueError, match="workload_sha256 differs"):
        compare(current, baseline)


def test_comparator_allows_new_source_revision_against_calibrated_baseline() -> None:
    current = make_artifact(101)
    current["source_revision"] = "b" * 40
    baseline = make_artifact(100)
    baseline["baseline_type"] = "calibrated-performance-baseline"
    baseline["sample_count"] = 10
    for workload in baseline["workloads"].values():
        workload["calibrated_tolerance"] = 0.05
    result = compare(current, baseline)
    assert result["current_source_revision"] == "b" * 40
    assert result["baseline_source_revision"] == "a" * 40


@pytest.mark.parametrize("invalid", [float("nan"), float("inf"), float("-inf"), True])
def test_comparator_rejects_non_finite_or_boolean_measurements(invalid: object) -> None:
    current = make_artifact(101)
    baseline = make_artifact(100)
    current["workloads"]["cli_cold_start"]["median_seconds"] = invalid  # type: ignore[index]
    with pytest.raises(ValueError, match="invalid median_seconds"):
        compare(current, baseline)


@pytest.mark.parametrize("invalid", [float("nan"), float("inf"), True])
def test_comparator_rejects_invalid_tolerances(invalid: object) -> None:
    with pytest.raises(ValueError, match="finite"):
        compare(make_artifact(101), make_artifact(100), tolerance=invalid)  # type: ignore[arg-type]


def test_comparator_requires_calibrated_tolerance_for_every_workload() -> None:
    current = make_artifact(101)
    baseline = make_artifact(100)
    baseline["baseline_type"] = "calibrated-performance-baseline"
    baseline["sample_count"] = 10
    baseline["workload_sha256"] = current["workload_sha256"]
    baseline["seed"] = current["seed"]
    with pytest.raises(ValueError, match="invalid calibrated tolerance"):
        compare(current, baseline)


def test_calibration_accepts_ten_distinct_external_host_runs() -> None:
    reports = [make_artifact(index) for index in range(10)]
    for index, report in enumerate(reports):
        report["environment"]["reference_runner_label"] = "demand-forecast-reference"  # type: ignore[index]
        report["execution"] = {
            "mode": "external-host",
            "workflow": "external-host-reference-batch",
            "event": "external-host",
            "ref": "a" * 40,
            "workflow_run_attempt": "1",
            "external_batch_id": "batch-001",
            "external_run_id": f"external-{index}",
        }
        report["environment"]["reference_image"] = "ghcr.io/example/image@sha256:" + "a" * 64
        report["source_revision"] = "a" * 40

    baseline = calibrate(reports)
    assert baseline["sample_count"] == 10
    assert baseline["baseline_type"] == "calibrated-performance-baseline"


def test_external_calibration_rejects_duplicate_external_run_ids() -> None:
    reports = [make_artifact(index) for index in range(10)]
    for index, report in enumerate(reports):
        report["execution"] = {
            "mode": "external-host",
            "workflow": "external-host-reference-batch",
            "event": "external-host",
            "ref": "a" * 40,
            "workflow_run_attempt": "1",
            "external_batch_id": "batch-001",
            "external_run_id": f"external-{index}",
        }
    reports[1]["execution"]["external_run_id"] = "external-0"  # type: ignore[index]
    with pytest.raises(ValueError, match="distinct execution IDs"):
        calibrate(reports)
