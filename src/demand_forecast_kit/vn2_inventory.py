# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Adapters for normalized weekly VN2 stock-availability observations."""

from __future__ import annotations

import polars as pl

VN2_DATA_DOI = "10.5281/zenodo.23265416"


def prepare_vn2_weekly(frame: pl.DataFrame) -> pl.DataFrame:
    """Validate and normalize long-form weekly sales and in-stock observations.

    This adapter accepts the documented normalized mirror schema, not the
    original wide CSV/Parquet files. It preserves observed sales and the
    source's weekly in-stock flag; it does not infer missed demand, inventory
    balances, receipt events, or supplier lead times.
    """
    required = {"store_id", "article_id", "week_start", "units", "in_stock"}
    missing = sorted(required - set(frame.columns))
    if missing:
        raise ValueError(f"VN2 weekly split is missing columns: {', '.join(missing)}")
    if frame.is_empty():
        raise ValueError("VN2 weekly split must not be empty")

    invalid_stock_flags = frame.filter(
        pl.col("in_stock").is_not_null()
        & ~pl.col("in_stock")
        .cast(pl.String, strict=False)
        .str.to_lowercase()
        .is_in(["true", "false", "0", "1"])
    )
    if invalid_stock_flags.height:
        raise ValueError("VN2 in_stock values must be boolean or 0/1")

    normalized = frame.select(
        pl.col("store_id").cast(pl.String, strict=False).alias("store_id"),
        pl.col("article_id").cast(pl.String, strict=False).alias("article_id"),
        pl.col("week_start")
        .cast(pl.String, strict=False)
        .str.strptime(pl.Date, format="%Y-%m-%d", strict=False)
        .alias("week_start"),
        pl.col("units").cast(pl.Float64, strict=False).alias("observed_units"),
        pl.col("in_stock").cast(pl.Boolean, strict=False).alias("in_stock"),
    )
    invalid_keys = normalized.filter(
        pl.col("store_id").is_null()
        | (pl.col("store_id") == "")
        | pl.col("article_id").is_null()
        | (pl.col("article_id") == "")
        | pl.col("week_start").is_null()
    )
    if invalid_keys.height:
        raise ValueError("VN2 rows require non-empty store/article IDs and valid week_start dates")

    invalid_values = normalized.filter(
        pl.col("observed_units").is_null()
        | ~pl.col("observed_units").is_finite()
        | (pl.col("observed_units") < 0.0)
        | pl.col("in_stock").is_null()
    )
    if invalid_values.height:
        raise ValueError(
            "VN2 observed units must be finite/non-negative and in_stock must be boolean"
        )

    keys = ["store_id", "article_id", "week_start"]
    if normalized.group_by(keys).len().filter(pl.col("len") > 1).height:
        raise ValueError("VN2 weekly split contains duplicate store-article-week rows")

    return (
        normalized.with_columns(
            pl.concat_str(["store_id", "article_id"], separator="::").alias("series_id")
        )
        .select(
            "series_id",
            "store_id",
            "article_id",
            "week_start",
            "observed_units",
            "in_stock",
        )
        .sort(["series_id", "week_start"])
    )
