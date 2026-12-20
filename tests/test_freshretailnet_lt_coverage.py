# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Tests for FreshRetailNet-LT chronology and per-series coverage screening."""

from datetime import date, timedelta

import polars as pl
import pytest

from scripts.qualify_freshretailnet_lt_coverage import summarize_coverage


def _rows(series: int, days: int, active_days: int, start: date) -> list[dict[str, object]]:
    records: list[dict[str, object]] = []
    for offset in range(days):
        records.append(
            {
                "city_id": 1,
                "store_id": 10 + series,
                "management_group_id": 2,
                "first_category_id": 3,
                "second_category_id": 4,
                "third_category_id": 5,
                "product_id": 100 + series,
                "dt": (start + timedelta(days=offset)).isoformat(),
                "sale_amount": 1.0 if offset < active_days else 0.0,
                "hours_sale": [0.0] * 24,
                "stock_hour6_22_cnt": 0,
                "hours_stock_status": [0] * 24,
                "discount": 1.0,
                "holiday_flag": 0,
                "activity_flag": 0,
                "precpt": 0.0,
                "avg_temperature": 20.0,
                "avg_humidity": 50.0,
                "avg_wind_level": 1.0,
            }
        )
    return records


def _splits() -> tuple[pl.DataFrame, pl.DataFrame]:
    start = date(2024, 1, 1)
    train_rows = (
        _rows(0, 614, 90, start)
        + _rows(1, 614, 9, start)
        + _rows(2, 614, 8, start)
        + _rows(3, 614, 7, start)
    )
    eval_rows = _rows(0, 1, 1, start + timedelta(days=614))
    eval_rows += _rows(4, 1, 1, start + timedelta(days=614))
    return pl.DataFrame(train_rows), pl.DataFrame(eval_rows)


def test_freshretailnet_lt_reports_frozen_cohorts_and_614_day_floor() -> None:
    train, evaluation = _splits()

    report, coverage = summarize_coverage(train, evaluation)

    assert report["source"]["dataset_id"] == "Dingdong-Inc/FreshRetailNet-LT"
    assert "timezone semantics are not documented" in report["source"]["date_semantics"]
    assert report["source_missingness"]["imputation_performed"] is False
    assert set(report["source_missingness"]["train_column_null_counts"].values()) == {0}
    assert report["train"]["series_count"] == 4
    assert report["evaluation"]["labels_excluded_from_cohort_and_eligibility"] is True
    assert report["split_integrity"]["strict_global_chronology"] is True
    assert report["split_integrity"]["train_eval_date_overlap_count"] == 0
    assert report["split_integrity"]["series_present_in_both_splits"] == 1
    assert report["chronology_floor"]["minimum_pre_calibration_days"] == 614
    assert report["chronology_floor"]["series_meeting_floor"] == 4
    assert report["chronology_floor"]["full_issue_75_eligibility_claimed"] is False
    assert report["chronology_floor"]["by_cohort"]["dense"]["series_count"] == 1
    assert report["chronology_floor"]["by_cohort"]["intermittent"]["series_count"] == 1
    assert report["chronology_floor"]["by_cohort"]["sparse"]["series_count"] == 1
    assert report["cohort_definition"]["below_sparse_minimum"] == 1
    assert coverage.filter(pl.col("cohort") == "dense")["active_days_initial_180d"].item() == 90


def test_freshretailnet_lt_detects_calendar_gaps_in_longest_run() -> None:
    train, evaluation = _splits()
    train = train.filter(
        ~(
            (pl.col("store_id") == 10)
            & (pl.col("dt") == "2024-10-27")
        )
    )

    report, coverage = summarize_coverage(train, evaluation)
    dense = coverage.filter(pl.col("cohort") == "dense").row(0, named=True)

    assert dense["missing_calendar_days"] == 1
    assert dense["longest_consecutive_days"] < 614
    assert report["chronology_floor"]["series_meeting_floor"] == 3


def test_freshretailnet_lt_flags_non_chronological_eval_split() -> None:
    train, evaluation = _splits()
    evaluation = evaluation.with_columns(pl.lit("2024-01-01").alias("dt"))

    report, _ = summarize_coverage(train, evaluation)

    assert report["split_integrity"]["strict_global_chronology"] is False
    assert report["split_integrity"]["train_eval_date_overlap_count"] == 1


def test_freshretailnet_lt_rejects_duplicate_series_day_rows() -> None:
    train, evaluation = _splits()
    train = pl.concat([train, train.head(1)])

    with pytest.raises(ValueError, match="duplicate hierarchy-key/day"):
        summarize_coverage(train, evaluation)
