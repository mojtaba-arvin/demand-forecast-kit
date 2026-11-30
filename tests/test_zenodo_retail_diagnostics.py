# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Tests for chronological Zenodo receipt-recency diagnostics."""

from datetime import date, timedelta

import polars as pl

from scripts.run_zenodo_retail_diagnostics import _chronological_split_diagnostics


def _normalized_rows(days: int = 300) -> pl.DataFrame:
    rows = []
    recency_values = [-1, None, 0, 7, 8, 30, 31, 90, 91]
    for series_index in range(2):
        for day_index in range(days):
            rows.append(
                {
                    "series_id": f"series-{series_index}",
                    "store_id": str(series_index + 1),
                    "product_id": str(100 + series_index),
                    "day": date(2024, 1, 1) + timedelta(days=day_index),
                    "observed_units": float(day_index % 5),
                    "on_hand": 0.0 if day_index % 10 == 0 else 4.0,
                    "latest_on_hand": -1.0 if day_index % 20 == 0 else 4.0,
                    "is_audit_anomaly": day_index % 30 == 0,
                    "days_since_receipt": recency_values[day_index % len(recency_values)],
                    "stock_status_code": "R" if day_index % 2 == 0 else "C",
                    "return_code": [-1, 0, 1][day_index % 3],
                }
            )
    return pl.DataFrame(rows)


def test_zenodo_diagnostics_use_chronological_train_eval_and_receipt_buckets() -> None:
    report = _chronological_split_diagnostics(_normalized_rows())

    assert report["status"] == "completed"
    assert report["train"]["distinct_dates"] == 210
    assert report["evaluation"]["distinct_dates"] == 90
    assert report["series_eligibility"]["total_series"] == 2
    assert report["series_eligibility"]["at_least_180_train_and_30_evaluation_days"] == 2

    expected_buckets = {
        "negative_or_invalid",
        "unknown",
        "0-7",
        "8-30",
        "31-90",
        "91+",
    }
    train_buckets = {
        bucket["receipt_recency_bucket"]
        for bucket in report["train"]["receipt_recency"]["buckets"]
    }
    assert train_buckets == expected_buckets
    assert report["train"]["zero_on_hand_snapshot_rows"] > 0
    assert report["train"]["negative_latest_on_hand_rows"] > 0
    assert report["train"]["raw_stock_status_code_distribution"]


def test_zenodo_temporal_diagnostics_require_180_train_and_30_eval_dates() -> None:
    report = _chronological_split_diagnostics(_normalized_rows(days=200))

    assert report["status"] == "insufficient_history"
    assert report["minimum_required_dates"] == 210
