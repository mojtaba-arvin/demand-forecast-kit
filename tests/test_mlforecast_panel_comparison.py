from __future__ import annotations

from datetime import date

import polars as pl
import pytest

from evals.run_mlforecast_panel_comparison import _training_panel_for_origin


def test_global_training_panel_excludes_all_future_target_rows() -> None:
    panel = pl.DataFrame(
        {
            "series_id": ["sku-a", "sku-a", "sku-a", "sku-b", "sku-b", "sku-b"],
            "timestamp": [
                date(2024, 1, 1),
                date(2024, 1, 2),
                date(2024, 1, 3),
                date(2024, 1, 1),
                date(2024, 1, 2),
                date(2024, 1, 3),
            ],
            "demand": [1.0, 2.0, 9000.0, 4.0, 5.0, 8000.0],
            "cohort": ["dense", "dense", "dense", "intermittent", "intermittent", "intermittent"],
        }
    )

    training = _training_panel_for_origin(panel, date(2024, 1, 2))

    assert training.columns == ["unique_id", "ds", "y"]
    assert training.height == 4
    assert training.get_column("ds").max() == date(2024, 1, 2)
    assert training.get_column("y").to_list() == [1.0, 2.0, 4.0, 5.0]
    assert set(training.get_column("unique_id").to_list()) == {"sku-a", "sku-b"}


def test_paired_comparisons_use_sku_as_the_independent_cluster() -> None:
    from evals.run_mlforecast_panel_comparison import _build_paired_comparisons

    global_rows = [
        {
            "cohort": "dense",
            "series_id": f"sku-{index}",
            "mase": 0.5,
            "wape": 0.6,
            "signed_bias": -0.1,
        }
        for index in range(4)
    ]
    baseline_rows = [
        {
            "cohort": "dense",
            "model_id": "lightgbm-quantile",
            "series_id": f"sku-{index}",
            "mase": 1.0,
            "wape": 1.2,
            "signed_bias": 0.2,
        }
        for index in range(4)
    ]

    results = _build_paired_comparisons(global_rows, baseline_rows)

    assert len(results) == 3
    assert {row["metric"] for row in results} == {
        "mase",
        "wape",
        "absolute_signed_bias",
    }
    assert all(row["status"] == "evaluated" for row in results)
    assert all(row["paired_series_count"] == 4 for row in results)
    assert all(row["mean_difference"] < 0.0 for row in results)


def test_holm_adjustment_corrects_primary_comparison_family() -> None:
    from evals.run_mlforecast_panel_comparison import _apply_holm_adjustment

    rows = [
        {"status": "evaluated", "metric": "mase", "p_value": 0.01},
        {"status": "evaluated", "metric": "wape", "p_value": 0.04},
        {"status": "evaluated", "metric": "mase", "p_value": 0.03},
        {"status": "evaluated", "metric": "absolute_signed_bias", "p_value": 0.02},
    ]

    adjusted = _apply_holm_adjustment(rows)

    assert adjusted[0]["holm_adjusted_p_value"] == pytest.approx(0.03)
    assert adjusted[2]["holm_adjusted_p_value"] == pytest.approx(0.06)
    assert adjusted[1]["holm_adjusted_p_value"] == pytest.approx(0.06)
    assert adjusted[0]["holm_family_size"] == 3
    assert adjusted[3]["holm_adjusted_p_value"] is None
    assert adjusted[3]["primary_metric"] is False



def test_isolated_measurement_returns_result_and_child_peak_memory() -> None:
    import operator

    from evals.isolated_measurement import run_isolated

    measurement = run_isolated(operator.add, args=(20, 22), timeout_seconds=10.0)

    assert measurement["status"] == "success"
    assert measurement["termination_reason"] == "completed"
    assert measurement["result"] == 42
    assert measurement["exit_code"] == 0
    assert measurement["elapsed_seconds"] >= 0.0
    assert measurement["baseline_rss_mb"] is None or measurement["baseline_rss_mb"] > 0.0
    assert measurement["peak_rss_mb"] is None or measurement["peak_rss_mb"] > 0.0
    assert measurement["peak_rss_delta_mb"] is None or measurement["peak_rss_delta_mb"] >= 0.0
    assert measurement["rss_measurement_method"] in {
        "proc_statm_sampled_10ms",
        "resource_ru_maxrss_fallback",
    }


def test_isolated_measurement_reports_child_exceptions() -> None:
    from evals.isolated_measurement import run_isolated

    measurement = run_isolated(int, args=("not-a-number",), timeout_seconds=10.0)

    assert measurement["status"] == "error"
    assert measurement["termination_reason"] == "exception"
    assert measurement["error_type"] == "ValueError"
    assert "invalid literal" in measurement["error"]
    assert measurement["exit_code"] == 0
    assert measurement["baseline_rss_mb"] is None or measurement["baseline_rss_mb"] > 0.0
    assert measurement["peak_rss_delta_mb"] is None or measurement["peak_rss_delta_mb"] >= 0.0


def test_isolated_measurement_terminates_timed_out_candidate() -> None:
    from time import sleep

    from evals.isolated_measurement import run_isolated

    measurement = run_isolated(sleep, args=(2.0,), timeout_seconds=0.1)

    assert measurement["status"] == "timeout"
    assert measurement["termination_reason"] == "timeout"
    assert measurement["error_type"] == "TimeoutError"
    assert measurement["exit_code"] is not None



def test_isolated_measurement_reports_unpicklable_results() -> None:
    import os

    from evals.isolated_measurement import run_isolated

    measurement = run_isolated(open, args=(os.devnull, "r"), timeout_seconds=10.0)

    assert measurement["status"] == "error"
    assert measurement["termination_reason"] == "serialization_error"
    assert "could not be serialized" in measurement["error"]
    assert measurement["exit_code"] == 0

def _allocate_memory_for_sampling() -> int:
    import time

    payload = bytearray(16 * 1024 * 1024)
    time.sleep(0.1)
    return len(payload)


def test_isolated_measurement_samples_child_rss_growth() -> None:
    from evals.isolated_measurement import run_isolated

    measurement = run_isolated(
        _allocate_memory_for_sampling,
        timeout_seconds=10.0,
    )

    assert measurement["status"] == "success"
    if measurement["rss_measurement_method"] == "proc_statm_sampled_10ms":
        assert measurement["peak_rss_delta_mb"] >= 8.0
