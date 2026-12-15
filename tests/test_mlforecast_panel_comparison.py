from __future__ import annotations

from datetime import date

import polars as pl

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
