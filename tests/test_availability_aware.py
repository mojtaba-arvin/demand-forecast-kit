# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Synthetic tests for availability-aware demand estimation."""

from datetime import date

import polars as pl
import pytest

from demand_forecast_kit.availability_aware import (
    METHOD_ID,
    METHOD_VERSION,
    estimate_availability_aware_demand,
    evaluate_availability_aware_demand,
)


def _source() -> pl.DataFrame:
    return pl.DataFrame(
        {
            "series_id": ["sku-a"] * 6,
            "timestamp": [
                "2026-01-01",
                "2026-01-02",
                "2026-01-03",
                "2026-01-04",
                "2026-01-05",
                "2026-01-06",
            ],
            "observed_sales": [10.0, 12.0, 8.0, 10.0, 10.0, 2.0],
            "availability_status": [
                "in_stock",
                "in_stock",
                "in_stock",
                "in_stock",
                "in_stock",
                "stockout",
            ],
        }
    )


def _estimate(frame: pl.DataFrame, **kwargs: object) -> pl.DataFrame:
    return estimate_availability_aware_demand(
        frame,
        unit="units",
        grain="sku-location-day",
        source_id="synthetic-fixture",
        source_fingerprint="sha256:synthetic-fixture-v1",
        **kwargs,
    )


def test_stockout_uses_only_prior_fully_observed_history_and_records_provenance() -> None:
    result = _estimate(_source()).row(-1, named=True)

    assert result["estimated_demand"] == 10.0
    assert result["lower_bound"] == 8.8
    assert result["upper_bound"] == 11.2
    assert result["inferred_lost_demand"] == 8.0
    assert result["history_count"] == 5
    assert result["estimate_status"] == "estimated"
    assert result["confidence"] == "medium"
    assert result["method_id"] == METHOD_ID
    assert result["method_version"] == METHOD_VERSION
    assert result["unit"] == "units"
    assert result["grain"] == "sku-location-day"
    assert result["source_id"] == "synthetic-fixture"
    assert result["source_fingerprint"] == "sha256:synthetic-fixture-v1"


def test_input_order_does_not_change_chronological_estimate() -> None:
    expected = _estimate(_source()).row(-1, named=True)
    actual = _estimate(_source().reverse()).row(-1, named=True)

    assert actual["estimated_demand"] == expected["estimated_demand"]
    assert actual["history_count"] == expected["history_count"]


def test_future_in_stock_observation_does_not_leak_into_earlier_stockout() -> None:
    source = pl.concat(
        [
            _source(),
            pl.DataFrame(
                {
                    "series_id": ["sku-a"],
                    "timestamp": ["2026-01-07"],
                    "observed_sales": [1000.0],
                    "availability_status": ["in_stock"],
                }
            ),
        ]
    )
    result = _estimate(source)
    stockout = result.filter(pl.col("availability_status") == "stockout").row(0, named=True)

    assert stockout["estimated_demand"] == 10.0
    assert stockout["history_count"] == 5


def test_stockout_history_is_series_specific() -> None:
    source = pl.concat(
        [
            _source(),
            pl.DataFrame(
                {
                    "series_id": ["sku-b"] * 6,
                    "timestamp": _source().get_column("timestamp"),
                    "observed_sales": [100.0] * 5 + [1.0],
                    "availability_status": ["in_stock"] * 5 + ["stockout"],
                }
            ),
        ]
    )
    result = _estimate(source)
    sku_b = result.filter(pl.col("series_id") == "sku-b").row(-1, named=True)

    assert sku_b["estimated_demand"] == 100.0
    assert sku_b["history_count"] == 5


@pytest.mark.parametrize(
    ("status", "reason"),
    [
        ("partial", "partial_availability_not_supported"),
        ("missing", "availability_missing"),
        ("ambiguous", "availability_ambiguous"),
    ],
)
def test_non_complete_availability_states_abstain(status: str, reason: str) -> None:
    source = _source().with_columns(
        pl.when(pl.int_range(pl.len()) == 5)
        .then(pl.lit(status))
        .otherwise(pl.col("availability_status"))
        .alias("availability_status")
    )
    result = _estimate(source).row(-1, named=True)

    assert result["estimate_status"] == "abstained"
    assert result["estimated_demand"] is None
    assert result["inferred_lost_demand"] is None
    assert result["abstention_reason"] == reason


def test_insufficient_prior_history_abstains() -> None:
    result = _estimate(_source().tail(3), min_history=5).row(-1, named=True)

    assert result["estimate_status"] == "abstained"
    assert result["abstention_reason"] == "insufficient_prior_in_stock_history"


