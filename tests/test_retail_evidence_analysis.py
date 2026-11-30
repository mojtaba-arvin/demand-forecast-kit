# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Tests for the separated retail evidence summary."""

from __future__ import annotations

from copy import deepcopy

import pytest

from evals.analyze_retail_evidence import analyze


def artifact() -> dict:
    return {
        "benchmark": "m5-walmart-prequential-lead-time-and-chronological-demand-holdout",
        "configuration": {"global_calibration_correction_enabled": False},
        "windows": {
            "history_start": "2026-01-01",
            "calibration_start": "2026-06-30",
            "calibration_end": "2026-10-01",
            "training_end": "2026-10-01",
            "purge_start": "2026-10-02",
            "purge_end": "2026-10-15",
            "purge_days": 14,
            "holdout_start": "2026-10-16",
            "holdout_end": "2026-11-12",
            "holdout_days": 28,
        },
        "cohort_counts": {"dense": 2, "intermittent": 0, "very-intermittent": 0},
        "training_model_summaries": [{"cohort": "dense", "interval_coverages": {"0.8": 0.7}}],
        "holdout_policy_results": [{"policy": "baseline", "total_cost": 12.0}],
        "holdout_inventory_scenarios": [
            {
                "cohort": "dense",
                "model_id": "m",
                "lead_time": 7,
                "series_id": "a",
                "forecast_origin": "2026-01-01",
                "realized_lead_time_demand": 11,
                "baseline_median_demand": 10,
                "calibrated_quantiles": {"0.1": 7, "0.5": 10, "0.9": 14},
            },
            {
                "cohort": "dense",
                "model_id": "m",
                "lead_time": 7,
                "series_id": "b",
                "forecast_origin": "2026-01-01",
                "realized_lead_time_demand": 20,
                "baseline_median_demand": 12,
                "calibrated_quantiles": {"0.1": 8, "0.5": 12, "0.9": 16},
            },
        ],
    }


def test_metrics_are_separated_and_clustered() -> None:
    payload = artifact()
    report = analyze(payload)
    metrics = report["cumulative_lead_time_holdout_metrics"][0]

    assert report["global_calibration_correction_enabled"] is False
    assert report["daily_marginal_training_metrics"] == payload["training_model_summaries"]
    assert report["inventory_policy_sensitivity"]["results"] == payload["holdout_policy_results"]
    assert metrics["series_count"] == 2
    assert metrics["p80_coverage_macro_series"] == 0.5
    assert metrics["mean_cumulative_interval_width"] == 7.5
    assert metrics["mean_baseline_median_bias_actual_minus_forecast"] == 4.5
    assert metrics["mean_calibrated_median_bias_actual_minus_forecast"] == 4.5
    assert report["global_correction_gate"]["decision"] == "NO_GO"
    assert report["global_correction_gate"]["eligible"] is False
    assert len(metrics["p80_coverage_cluster_bootstrap_95ci"]) == 2


def test_global_correction_enabled_is_rejected() -> None:
    payload = artifact()
    payload["configuration"]["global_calibration_correction_enabled"] = True

    with pytest.raises(ValueError, match="must remain disabled"):
        analyze(payload)


def test_non_m5_data_is_rejected() -> None:
    payload = artifact()
    payload["benchmark"] = "uci-electricity"

    with pytest.raises(ValueError, match="M5/Walmart"):
        analyze(payload)


@pytest.mark.parametrize("lead_time", [0, 1, 30, True, 7.0])
def test_unapproved_or_malformed_lead_time_is_rejected(lead_time: object) -> None:
    payload = artifact()
    payload["holdout_inventory_scenarios"][0]["lead_time"] = lead_time

    with pytest.raises(ValueError, match="7- and 14-day"):
        analyze(payload)


def test_non_monotone_quantiles_are_rejected() -> None:
    payload = artifact()
    payload["holdout_inventory_scenarios"][0]["calibrated_quantiles"] = {
        "0.1": 8,
        "0.5": 7,
        "0.9": 9,
    }

    with pytest.raises(ValueError, match="non-negative and monotone"):
        analyze(payload)


def test_boolean_and_non_finite_demand_values_are_rejected() -> None:
    payload = artifact()
    payload["holdout_inventory_scenarios"][0]["realized_lead_time_demand"] = True

    with pytest.raises(ValueError, match="must be numeric"):
        analyze(payload)

    payload = deepcopy(artifact())
    payload["holdout_inventory_scenarios"][0]["baseline_median_demand"] = float("inf")

    with pytest.raises(ValueError, match="must be finite"):
        analyze(payload)



def test_unknown_cohort_is_rejected() -> None:
    payload = artifact()
    payload["holdout_inventory_scenarios"][0]["cohort"] = "unknown"
    with pytest.raises(ValueError, match="unknown retail cohort"):
        analyze(payload)


def test_overlapping_holdout_origins_are_rejected() -> None:
    payload = artifact()
    payload["holdout_inventory_scenarios"].append(
        {
            **payload["holdout_inventory_scenarios"][0],
            "forecast_origin": "2026-10-20",
            "series_id": "a",
        }
    )
    with pytest.raises(ValueError, match="overlapping holdout origins"):
        analyze(payload)


def test_missing_lead_time_purge_is_rejected() -> None:
    payload = artifact()
    payload["windows"]["purge_days"] = 7
    with pytest.raises(ValueError, match="purge_days must cover"):
        analyze(payload)


def test_non_chronological_windows_are_rejected() -> None:
    payload = artifact()
    payload["windows"]["purge_start"] = "2026-10-01"
    with pytest.raises(ValueError, match="not chronological"):
        analyze(payload)
