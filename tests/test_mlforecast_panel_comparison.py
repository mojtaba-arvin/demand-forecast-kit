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
