from __future__ import annotations

from datetime import date, timedelta

import polars as pl

from evals.run_uci_electricity_mlforecast_comparison import build_electricity_panel


def test_electricity_cohorts_are_frozen_from_initial_training_window() -> None:
    start = date(2020, 1, 1)
    rows: list[dict[str, object]] = []
    profiles = {
        "client-dense": lambda day: 1.0,
        "client-intermittent": lambda day: 1.0 if day < 20 else 0.0,
        "client-very-intermittent": lambda day: (
            1.0 if day < 8 or day >= 365 else 0.0
        ),
    }
    for series_id, demand_at in profiles.items():
        for offset in range(372):
            rows.append(
                {
                    "series_id": series_id,
                    "timestamp": start + timedelta(days=offset),
                    "demand": demand_at(offset),
                }
            )
    daily = pl.DataFrame(rows)

    panel, counts = build_electricity_panel(daily, max_series_per_cohort=1)

    assert counts == {"dense": 1, "intermittent": 1, "very-intermittent": 1}
    cohort_map = {
        row["series_id"]: row["cohort"]
        for row in panel.select("series_id", "cohort").unique().to_dicts()
    }
    assert cohort_map == {
        "client-dense": "dense",
        "client-intermittent": "intermittent",
        "client-very-intermittent": "very-intermittent",
    }
    assert panel.get_column("timestamp").max() == start + timedelta(days=371)
