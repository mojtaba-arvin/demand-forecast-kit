# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
from __future__ import annotations

from datetime import date, timedelta

import polars as pl
import pytest

from evals.cold_start_cohorts import build_cold_start_panel, mase_scale_denominator


def _daily_panel(days: int = 40) -> pl.DataFrame:
    start = date(2024, 1, 1)
    rows: list[dict[str, object]] = []
    for series_id in ("sku-dense", "sku-intermittent", "sku-zero", "sku-short"):
        series_days = 10 if series_id == "sku-short" else days
        for offset in range(series_days):
            if series_id == "sku-dense":
                demand = 10.0
            elif series_id == "sku-intermittent":
                demand = 5.0 if offset in {1, 5, 12, 19, 26, 33} else 0.0
            else:
                demand = 0.0
            rows.append(
                {
                    "series_id": series_id,
                    "timestamp": start + timedelta(days=offset),
                    "demand": demand,
                }
            )
    return pl.DataFrame(rows)


def _cohorts(panel: pl.DataFrame) -> dict[str, str]:
    return {
        str(group.get_column("series_id")[0]): str(group.get_column("cohort")[0])
        for group in panel.partition_by("series_id", maintain_order=True)
    }


def test_mase_scale_denominator_is_explicit_for_short_histories() -> None:
    assert mase_scale_denominator([1.0] * 7, season_length=7) is None
    assert mase_scale_denominator([1.0] * 14, season_length=7) is None
    assert mase_scale_denominator(list(range(14)), season_length=7) == 7.0


def test_short_history_cohorts_use_only_initial_window() -> None:
    daily = _daily_panel()
    panel, counts, eligibility = build_cold_start_panel(
        daily, history_days=7, horizon_days=7
    )

    assert _cohorts(panel) == {
        "sku-dense": "dense",
        "sku-intermittent": "intermittent",
        "sku-zero": "very-intermittent",
    }
    assert counts == {"dense": 1, "intermittent": 1, "very-intermittent": 1}
    assert eligibility["total_series_count"] == 4
    assert eligibility["complete_calendar_series_count"] == 3
    assert eligibility["eligible_series_count"] == 3
    assert eligibility["excluded_incomplete_calendar_count"] == 1
    assert eligibility["selected_series_count"] == 3
    assert panel.get_column("cohort").is_not_null().all()


@pytest.mark.parametrize("history_days", [1, 7, 14, 30])
def test_all_declared_cold_start_history_boundaries_are_selectable(
    history_days: int,
) -> None:
    panel, counts, eligibility = build_cold_start_panel(
        _daily_panel(),
        history_days=history_days,
        horizon_days=7,
    )

    assert sum(counts.values()) >= 2
    assert eligibility["required_observations"] == history_days + 7
    assert panel.get_column("cohort").is_not_null().all()


def test_future_target_changes_do_not_change_initial_cohort_assignment() -> None:
    daily = _daily_panel()
    altered = daily.with_columns(
        pl.when(pl.col("timestamp") >= date(2024, 1, 8))
        .then(pl.lit(99999.0))
        .otherwise(pl.col("demand"))
        .alias("demand")
    )

    original_panel, _, _ = build_cold_start_panel(daily, history_days=7)
    altered_panel, _, _ = build_cold_start_panel(altered, history_days=7)

    assert _cohorts(original_panel) == _cohorts(altered_panel)


@pytest.mark.parametrize("history_days", [1, 7, 14, 30])
def test_incomplete_calendar_series_is_excluded(history_days: int) -> None:
    panel, counts, eligibility = build_cold_start_panel(
        _daily_panel(),
        history_days=history_days,
        horizon_days=7,
    )

    assert "sku-short" not in _cohorts(panel)
    assert sum(counts.values()) == 3
    assert eligibility["excluded_incomplete_calendar_count"] == 1


def test_daily_calendar_gaps_are_rejected() -> None:
    daily = _daily_panel().filter(pl.col("timestamp") != date(2024, 1, 5))

    with pytest.raises(ValueError, match="gap-free daily calendar"):
        build_cold_start_panel(daily, history_days=7)


def test_history_window_must_be_between_one_and_thirty_days() -> None:
    daily = _daily_panel()

    with pytest.raises(ValueError, match="between 1 and 30"):
        build_cold_start_panel(daily, history_days=0)
    with pytest.raises(ValueError, match="between 1 and 30"):
        build_cold_start_panel(daily, history_days=31)


def test_cohort_selection_is_deterministic_and_bounded() -> None:
    daily = pl.concat(
        [
            _daily_panel(),
            _daily_panel().with_columns(
                pl.col("series_id").str.replace("sku-", "sku-extra-")
            ),
        ]
    )

    first, first_counts, first_eligibility = build_cold_start_panel(
        daily, history_days=7, max_series_per_cohort=1
    )
    second, second_counts, second_eligibility = build_cold_start_panel(
        daily, history_days=7, max_series_per_cohort=1
    )

    assert _cohorts(first) == _cohorts(second)
    assert first_counts == second_counts
    assert first_eligibility == second_eligibility
    assert first_eligibility["unselected_due_to_cohort_cap_count"] == 3
    assert all(value <= 1 for value in first_counts.values())
