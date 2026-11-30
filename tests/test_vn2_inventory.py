# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Tests for normalized VN2 weekly stock-availability observations."""

from datetime import date

import polars as pl
import pytest

from demand_forecast_kit.vn2_inventory import VN2_DATA_DOI, prepare_vn2_weekly


def _source() -> pl.DataFrame:
    return pl.DataFrame(
        {
            "store_id": [7, 7],
            "article_id": [42, 42],
            "week_start": ["2021-04-19", "2021-04-12"],
            "units": [3.0, 0.0],
            "in_stock": [True, False],
        }
    )


def test_vn2_adapter_preserves_observations_and_sorts() -> None:
    result = prepare_vn2_weekly(_source())

    assert VN2_DATA_DOI == "10.5281/zenodo.23265416"
    assert result.select("series_id", "week_start", "observed_units").to_dicts() == [
        {"series_id": "7::42", "week_start": date(2021, 4, 12), "observed_units": 0.0},
        {"series_id": "7::42", "week_start": date(2021, 4, 19), "observed_units": 3.0},
    ]
    assert result.get_column("in_stock").to_list() == [False, True]


def test_vn2_adapter_rejects_missing_columns() -> None:
    with pytest.raises(ValueError, match="missing columns"):
        prepare_vn2_weekly(pl.DataFrame({"store_id": [1]}))


def test_vn2_adapter_rejects_empty_split() -> None:
    with pytest.raises(ValueError, match="must not be empty"):
        prepare_vn2_weekly(_source().head(0))


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("store_id", None),
        ("article_id", ""),
        ("week_start", "not-a-date"),
    ],
)
def test_vn2_adapter_rejects_invalid_keys(column: str, value: object) -> None:
    source = _source().with_columns(
        pl.when(pl.int_range(pl.len()) == 0)
        .then(pl.lit(value))
        .otherwise(pl.col(column))
        .alias(column)
    )

    with pytest.raises(ValueError, match="non-empty store/article IDs"):
        prepare_vn2_weekly(source)


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("units", -1.0),
        ("units", float("nan")),
        ("units", None),
        ("in_stock", None),
    ],
)
def test_vn2_adapter_rejects_invalid_values(column: str, value: object) -> None:
    source = _source().with_columns(
        pl.when(pl.int_range(pl.len()) == 0)
        .then(pl.lit(value))
        .otherwise(pl.col(column))
        .alias(column)
    )

    with pytest.raises(ValueError, match="finite/non-negative"):
        prepare_vn2_weekly(source)


@pytest.mark.parametrize("value", [2, -1, "yes"])
def test_vn2_adapter_rejects_ambiguous_stock_flags(value: object) -> None:
    source = _source().with_columns(pl.lit(value).alias("in_stock"))

    with pytest.raises(ValueError, match="boolean or 0/1"):
        prepare_vn2_weekly(source)


def test_vn2_adapter_rejects_duplicate_series_week() -> None:
    source = pl.concat([_source(), _source().head(1)])

    with pytest.raises(ValueError, match="duplicate store-article-week"):
        prepare_vn2_weekly(source)
