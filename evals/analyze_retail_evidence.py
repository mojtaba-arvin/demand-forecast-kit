# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Summarize M5 retail evidence without mixing marginal and lead-time metrics."""

from __future__ import annotations

import argparse
import json
import random
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from statistics import mean, pstdev
from typing import Any

REPLICATES = 2000
SEED = 42
EXPECTED_BENCHMARK = "m5-walmart-prequential-lead-time-and-chronological-demand-holdout"
COHORTS = ("dense", "intermittent", "sparse")
LEAD_TIMES = (7, 14)
MIN_SERIES_PER_COHORT = 100
MIN_NON_OVERLAPPING_WINDOWS_PER_SERIES = 30


def _finite(value: Any, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be numeric")
    result = float(value)
    if not result == result or result in (float("inf"), float("-inf")):
        raise ValueError(f"{field} must be finite")
    return result


def _date(value: Any, field: str) -> date:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be an ISO date")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{field} must be an ISO date") from exc


def _cohort(value: Any) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError("cohort must be a non-empty string")
    normalized = "sparse" if value == "very-intermittent" else value
    if normalized not in COHORTS:
        raise ValueError(f"unknown retail cohort: {value}")
    return normalized


def _interval(values: dict[str, float], seed: int) -> list[float]:
    samples = list(values.values())
    if not samples:
        raise ValueError("bootstrap requires at least one series")
    if len(samples) < 2:
        return [samples[0], samples[0]]
    rng = random.Random(seed)
    estimates = sorted(mean(rng.choices(samples, k=len(samples))) for _ in range(REPLICATES))
    lower = estimates[int(0.025 * (REPLICATES - 1))]
    upper = estimates[int(0.975 * (REPLICATES - 1))]
    return [lower, upper]


