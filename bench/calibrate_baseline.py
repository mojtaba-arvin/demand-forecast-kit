"""Build a variance-aware baseline from independent full-profile artifacts."""

from __future__ import annotations

import argparse
import json
import math
import statistics
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from bench.compare_baselines import _WORKLOAD_IDENTITY_FIELDS

_WORKLOAD_METRICS = {
    "cli_cold_start": "median_seconds",
    "parquet_scan_validation": "median_seconds",
    "statistical_series_throughput": "median_seconds",
    "api_forecast_latency": "median_seconds",
    "streaming_scan_memory": "peak_rss_bytes",
}

_WORKLOAD_SAMPLE_FIELDS = {
    "cli_cold_start": "samples_seconds",
    "parquet_scan_validation": "samples_seconds",
    "statistical_series_throughput": "samples_seconds",
    "api_forecast_latency": "samples_seconds",
    "streaming_scan_memory": "samples_peak_rss_bytes",
}


_GITHUB_HOSTED_MEMORY_RELATIVE_TOLERANCE = 0.01


def _finite_positive_samples(value: Any, *, name: str, field: str) -> list[float]:
    if not isinstance(value, list) or len(value) < 3:
        raise ValueError(f"workload {name} requires at least 3 within-run samples in {field}")
    samples: list[float] = []
    for sample in value:
        if isinstance(sample, bool) or not isinstance(sample, (int, float)):
            raise ValueError(f"workload {name} contains an invalid sample in {field}")
        numeric = float(sample)
        if not math.isfinite(numeric) or numeric <= 0.0:
            raise ValueError(
                f"workload {name} contains a non-positive or non-finite sample in {field}"
            )
        samples.append(numeric)
    return samples


def _robust_summary(samples: list[float]) -> dict[str, float]:
    center = statistics.median(samples)
    mad = statistics.median(abs(value - center) for value in samples)
    robust_sigma = 1.4826 * mad
    return {
        "median": center,
        "median_absolute_deviation": mad,
        "robust_sigma": robust_sigma,
        "relative_noise": robust_sigma / center,
    }


def _assert_compatible_environment(
    reference: dict[str, Any],
    candidate: dict[str, Any],
    *,
    runner_label: str,
) -> None:
    expected = dict(reference)
    observed = dict(candidate)
    if runner_label == "github-hosted-linux-x64":
        expected_memory = expected.pop("memory_bytes", None)
        observed_memory = observed.pop("memory_bytes", None)
        for value in (expected_memory, observed_memory):
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError("GitHub-hosted artifacts must include positive memory_bytes")
        relative_memory_delta = abs(expected_memory - observed_memory) / max(
            expected_memory, observed_memory
        )
        if relative_memory_delta > _GITHUB_HOSTED_MEMORY_RELATIVE_TOLERANCE:
            raise ValueError(
                "benchmark memory differs beyond the 1% GitHub-hosted compatibility tolerance"
            )
        expected_runner = dict(expected.get("runner", {}))
        observed_runner = dict(observed.get("runner", {}))
        # Hosted runner instance names are ephemeral; retain them in raw reports.
        expected_runner.pop("RUNNER_NAME", None)
        observed_runner.pop("RUNNER_NAME", None)
        expected["runner"] = expected_runner
        observed["runner"] = observed_runner
    if observed != expected:
        raise ValueError("benchmark environments differ; calibration is not valid")


