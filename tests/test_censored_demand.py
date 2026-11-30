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
    return pl.DataFrame(
        {
            "city_id": [1, 1],
            "store_id": [7, 7],
            "product_id": [42, 42],
            "dt": ["2024-04-02", "2024-04-01"],
            "sale_amount": [1.25, 0.0],
            "hours_sale": [[0.0, 1.25], [0.0, 0.0]],
            "stock_hour6_22_cnt": [2, 0],
            "hours_stock_status": [[0, 1], [0, 0]],
        }
    )


def test_freshretailnet_adapter_preserves_observations_and_sorts() -> None:
    result = prepare_freshretailnet_daily(_source())

    assert FRESHRETAILNET_DATASET_ID == "Dingdong-Inc/FreshRetailNet-50K"
    assert result.select("series_id", "day", "observed_sales_normalized").to_dicts() == [
        {
            "series_id": "1::7::42",
            "day": date(2024, 4, 1),
            "observed_sales_normalized": 0.0,
        },
        {
            "series_id": "1::7::42",
            "day": date(2024, 4, 2),
            "observed_sales_normalized": 1.25,
        },
    ]
    assert result.get_column("stockout_observed").to_list() == [False, True]
    assert result.get_column("stockout_hours_6_22").to_list() == [0, 2]
    assert result.get_column("hours_sale").to_list() == [[0.0, 0.0], [0.0, 1.25]]
    assert result.get_column("hours_stock_status").to_list() == [[0, 0], [0, 1]]


def test_freshretailnet_adapter_rejects_missing_columns() -> None:
    with pytest.raises(ValueError, match="missing columns"):
        prepare_freshretailnet_daily(pl.DataFrame({"city_id": [1]}))


def test_freshretailnet_adapter_rejects_empty_split() -> None:
    empty = _source().head(0)

    with pytest.raises(ValueError, match="must not be empty"):
        prepare_freshretailnet_daily(empty)


@pytest.mark.parametrize(
    ("column", "value", "message"),
    [
        ("city_id", None, "non-empty IDs"),
        ("store_id", "", "non-empty IDs"),
        ("product_id", None, "non-empty IDs"),
        ("dt", "not-a-date", "valid YYYY-MM-DD dates"),
    ],
)
def test_freshretailnet_adapter_rejects_invalid_identity_or_date(
    column: str, value: object, message: str
) -> None:
    source = _source().with_columns(
        pl.when(pl.int_range(pl.len()) == 0)
        .then(pl.lit(value))
        .otherwise(pl.col(column))
        .alias(column)
    )

    with pytest.raises(ValueError, match=message):
        prepare_freshretailnet_daily(source)


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("sale_amount", -1.0),
        ("sale_amount", float("nan")),
        ("stock_hour6_22_cnt", -1),
        ("stock_hour6_22_cnt", None),
    ],
)
def test_freshretailnet_adapter_rejects_invalid_measurements(column: str, value: object) -> None:
    source = _source().with_columns(
        pl.when(pl.int_range(pl.len()) == 0)
        .then(pl.lit(value))
        .otherwise(pl.col(column))
        .alias(column)
    )

    with pytest.raises(ValueError, match="finite and non-negative"):
        prepare_freshretailnet_daily(source)


def test_freshretailnet_adapter_rejects_duplicate_store_product_day() -> None:
    source = pl.concat([_source(), _source().head(1)])

    with pytest.raises(ValueError, match="duplicate store-product-day"):
        prepare_freshretailnet_daily(source)