def test_only_in_stock_rows_update_the_history() -> None:
    source = pl.concat(
        [
            _source().head(5),
            pl.DataFrame(
                {
                    "series_id": ["sku-a", "sku-a"],
                    "timestamp": ["2026-01-06", "2026-01-07"],
                    "observed_sales": [500.0, 3.0],
                    "availability_status": ["partial", "stockout"],
                }
            ),
        ]
    )
    result = _estimate(source)
    final = result.row(-1, named=True)

    assert final["history_count"] == 5
    assert final["estimated_demand"] == 10.0


def test_in_stock_observation_is_not_relabelled_as_an_inference() -> None:
    result = _estimate(_source()).row(0, named=True)

    assert result["estimate_status"] == "estimated"
    assert result["estimated_demand"] == 10.0
    assert result["lower_bound"] == result["upper_bound"] == 10.0
    assert result["confidence"] == "observed"
    assert result["inferred_lost_demand"] == 0.0


def test_optional_availability_fraction_is_range_checked() -> None:
    source = _source().with_columns(pl.lit(1.5).alias("availability_fraction"))
    with pytest.raises(ValueError, match="between 0 and 1"):
        _estimate(source)


def test_input_rejects_missing_columns_and_empty_frame() -> None:
    with pytest.raises(ValueError, match="missing columns"):
        _estimate(pl.DataFrame({"series_id": ["sku-a"]}))
    with pytest.raises(ValueError, match="must not be empty"):
        _estimate(_source().head(0))


@pytest.mark.parametrize(
    ("column", "value", "message"),
    [
        ("observed_sales", -1.0, "finite non-negative"),
        ("observed_sales", float("nan"), "finite non-negative"),
        ("availability_status", "simulated", "unsupported availability_status"),
        ("series_id", "", "non-empty series_id"),
        ("timestamp", None, "non-empty series_id and timestamp"),
    ],
)
def test_input_rejects_invalid_observation_semantics(
    column: str, value: object, message: str
) -> None:
    source = _source().with_columns(
        pl.when(pl.int_range(pl.len()) == 0)
        .then(pl.lit(value))
        .otherwise(pl.col(column))
        .alias(column)
    )
    with pytest.raises(ValueError, match=message):
        _estimate(source)


def test_input_rejects_duplicate_series_timestamps() -> None:
    source = pl.concat([_source(), _source().head(1)])
    with pytest.raises(ValueError, match="duplicate series/timestamp"):
        _estimate(source)


def test_provenance_and_history_parameters_are_mandatory() -> None:
    with pytest.raises(ValueError, match="source_id"):
        estimate_availability_aware_demand(
            _source(),
            unit="units",
            grain="sku-day",
            source_id="",
            source_fingerprint="sha256:abc",
        )
    with pytest.raises(ValueError, match="min_history"):
        _estimate(_source(), history_window=2, min_history=3)


def test_cohort_evaluation_reports_bias_coverage_and_abstention() -> None:
    source = pl.DataFrame(
        {
            "demand_cohort": ["dense", "dense", "intermittent", "sparse"],
            "actual_demand": [10.0, 20.0, 5.0, 0.0],
            "estimated_demand": [12.0, None, 4.0, 0.0],
            "lower_bound": [9.0, None, 3.0, 0.0],
            "upper_bound": [13.0, None, 6.0, 0.0],
            "estimate_status": ["estimated", "abstained", "estimated", "estimated"],
        }
    )
    result = evaluate_availability_aware_demand(source)
    dense = result.filter(pl.col("demand_cohort") == "dense").row(0, named=True)
    intermittent = result.filter(pl.col("demand_cohort") == "intermittent").row(0, named=True)

    assert dense["evaluated_count"] == 1
    assert dense["abstained_count"] == 1
    assert dense["abstention_rate"] == 0.5
    assert dense["bias"] == 2.0
    assert dense["interval_coverage"] == 1.0
    assert intermittent["bias"] == -1.0
    assert intermittent["interval_coverage"] == 1.0


def test_cohort_evaluation_rejects_unknown_cohort_and_bad_interval() -> None:
    source = pl.DataFrame(
        {
            "demand_cohort": ["other"],
            "actual_demand": [1.0],
            "estimated_demand": [1.0],
            "lower_bound": [2.0],
            "upper_bound": [1.0],
            "estimate_status": ["estimated"],
        }
    )
    with pytest.raises(ValueError, match="unsupported demand_cohort"):
        evaluate_availability_aware_demand(source)
