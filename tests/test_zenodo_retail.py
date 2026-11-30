# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Tests for the original Zenodo retail source adapter."""

from datetime import date

import polars as pl
import pytest

from demand_forecast_kit.zenodo_retail import (
    ZENODO_RETAIL_DOI,
    ZENODO_RETAIL_RECORD_ID,
    prepare_zenodo_retail_daily,
)


def _source() -> pl.DataFrame:
    return pl.DataFrame(
        {
            "TXN_DT": ["2024-01-02", "2024-01-01", "2024-01-03"],
            "STORE": ["7", "7", "7"],
            "PRODUCT_NO": ["42", "42", "42"],
            "PRODUCT_DIVISION": ["A", "A", "A"],
            "PRODUCT_CATEGORY": ["B", "B", "B"],
            "PRODUCT_SUBCATEGORY": ["C", "C", "C"],
            "PRODUCT_SEGMENT": ["D", "D", "D"],
            "IS_RETURN": [-1, 0, 1],
            "QTY_SOLD": [-1, 0, 2],
            "SALES_AMT": [-12.5, 0.0, 25.0],
            "COGS": [-5.0, 0.0, 10.0],
            "DSC_AMT": [0.0, 0.0, 1.0],
            "DISCOUNT_PCT": [0.0, 0.0, 0.1],
            "QTY_ON_HAND": [4, 5, 3],
            "IS_AUDIT_ANOMALY": [True, False, False],
            "STOCK_UNIT_COST_PRICE": [5.0, 5.0, 5.0],
            "STOCK_UNIT_SELLING_PRICE": [12.5, 12.5, 12.5],
            "LATEST_OH_QTY": [-2, 5, 3],
            "STOCK_STATUS": ["R", "R", "C"],
            "SALES_TYPE": ["R Return", "R", "Promo"],
            "LAST_RCPT_DT": ["2023-12-28", None, "2024-01-02"],
            "LAST_SOLD_DT": ["2024-01-01", None, "2024-01-02"],
            "DAYS_SINCE_RECEIPT": [5, None, 1],
            "DAYS_SINCE_SALE": [1, None, 1],
            "IS_PHASING_OUT": [False, False, True],
        }
    )


def test_original_zenodo_adapter_preserves_source_codes_and_sorts() -> None:
    result = prepare_zenodo_retail_daily(_source())

    assert ZENODO_RETAIL_RECORD_ID == 19784493
    assert ZENODO_RETAIL_DOI == "10.5281/zenodo.19784493"
    assert result.get_column("day").to_list() == [
        date(2024, 1, 1),
        date(2024, 1, 2),
        date(2024, 1, 3),
    ]
    assert result.get_column("series_id").unique().to_list() == ["1:7:2:42"]
    assert result.get_column("return_code").to_list() == [0, -1, 1]
    assert result.get_column("observed_units").to_list() == [0.0, -1.0, 2.0]
    assert result.get_column("latest_on_hand").to_list() == [5.0, -2.0, 3.0]
    assert result.get_column("stock_status_code").to_list() == ["R", "R", "C"]
    assert result.get_column("sales_type_code").to_list() == ["R", "R Return", "Promo"]
    assert result.get_column("last_receipt_day").to_list() == [
        None,
        date(2023, 12, 28),
        date(2024, 1, 2),
    ]
    assert result.get_column("days_since_receipt").to_list() == [None, 5, 1]
    assert result.get_column("is_audit_anomaly").to_list() == [False, True, False]


def test_original_zenodo_adapter_rejects_missing_columns() -> None:
    with pytest.raises(ValueError, match="missing columns"):
        prepare_zenodo_retail_daily(pl.DataFrame({"STORE": ["7"]}))


@pytest.mark.parametrize(
    ("column", "value", "message"),
    [
        ("STORE", None, "non-empty IDs"),
        ("PRODUCT_NO", "", "non-empty IDs"),
        ("TXN_DT", "not-a-date", "valid TXN_DT dates"),
    ],
)
def test_original_zenodo_adapter_rejects_invalid_identity_or_date(
    column: str, value: object, message: str
) -> None:
    source = _source().with_columns(
        pl.when(pl.int_range(pl.len()) == 0)
        .then(pl.lit(value))
        .otherwise(pl.col(column))
        .alias(column)
    )
    with pytest.raises(ValueError, match=message):
        prepare_zenodo_retail_daily(source)


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("QTY_SOLD", float("nan")),
        ("SALES_AMT", float("inf")),
        ("QTY_ON_HAND", None),
    ],
)
def test_original_zenodo_adapter_rejects_invalid_numeric_observations(
    column: str, value: object
) -> None:
    source = _source().with_columns(
        pl.when(pl.int_range(pl.len()) == 0)
        .then(pl.lit(value))
        .otherwise(pl.col(column))
        .alias(column)
    )
    with pytest.raises(ValueError, match="must be finite numbers"):
        prepare_zenodo_retail_daily(source)


def test_original_zenodo_adapter_rejects_duplicate_store_product_day() -> None:
    source = pl.concat([_source(), _source().head(1)])
    with pytest.raises(ValueError, match="duplicate store-product-day"):
        prepare_zenodo_retail_daily(source)
