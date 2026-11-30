# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Tests for the FreshRetailNet stockout-censored demand adapter."""

from datetime import date

import polars as pl
import pytest

from demand_forecast_kit.censored_demand import (
    FRESHRETAILNET_DATASET_ID,
    prepare_freshretailnet_daily,
)


def _source() -> pl.DataFrame:
    hourly_sales = [0.0] * 24
    hourly_sales[7] = 1.25
    two_stockout_hours = [0] * 24
    two_stockout_hours[6:8] = [1, 1]
    return pl.DataFrame(
        {
            "city_id": [1, 1],
            "store_id": [7, 7],
            "management_group_id": [2, 2],
            "first_category_id": [5, 5],
            "second_category_id": [6, 6],
            "third_category_id": [65, 65],
            "product_id": [42, 42],
            "dt": ["2024-04-02", "2024-04-01"],
            "sale_amount": [1.25, 0.0],
            "hours_sale": [hourly_sales, [0.0] * 24],
            "stock_hour6_22_cnt": [2, 0],
            "hours_stock_status": [two_stockout_hours, [0] * 24],
            "discount": [1.0, 1.0],
            "holiday_flag": [0, 0],
            "activity_flag": [0, 0],
            "precpt": [1.6999, 2.0942],
            "avg_temperature": [15.48, 15.91],
            "avg_humidity": [73.54, 76.47],
            "avg_wind_level": [1.97, 1.73],
        }
    )


def test_freshretailnet_adapter_preserves_hierarchy_hourly_vectors_and_sorts() -> None:
    result = prepare_freshretailnet_daily(_source())

    assert FRESHRETAILNET_DATASET_ID == "Dingdong-Inc/FreshRetailNet-50K"
    assert result.select("series_id", "day", "observed_sales_normalized").to_dicts() == [
        {
            "series_id": "1:1|1:7|1:2|1:5|1:6|2:65|2:42|",
            "day": date(2024, 4, 1),
            "observed_sales_normalized": 0.0,
        },
        {
            "series_id": "1:1|1:7|1:2|1:5|1:6|2:65|2:42|",
            "day": date(2024, 4, 2),
            "observed_sales_normalized": 1.25,
        },
    ]
    assert result.get_column("management_group_id").to_list() == ["2", "2"]
    assert result.get_column("third_category_id").to_list() == ["65", "65"]
    assert result.get_column("stockout_observed").to_list() == [False, True]
    assert result.get_column("stockout_hours_6_22").to_list() == [0, 2]
    assert result.get_column("hours_sale").list.len().to_list() == [24, 24]
    assert result.get_column("hours_stock_status").list.len().to_list() == [24, 24]
    assert result.get_column("discount").to_list() == [1.0, 1.0]


def test_freshretailnet_adapter_includes_all_hierarchy_fields_in_series_identity() -> None:
    first = _source().head(1)
    second = first.with_columns(pl.lit(99, dtype=pl.Int64).alias("management_group_id"))
    result = prepare_freshretailnet_daily(pl.concat([first, second]))

    assert result.get_column("series_id").n_unique() == 2


def test_freshretailnet_adapter_rejects_missing_columns() -> None:
    with pytest.raises(ValueError, match="missing columns"):
        prepare_freshretailnet_daily(pl.DataFrame({"city_id": [1]}))


def test_freshretailnet_adapter_rejects_empty_split() -> None:
    with pytest.raises(ValueError, match="must not be empty"):
        prepare_freshretailnet_daily(_source().head(0))


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("city_id", None),
        ("management_group_id", ""),
        ("third_category_id", None),
        ("product_id", ""),
        ("dt", "not-a-date"),
    ],
)
def test_freshretailnet_adapter_rejects_invalid_hierarchy_or_date(
    column: str, value: object
) -> None:
    source = _source().with_columns(
        pl.when(pl.int_range(pl.len()) == 0)
        .then(pl.lit(value))
        .otherwise(pl.col(column))
        .alias(column)
    )
    with pytest.raises(ValueError, match="all seven hierarchy IDs|valid YYYY-MM-DD dates"):
        prepare_freshretailnet_daily(source)


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("sale_amount", -1.0),
        ("sale_amount", float("nan")),
        ("stock_hour6_22_cnt", -1),
        ("stock_hour6_22_cnt", 17),
        ("precpt", float("inf")),
    ],
)
def test_freshretailnet_adapter_rejects_invalid_measurements(column: str, value: object) -> None:
    source = _source().with_columns(
        pl.when(pl.int_range(pl.len()) == 0)
        .then(pl.lit(value))
        .otherwise(pl.col(column))
        .alias(column)
    )
    with pytest.raises(ValueError, match="must be finite and valid"):
        prepare_freshretailnet_daily(source)


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("hours_sale", [0.0] * 23),
        ("hours_stock_status", [0] * 23),
        ("hours_stock_status", [2] * 24),
        ("hours_sale", [float("nan")] + [0.0] * 23),
    ],
)
def test_freshretailnet_adapter_rejects_invalid_hourly_vectors(column: str, value: object) -> None:
    source = _source().with_columns(
        pl.when(pl.int_range(pl.len()) == 0)
        .then(pl.lit(value))
        .otherwise(pl.col(column))
        .alias(column)
    )
    with pytest.raises(ValueError, match="hourly vectors must each contain 24"):
        prepare_freshretailnet_daily(source)


def test_freshretailnet_adapter_rejects_stockout_count_inconsistent_with_hourly_status() -> None:
    source = _source().with_columns(
        pl.when(pl.int_range(pl.len()) == 0)
        .then(pl.lit(1))
        .otherwise(pl.col("stock_hour6_22_cnt"))
        .alias("stock_hour6_22_cnt")
    )
    with pytest.raises(ValueError, match="must match hourly stock status"):
        prepare_freshretailnet_daily(source)


def test_freshretailnet_adapter_rejects_duplicate_hierarchy_key_day() -> None:
    source = pl.concat([_source(), _source().head(1)])
    with pytest.raises(ValueError, match="duplicate hierarchy-key/day"):
        prepare_freshretailnet_daily(source)
