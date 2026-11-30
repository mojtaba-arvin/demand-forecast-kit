# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Tests for the observed-stock and receipt-recency adapter."""

from datetime import date

import polars as pl
import pytest

from demand_forecast_kit.inventory_observations import (
    ZENODO_APPAREL_DATASET_DOI,
    prepare_zenodo_apparel_daily,
)


def _source() -> pl.DataFrame:
    return pl.DataFrame(
        {
            "date": ["2024-01-02", "2024-01-01"],
            "store_id": [7, 7],
            "article_id": [42, 42],
            "units": [-1.0, 0.0],
            "sales_amount": [12.5, 0.0],
            "on_hand": [-2.0, 4.0],
            "last_receipt_date": ["2023-12-28", None],
            "days_since_receipt": [5, None],
            "is_return": [True, False],
            "is_audit_anomaly": [True, False],
        }
    )


def test_zenodo_apparel_adapter_preserves_observations_and_sorts() -> None:
    result = prepare_zenodo_apparel_daily(_source())

    assert ZENODO_APPAREL_DATASET_DOI == "10.5281/zenodo.19784493"
    assert result.select("series_id", "day", "observed_units").to_dicts() == [
        {
            "series_id": "7::42",
            "day": date(2024, 1, 1),
            "observed_units": 0.0,
        },
        {
            "series_id": "7::42",
            "day": date(2024, 1, 2),
            "observed_units": -1.0,
        },
    ]
    assert result.get_column("on_hand").to_list() == [4.0, -2.0]
    assert result.get_column("last_receipt_day").to_list() == [None, date(2023, 12, 28)]
    assert result.get_column("days_since_receipt").to_list() == [None, 5]
    assert result.get_column("is_return").to_list() == [False, True]
    assert result.get_column("is_audit_anomaly").to_list() == [False, True]


def test_zenodo_apparel_adapter_rejects_missing_columns() -> None:
    with pytest.raises(ValueError, match="missing columns"):
        prepare_zenodo_apparel_daily(pl.DataFrame({"store_id": [1]}))


def test_zenodo_apparel_adapter_rejects_empty_split() -> None:
    with pytest.raises(ValueError, match="must not be empty"):
        prepare_zenodo_apparel_daily(_source().head(0))


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("store_id", None),
        ("article_id", ""),
        ("date", "not-a-date"),
    ],
)
def test_zenodo_apparel_adapter_rejects_invalid_identity_or_date(
    column: str, value: object
) -> None:
    source = _source().with_columns(
        pl.when(pl.int_range(pl.len()) == 0)
        .then(pl.lit(value))
        .otherwise(pl.col(column))
        .alias(column)
    )

    with pytest.raises(ValueError, match="non-empty IDs|valid YYYY-MM-DD dates"):
        prepare_zenodo_apparel_daily(source)


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("units", float("nan")),
        ("sales_amount", float("inf")),
        ("on_hand", None),
    ],
)
def test_zenodo_apparel_adapter_rejects_invalid_measurements(
    column: str, value: object
) -> None:
    source = _source().with_columns(
        pl.when(pl.int_range(pl.len()) == 0)
        .then(pl.lit(value))
        .otherwise(pl.col(column))
        .alias(column)
    )

    with pytest.raises(ValueError, match="must be finite numbers"):
        prepare_zenodo_apparel_daily(source)


def test_zenodo_apparel_adapter_rejects_duplicate_store_article_day() -> None:
    source = pl.concat([_source(), _source().head(1)])

    with pytest.raises(ValueError, match="duplicate store-article-day"):
        prepare_zenodo_apparel_daily(source)
