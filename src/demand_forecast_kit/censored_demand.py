# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Adapters for retail demand observations censored by stockouts."""

from __future__ import annotations

import polars as pl

FRESHRETAILNET_DATASET_ID = "Dingdong-Inc/FreshRetailNet-50K"


def prepare_freshretailnet_daily(frame: pl.DataFrame) -> pl.DataFrame:
    """Normalize one FreshRetailNet split without imputing latent demand.

    The source's `sale_amount` is globally normalized, not physical units.
    `stock_hour6_22_cnt` counts out-of-stock hours and the hourly arrays are
    retained verbatim. This adapter does not infer lost sales, inventory
    positions, receipts, supplier lead times, or physical demand units.
    """
    required = {
        "city_id",
        "store_id",
        "product_id",
        "dt",
        "sale_amount",
        "hours_sale",
        "stock_hour6_22_cnt",
        "hours_stock_status",
    }
    missing = sorted(required - set(frame.columns))
    if missing:
        raise ValueError(f"FreshRetailNet split is missing columns: {', '.join(missing)}")
    if frame.is_empty():
        raise ValueError("FreshRetailNet split must not be empty")

    normalized = frame.select(
        pl.col("city_id").cast(pl.String, strict=False).alias("city_id"),
        pl.col("store_id").cast(pl.String, strict=False).alias("store_id"),
        pl.col("product_id").cast(pl.String, strict=False).alias("product_id"),
        pl.col("dt")
        .cast(pl.String, strict=False)
        .str.strptime(pl.Date, format="%Y-%m-%d", strict=False)
        .alias("day"),
        pl.col("sale_amount")
        .cast(pl.Float64, strict=False)
        .alias("observed_sales_normalized"),
        pl.col("stock_hour6_22_cnt")
        .cast(pl.Int64, strict=False)
        .alias("stockout_hours_6_22"),
        pl.col("hours_sale"),
        pl.col("hours_stock_status"),
    )
    invalid_identity_or_date = normalized.filter(
        pl.col("city_id").is_null()
        | (pl.col("city_id") == "")
        | pl.col("store_id").is_null()
        | (pl.col("store_id") == "")
        | pl.col("product_id").is_null()
        | (pl.col("product_id") == "")
        | pl.col("day").is_null()
    )
    if invalid_identity_or_date.height:
        raise ValueError("FreshRetailNet rows require non-empty IDs and valid YYYY-MM-DD dates")

    invalid_measurements = normalized.filter(
        pl.col("observed_sales_normalized").is_null()
        | ~pl.col("observed_sales_normalized").is_finite()
        | (pl.col("observed_sales_normalized") < 0.0)
        | pl.col("stockout_hours_6_22").is_null()
        | (pl.col("stockout_hours_6_22") < 0)
    )
    if invalid_measurements.height:
        raise ValueError(
            "FreshRetailNet sales and stockout-hour counts must be finite and non-negative"
        )

    keys = ["city_id", "store_id", "product_id", "day"]
    if normalized.group_by(keys).len().filter(pl.col("len") > 1).height:
        raise ValueError("FreshRetailNet split contains duplicate store-product-day rows")

    return (
        normalized.with_columns(
            pl.concat_str(["city_id", "store_id", "product_id"], separator="::").alias(
                "series_id"
            ),
            (pl.col("stockout_hours_6_22") > 0).alias("stockout_observed"),
        )
        .select(
            "series_id",
            "city_id",
            "store_id",
            "product_id",
            "day",
            "observed_sales_normalized",
            "stockout_hours_6_22",
            "stockout_observed",
            "hours_sale",
            "hours_stock_status",
        )
        .sort(["series_id", "day"])
    )