def calibrate(
    artifacts: list[dict[str, Any]],
    *,
    minimum_runs: int = 10,
    minimum_tolerance: float = 0.05,
    sigma_multiplier: float = 3.0,
) -> dict[str, Any]:
    if minimum_runs < 10:
        raise ValueError("minimum_runs must be >= 10")
    if len(artifacts) < minimum_runs:
        raise ValueError(f"at least {minimum_runs} independent artifacts are required")
    if not math.isfinite(minimum_tolerance) or not 0.0 <= minimum_tolerance < 1.0:
        raise ValueError("minimum_tolerance must be finite and in [0, 1)")
    if not math.isfinite(sigma_multiplier) or sigma_multiplier <= 0.0:
        raise ValueError("sigma_multiplier must be finite and > 0")

    execution_ids = [item.get("execution_id") for item in artifacts]
    if any(not isinstance(value, str) or not value for value in execution_ids):
        raise ValueError("every artifact must contain a non-empty execution_id")
    if len(set(execution_ids)) != len(execution_ids):
        raise ValueError("artifacts must have distinct execution_id values")

    execution_metadata = [
        item.get("execution") if isinstance(item.get("execution"), dict) else {}
        for item in artifacts
    ]
    execution_mode = execution_metadata[0].get("mode", "github-actions")
    if any(item.get("mode", "github-actions") != execution_mode for item in execution_metadata):
        raise ValueError(
            "calibration artifacts mix GitHub Actions and external-host execution modes"
        )
    workflow_names = [item.get("workflow") for item in execution_metadata]
    workflow_events = [item.get("event") for item in execution_metadata]
    workflow_refs = [item.get("ref") for item in execution_metadata]
    workflow_attempts = [item.get("workflow_run_attempt") for item in execution_metadata]
    if any(not isinstance(value, str) or not value for value in workflow_names):
        raise ValueError("every artifact must identify its execution workflow")
    if len(set(workflow_names)) != 1:
        raise ValueError("artifacts must come from the same execution workflow")
    if any(not isinstance(value, str) or not value for value in workflow_refs):
        raise ValueError("every artifact must identify its source ref")
    if len(set(workflow_refs)) != 1:
        raise ValueError("artifacts must use the same source ref")
    if any(not isinstance(value, str) or not value.isdecimal() for value in workflow_attempts):
        raise ValueError("every artifact must identify its execution attempt")
    workflow_run_ids: list[str] = []
    external_run_ids: list[str] = []
    if execution_mode == "external-host":
        external_ids = [item.get("external_run_id") for item in execution_metadata]
        batch_ids = [item.get("external_batch_id") for item in execution_metadata]
        if any(not isinstance(value, str) or not value for value in external_ids):
            raise ValueError("every external artifact must identify its external_run_id")
        if len(set(external_ids)) != len(external_ids):
            raise ValueError("external artifacts must come from distinct execution IDs")
        external_run_ids = [str(value) for value in external_ids]
        if (
            any(not isinstance(value, str) or not value for value in batch_ids)
            or len(set(batch_ids)) != 1
        ):
            raise ValueError("external artifacts must belong to one non-empty batch ID")
        if any(value != "external-host" for value in workflow_events):
            raise ValueError("external calibration requires external-host execution events")
    elif execution_mode == "github-actions":
        workflow_run_ids = [item.get("workflow_run_id") for item in execution_metadata]
        if any(not isinstance(value, str) or not value.isdecimal() for value in workflow_run_ids):
            raise ValueError("every artifact must identify its GitHub Actions workflow_run_id")
        if len(set(workflow_run_ids)) != len(workflow_run_ids):
            raise ValueError("artifacts must come from distinct GitHub Actions workflow runs")
        if any(value != "workflow_dispatch" for value in workflow_events):
            raise ValueError("calibration artifacts must come from manual workflow_dispatch runs")
    else:
        raise ValueError(f"unsupported calibration execution mode: {execution_mode}")

    first = artifacts[0]
    if first.get("schema_version") != 2 or first.get("profile") != "full":
        raise ValueError("calibration requires schema version 2 full-profile artifacts")
    source_revision = first.get("source_revision")
    if not isinstance(source_revision, str) or not source_revision:
        raise ValueError("artifacts must identify a source_revision")
    environment = first.get("environment")
    workload_sha256 = first.get("workload_sha256")
    seed = first.get("seed")
    workloads = first.get("workloads")
    if not isinstance(environment, dict) or not isinstance(workloads, dict):
        raise ValueError("artifact environment and workloads must be objects")
    if not isinstance(workload_sha256, str) or not workload_sha256:
        raise ValueError("artifacts must include workload_sha256")

    accepted_runner_labels = {"github-hosted-linux-x64", "demand-forecast-reference"}
    runner_label = environment.get("reference_runner_label")
    if runner_label not in accepted_runner_labels:
        raise ValueError(
            "calibration requires a GitHub-hosted Linux x64 or an explicitly configured "
            "reference runner"
        )
    if execution_mode == "github-actions" and runner_label != "github-hosted-linux-x64":
        raise ValueError(
            "GitHub Actions calibration must use the GitHub-hosted Linux x64 runner class"
        )
    runner = environment.get("runner")
    if not isinstance(runner, dict):
        raise ValueError("artifacts must include runner identity metadata")
    if str(runner.get("RUNNER_OS", "")).lower() != "linux":
        raise ValueError("calibration requires a Linux reference runner")
    if str(runner.get("RUNNER_ARCH", "")).lower() not in {"x64", "x86_64"}:
        raise ValueError("calibration requires an x64 reference runner")
    if not isinstance(runner.get("RUNNER_NAME"), str) or not runner["RUNNER_NAME"]:
        raise ValueError("artifacts must identify the reference runner name")
    runner_image = environment.get("runner_image")
    if not isinstance(runner_image, dict) or not isinstance(
        runner_image.get("kernel_release"), str
    ):
        raise ValueError("artifacts must identify the runner image and kernel")
    if not isinstance(environment.get("cpu_model"), str) or not environment["cpu_model"]:
        raise ValueError("artifacts must identify the CPU model")
    cpu_count = environment.get("cpu_count")
    if isinstance(cpu_count, bool) or not isinstance(cpu_count, int) or cpu_count <= 0:
        raise ValueError("artifacts must identify a positive CPU count")
    if runner_label == "github-hosted-linux-x64":
        memory_bytes = environment.get("memory_bytes")
        if isinstance(memory_bytes, bool) or not isinstance(memory_bytes, int) or memory_bytes <= 0:
            raise ValueError("GitHub-hosted artifacts must include positive memory_bytes")
    os_release = runner_image.get("os_release")
    if not isinstance(os_release, dict) or not (
        os_release.get("PRETTY_NAME") or os_release.get("ID")
    ):
        raise ValueError("artifacts must identify the runner operating-system image")
    dependencies = environment.get("dependencies")
    if not isinstance(dependencies, dict) or not dependencies:
        raise ValueError("artifacts must include dependency versions")
    if any(
        not isinstance(name, str) or not isinstance(value, str)
        for name, value in dependencies.items()
    ):
        raise ValueError("dependency names and versions must be strings")

    for index, artifact in enumerate(artifacts):
        if artifact.get("schema_version") != 2 or artifact.get("profile") != "full":
            raise ValueError(f"artifact {index} is not a schema version 2 full-profile run")
        candidate_environment = artifact.get("environment")
        if not isinstance(candidate_environment, dict):
            raise ValueError("artifact environment must be an object")
        _assert_compatible_environment(
            environment,
            candidate_environment,
            runner_label=runner_label,
        )
        if artifact.get("source_revision") != source_revision:
            raise ValueError("source revisions differ; calibration is not valid")
        if artifact.get("workload_sha256") != workload_sha256:
            raise ValueError("workload fingerprints differ; calibration is not valid")
        if artifact.get("seed") != seed:
            raise ValueError("benchmark seeds differ; calibration is not valid")
        if set(artifact.get("workloads", {})) != set(workloads):
            raise ValueError("benchmark workload sets differ")

    calibrated_workloads: dict[str, dict[str, Any]] = {}
    for name, metric in _WORKLOAD_METRICS.items():
        if name not in workloads:
            raise ValueError(f"required benchmark workload is missing: {name}")
        identity_fields = _WORKLOAD_IDENTITY_FIELDS[name]
        sample_field = _WORKLOAD_SAMPLE_FIELDS[name]
        between_run_samples: list[float] = []
        within_run_summaries: list[dict[str, float | int]] = []
        for index, artifact in enumerate(artifacts):
            workload = artifact["workloads"][name]
            reference = workloads[name]
            for field in identity_fields:
                if field not in workload or field not in reference:
                    raise ValueError(f"workload {name} is missing identity field {field}")
                if workload[field] != reference[field]:
                    raise ValueError(f"workload {name} identity differs at {field}")

            samples = _finite_positive_samples(
                workload.get(sample_field), name=name, field=sample_field
            )
            within = _robust_summary(samples)
            measured = workload.get(metric)
            if isinstance(measured, bool) or not isinstance(measured, (int, float)):
                raise ValueError(f"artifact {index} has invalid {metric} for {name}")
            measured_value = float(measured)
            if not math.isfinite(measured_value) or measured_value <= 0.0:
                raise ValueError(f"artifact {index} has non-positive or non-finite {metric}")
            if not math.isclose(within["median"], measured_value, rel_tol=1e-9, abs_tol=1e-9):
                raise ValueError(
                    f"artifact {index} {metric} does not match its within-run sample median"
                )
            between_run_samples.append(measured_value)
            within_run_summaries.append(
                {
                    "sample_count": len(samples),
                    "median": within["median"],
                    "median_absolute_deviation": within["median_absolute_deviation"],
                    "robust_sigma": within["robust_sigma"],
                    "relative_noise": within["relative_noise"],
                }
            )

        between = _robust_summary(between_run_samples)
        calibrated_tolerance = max(
            minimum_tolerance,
            sigma_multiplier * between["relative_noise"],
        )
        within_mads = [float(item["median_absolute_deviation"]) for item in within_run_summaries]
        within_sigmas = [float(item["robust_sigma"]) for item in within_run_summaries]
        within_relative_noise = [float(item["relative_noise"]) for item in within_run_summaries]
        calibrated_workloads[name] = {
            **{field: workloads[name][field] for field in identity_fields},
            metric: between["median"],
            "sample_count": len(between_run_samples),
            "samples": between_run_samples,
            "between_run": {
                "median_absolute_deviation": between["median_absolute_deviation"],
                "robust_sigma": between["robust_sigma"],
                "relative_noise": between["relative_noise"],
            },
            "within_run": {
                "sample_counts": [int(item["sample_count"]) for item in within_run_summaries],
                "median_sample_count": statistics.median(
                    int(item["sample_count"]) for item in within_run_summaries
                ),
                "median_absolute_deviation": statistics.median(within_mads),
                "median_robust_sigma": statistics.median(within_sigmas),
                "median_relative_noise": statistics.median(within_relative_noise),
                "runs": within_run_summaries,
            },
            "calibrated_tolerance": calibrated_tolerance,
        }

    return {
        "schema_version": 1,
        "baseline_type": "calibrated-performance-baseline",
        "calibrated_at": datetime.now(UTC).isoformat(),
        "sample_count": len(artifacts),
        "execution_ids": execution_ids,
        "workflow_run_ids": workflow_run_ids,
        "external_run_ids": external_run_ids,
        "execution_mode": execution_mode,
        "workflow": workflow_names[0],
        "workflow_event": workflow_events[0],
        "workflow_ref": workflow_refs[0],
        "workflow_run_attempts": workflow_attempts,
        "source_revision": source_revision,
        "workload_sha256": workload_sha256,
        "profile": "full",
        "seed": seed,
        "environment": environment,
        "environment_compatibility": {
            "memory_relative_tolerance": (
                _GITHUB_HOSTED_MEMORY_RELATIVE_TOLERANCE
                if runner_label == "github-hosted-linux-x64"
                else 0.0
            ),
            "cpu_model": "exact",
            "cpu_count": "exact",
            "kernel_release": "exact",
            "os_release": "exact",
            "python_and_dependencies": "exact",
            "runner_name": "ignored" if runner_label == "github-hosted-linux-x64" else "exact",
        },
        "calibration_method": "median_of_independent_runs_with_scaled_mad",
        "minimum_tolerance": minimum_tolerance,
        "sigma_multiplier": sigma_multiplier,
        "workloads": calibrated_workloads,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifacts", nargs="+", type=Path)
    parser.add_argument("--minimum-runs", type=int, default=10)
    parser.add_argument("--minimum-tolerance", type=float, default=0.05)
    parser.add_argument("--sigma-multiplier", type=float, default=3.0)
    parser.add_argument("--output", type=Path, default=Path("artifacts/calibrated-baseline.json"))
    args = parser.parse_args()

    reports = [json.loads(path.read_text(encoding="utf-8")) for path in args.artifacts]
    baseline = calibrate(
        reports,
        minimum_runs=args.minimum_runs,
        minimum_tolerance=args.minimum_tolerance,
        sigma_multiplier=args.sigma_multiplier,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(baseline, sort_keys=True, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(f"calibrated_baseline={args.output}")
    print(f"independent_runs={baseline['sample_count']}")
    for name, workload in baseline["workloads"].items():
        print(
            f"{name}: between_run_tolerance={workload['calibrated_tolerance']:.4%} "
            f"within_run_noise={workload['within_run']['median_relative_noise']:.4%}"
        )


if __name__ == "__main__":
    main()