def _validate_windows(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError("artifact windows must be an object")
    names = (
        "history_start",
        "calibration_start",
        "calibration_end",
        "training_end",
        "purge_start",
        "purge_end",
        "holdout_start",
        "holdout_end",
    )
    windows = {name: _date(value.get(name), f"windows.{name}") for name in names}
    purge_days = value.get("purge_days")
    holdout_days = value.get("holdout_days")
    if (
        isinstance(purge_days, bool)
        or not isinstance(purge_days, int)
        or purge_days < max(LEAD_TIMES)
    ):
        raise ValueError("purge_days must cover the maximum evaluated lead time")
    if isinstance(holdout_days, bool) or not isinstance(holdout_days, int) or holdout_days <= 0:
        raise ValueError("holdout_days must be a positive integer")
    if not (
        windows["history_start"]
        <= windows["calibration_start"]
        <= windows["calibration_end"]
        == windows["training_end"]
        < windows["purge_start"]
        <= windows["purge_end"]
        < windows["holdout_start"]
        <= windows["holdout_end"]
    ):
        raise ValueError("calibration, purge, and holdout windows are not chronological")
    if windows["purge_start"] != windows["training_end"] + timedelta(days=1):
        raise ValueError("purge must begin immediately after the calibration window")
    if windows["purge_end"] + timedelta(days=1) != windows["holdout_start"]:
        raise ValueError("purge must end immediately before the final holdout")
    if (windows["purge_end"] - windows["purge_start"]).days + 1 != purge_days:
        raise ValueError("purge_days does not match the declared purge dates")
    if (windows["holdout_end"] - windows["holdout_start"]).days + 1 != holdout_days:
        raise ValueError("holdout_days does not match the declared holdout dates")
    return {**value, **{name: day.isoformat() for name, day in windows.items()}}


def analyze(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict) or payload.get("benchmark") != EXPECTED_BENCHMARK:
        raise ValueError("input must be an M5/Walmart benchmark artifact")
    configuration = payload.get("configuration")
    if not isinstance(configuration, dict):
        raise ValueError("artifact configuration must be an object")
    if configuration.get("global_calibration_correction_enabled") is not False:
        raise ValueError("global calibration correction must remain disabled")

    windows = _validate_windows(payload.get("windows"))
    holdout_start = _date(windows["holdout_start"], "windows.holdout_start")
    holdout_end = _date(windows["holdout_end"], "windows.holdout_end")

    scenarios = payload.get("holdout_inventory_scenarios")
    if not isinstance(scenarios, list) or not scenarios:
        raise ValueError("artifact must contain untouched holdout inventory scenarios")

    grouped: dict[tuple[str, str, int, str], list[dict[str, Any]]] = defaultdict(list)
    for index, row in enumerate(scenarios):
        if not isinstance(row, dict):
            raise ValueError(f"scenario {index} must be an object")
        lead = row.get("lead_time")
        if isinstance(lead, bool) or not isinstance(lead, int) or lead not in LEAD_TIMES:
            raise ValueError("only predeclared 7- and 14-day lead times are accepted")
        cohort = _cohort(row.get("cohort"))
        model = row.get("model_id")
        series = row.get("series_id")
        if not all(isinstance(value, str) and value for value in (model, series)):
            raise ValueError("model_id and series_id must be non-empty strings")
        origin = _date(row.get("forecast_origin"), f"scenario {index} forecast_origin")
        window_end = origin + timedelta(days=lead - 1)
        if origin < holdout_start or window_end > holdout_end:
            raise ValueError(f"scenario {index} is outside the declared final holdout")
        normalized = dict(row)
        normalized["cohort"] = cohort
        normalized["_origin"] = origin
        grouped[(cohort, model, lead, series)].append(normalized)

    cohorts: dict[tuple[str, str, int], list[dict[str, Any]]] = defaultdict(list)
    for (cohort, model, lead, series), rows in grouped.items():
        ordered = sorted(rows, key=lambda row: row["_origin"])
        previous_end: date | None = None
        hits: list[float] = []
        widths: list[float] = []
        calibrated_biases: list[float] = []
        baseline_biases: list[float] = []
        for row in ordered:
            origin = row["_origin"]
            if previous_end is not None and origin <= previous_end:
                raise ValueError(
                    f"overlapping holdout origins for {cohort}/{model}/{series}/{lead}-day lead"
                )
            previous_end = origin + timedelta(days=lead - 1)

            quantiles = row.get("calibrated_quantiles")
            if not isinstance(quantiles, dict) or not all(
                key in quantiles for key in ("0.1", "0.5", "0.9")
            ):
                raise ValueError("holdout quantiles must contain 0.1, 0.5, and 0.9")
            lower, median, upper = (
                _finite(quantiles[key], f"quantile {key}") for key in ("0.1", "0.5", "0.9")
            )
            if not 0 <= lower <= median <= upper:
                raise ValueError("holdout quantiles must be non-negative and monotone")
            actual = _finite(row.get("realized_lead_time_demand"), "realized_lead_time_demand")
            baseline = _finite(row.get("baseline_median_demand"), "baseline_median_demand")
            if actual < 0 or baseline < 0:
                raise ValueError("realized and baseline demand must be non-negative")
            hits.append(float(lower <= actual <= upper))
            widths.append(upper - lower)
            calibrated_biases.append(actual - median)
            baseline_biases.append(actual - baseline)

        cohorts[(cohort, model, lead)].append(
            {
                "series_id": series,
                "origin_count": len(rows),
                "p80_coverage": mean(hits),
                "mean_interval_width": mean(widths),
                "mean_calibrated_median_bias": mean(calibrated_biases),
                "mean_baseline_median_bias": mean(baseline_biases),
                "mean_absolute_calibrated_median_bias": mean(
                    abs(value) for value in calibrated_biases
                ),
                "mean_absolute_baseline_median_bias": mean(abs(value) for value in baseline_biases),
            }
        )

    lead_metrics = []
    for (cohort, model, lead), rows in sorted(cohorts.items()):
        coverage = {row["series_id"]: row["p80_coverage"] for row in rows}
        widths = {row["series_id"]: row["mean_interval_width"] for row in rows}
        calibrated_bias = {row["series_id"]: row["mean_calibrated_median_bias"] for row in rows}
        baseline_bias = {row["series_id"]: row["mean_baseline_median_bias"] for row in rows}
        ordered_coverage = sorted(coverage.values())
        p10_coverage = ordered_coverage[int(0.1 * (len(ordered_coverage) - 1))]
        coverage_interval = _interval(coverage, SEED + lead)
        lead_metrics.append(
            {
                "cohort": cohort,
                "model_id": model,
                "lead_time_days": lead,
                "series_count": len(rows),
                "mean_origins_per_series": mean(row["origin_count"] for row in rows),
                "minimum_origins_per_series": min(row["origin_count"] for row in rows),
                "p80_coverage_macro_series": mean(coverage.values()),
                "p80_coverage_series_p10": p10_coverage,
                "p80_coverage_series_min": min(coverage.values()),
                "p80_coverage_series_max": max(coverage.values()),
                "p80_coverage_series_sd": pstdev(coverage.values()) if len(rows) > 1 else 0.0,
                "p80_coverage_cluster_bootstrap_95ci": coverage_interval,
                "mean_cumulative_interval_width": mean(widths.values()),
                "interval_width_cluster_bootstrap_95ci": _interval(widths, SEED + 100 + lead),
                "mean_calibrated_median_bias_actual_minus_forecast": mean(calibrated_bias.values()),
                "mean_baseline_median_bias_actual_minus_forecast": mean(baseline_bias.values()),
                "calibrated_bias_cluster_bootstrap_95ci": _interval(
                    calibrated_bias, SEED + 200 + lead
                ),
                "series": sorted(rows, key=lambda row: row["series_id"]),
                "interpretation": (
                    "Cumulative lead-time holdout metrics; series are bootstrap units."
                ),
            }
        )

    gate_reasons: list[str] = []
    cohort_series: dict[str, set[str]] = {cohort: set() for cohort in COHORTS}
    for cohort, _model, _lead, series in grouped:
        cohort_series[cohort].add(series)
    for cohort in COHORTS:
        count = len(cohort_series[cohort])
        if count < MIN_SERIES_PER_COHORT:
            gate_reasons.append(
                f"{cohort}: {count} eligible SKU-location series; "
                f"requires at least {MIN_SERIES_PER_COHORT}"
            )
        for lead in LEAD_TIMES:
            metrics = [
                item for item in lead_metrics
                if item["cohort"] == cohort and item["lead_time_days"] == lead
            ]
            if not metrics:
                gate_reasons.append(f"{cohort}: no {lead}-day holdout evidence")
                continue
            for item in metrics:
                if item["minimum_origins_per_series"] < MIN_NON_OVERLAPPING_WINDOWS_PER_SERIES:
                    gate_reasons.append(
                        f"{cohort}/{item['model_id']}/{lead}-day: "
                        f"minimum {item['minimum_origins_per_series']} non-overlapping windows "
                        f"per series; requires {MIN_NON_OVERLAPPING_WINDOWS_PER_SERIES}"
                    )
                if item["p80_coverage_macro_series"] < 0.80:
                    gate_reasons.append(
                        f"{cohort}/{item['model_id']}/{lead}-day: P80 coverage below 0.80"
                    )
                if item["p80_coverage_cluster_bootstrap_95ci"][0] < 0.80:
                    gate_reasons.append(
                        f"{cohort}/{item['model_id']}/{lead}-day: P80 cluster-bootstrap "
                        "lower bound below 0.80"
                    )
                if item["p80_coverage_series_p10"] < 0.75:
                    gate_reasons.append(
                        f"{cohort}/{item['model_id']}/{lead}-day: 10th percentile series "
                        "coverage below 0.75"
                    )

    gate_reasons.extend(
        [
            (
                "M5 is one demand-only source; a second independently verified "
                "retail source is required"
            ),
            "M5 contains no observed stock, purchase orders, receipts, or supplier lead times",
            (
                "M5 inventory positions and policy costs are assumptions, not "
                "observed replenishment economics"
            ),
            "an uncorrected interval-width comparator is not present in this artifact",
        ]
    )
    gate = {
        "eligible": not gate_reasons,
        "decision": "GO" if not gate_reasons else "NO_GO",
        "required_series_per_cohort": MIN_SERIES_PER_COHORT,
        "required_non_overlapping_windows_per_series_and_lead_time": (
            MIN_NON_OVERLAPPING_WINDOWS_PER_SERIES
        ),
        "observed_series_per_cohort": {
            cohort: len(cohort_series[cohort]) for cohort in COHORTS
        },
        "reasons": gate_reasons,
    }

    return {
        "schema_version": 2,
        "analysis": "retail-evidence-separated-summary",
        "source_benchmark": EXPECTED_BENCHMARK,
        "source_provenance": payload.get("provenance", {}),
        "windows": windows,
        "global_calibration_correction_enabled": False,
        "global_correction_gate": gate,
        "daily_marginal_training_metrics": payload.get("training_model_summaries", []),
        "cumulative_lead_time_holdout_metrics": lead_metrics,
        "inventory_policy_sensitivity": {
            "results": payload.get("holdout_policy_results", []),
            "assumption_boundary": (
                "M5 has no observed inventory, purchase orders, receipts, or supplier lead times. "
                "Inventory positions and cost weights are synthetic assumptions, not empirical "
                "replenishment costs or service outcomes."
            ),
        },
        "evidence_limitations": [
            (
                "M5 is independent demand evidence relative to UCI Online Retail, "
                "but has no observed inventory or receipts."
            ),
            (
                "The M5 runner uses a lead-time-sized purge and a final chronological holdout; "
                "this analyzer verifies those declared date boundaries."
            ),
            (
                "A 28-day holdout yields few non-overlapping origins and cannot "
                "establish independent replication."
            ),
            "Overlapping holdout origins are rejected rather than treated as independent samples.",
            "This analysis does not tune calibration, select models, or enable global correction.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument(
        "--output", type=Path, default=Path("artifacts/retail-evidence-summary.json")
    )
    args = parser.parse_args()
    report = analyze(json.loads(args.input.read_text(encoding="utf-8")))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "output": str(args.output),
                "lead_time_groups": len(report["cumulative_lead_time_holdout_metrics"]),
                "global_calibration_correction_enabled": False,
                "global_correction_gate": report["global_correction_gate"]["decision"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
