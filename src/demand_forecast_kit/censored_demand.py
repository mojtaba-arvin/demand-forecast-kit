# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Adapters for retail demand observations censored by stockouts."""

from __future__ import annotations

import polars as pl

FRESHRETAILNET_DATASET_ID = "Dingdong-Inc/FreshRetailNet-50K"

HIERARCHY_COLUMNS = (
    "city_id",
    "store_id",
    "management_group_id",
    "first_category_id",
    "second_category_id",
    "third_category_id",
    "product_id",
)


def prepare_freshretailnet_daily(frame: pl.DataFrame) -> pl.DataFrame:
    """Normalize one FreshRetailNet split without imputing latent demand.

    The full seven-part warehouse/product hierarchy is retained and included
    in the collision-safe series key. Both hourly vectors must contain 24
    entries; stock status is binary, and the published 06:00-22:00 count must
    equal the sum of status indices 6 through 21. Sales remain globally
    normalized observations, not physical units.
    """
    required = {
        *HIERARCHY_COLUMNS,
        "dt",
        "sale_amount",
        "hours_sale",
        "stock_hour6_22_cnt",
        "hours_stock_status",
        "discount",
        "holiday_flag",
        "activity_flag",
        "precpt",
        "avg_temperature",
        "avg_humidity",
        "avg_wind_level",
    }
    missing = sorted(required - set(frame.columns))
    if missing:
        raise ValueError(f"FreshRetailNet split is missing columns: {', '.join(missing)}")
    if frame.is_empty():
        raise ValueError("FreshRetailNet split must not be empty")

    normalized = frame.select(
        *[
            pl.col(column)
            .cast(pl.String, strict=False)
            .alias(column)
            for column in HIERARCHY_COLUMNS
        ],
        pl.col("dt")
        .cast(pl.String, strict=False)
        .str.strptime(pl.Date, format="%Y-%m-%d", strict=False)
        .alias("day"),
        pl.col("sale_amount").cast(pl.Float64, strict=False).alias("observed_sales_normalized"),
        pl.col("stock_hour6_22_cnt").cast(pl.Int64, strict=False).alias("stockout_hours_6_22"),
        pl.col("hours_sale"),
        pl.col("hours_stock_status"),
        pl.col("discount").cast(pl.Float64, strict=False),
        pl.col("holiday_flag").cast(pl.Int64, strict=False),
        pl.col("activity_flag").cast(pl.Int64, strict=False),
        pl.col("precpt").cast(pl.Float64, strict=False),
        pl.col("avg_temperature").cast(pl.Float64, strict=False),
        pl.col("avg_humidity").cast(pl.Float64, strict=False),
        pl.col("avg_wind_level").cast(pl.Float64, strict=False),
    )
    invalid_identity_or_date = normalized.filter(
        pl.any_horizontal(
            [
                pl.col(column).is_null() | (pl.col(column) == "")
                for column in HIERARCHY_COLUMNS
            ]
        )
        | pl.col("day").is_null()
    )
    if invalid_identity_or_date.height:
        raise ValueError(
            "FreshRetailNet rows require all seven hierarchy IDs and valid YYYY-MM-DD dates"
        )

    context_columns = [
        "discount",
        "holiday_flag",
        "activity_flag",
        "precpt",
        "avg_temperature",
        "avg_humidity",
        "avg_wind_level",
    ]
    numeric_columns = ["observed_sales_normalized", *context_columns]
    invalid_measurements = normalized.filter(
        pl.any_horizontal(
            [
                pl.col(column).is_null() | ~pl.col(column).cast(pl.Float64).is_finite()
                for column in numeric_columns
            ]
        )
        | (pl.col("observed_sales_normalized") < 0.0)
        | pl.col("stockout_hours_6_22").is_null()
        | (pl.col("stockout_hours_6_22") < 0)
        | (pl.col("stockout_hours_6_22") > 16)
    )
    if invalid_measurements.height:
        raise ValueError(
            "FreshRetailNet sales/context and stockout-hour counts must be finite and valid"
        )

    invalid_hourly_vectors = normalized.filter(
        pl.col("hours_sale").is_null()
        | pl.col("hours_stock_status").is_null()
        | (pl.col("hours_sale").list.len() != 24)
        | (pl.col("hours_stock_status").list.len() != 24)
        | pl.col("hours_sale")
        .list.eval(
            pl.element().cast(pl.Float64, strict=False).is_null()
            | ~pl.element().cast(pl.Float64, strict=False).is_finite()
            | (pl.element().cast(pl.Float64, strict=False) < 0.0)
        )
        .list.any()
        | pl.col("hours_stock_status")
        .list.eval(
            pl.element().cast(pl.Int64, strict=False).is_null()
            | ~pl.element().cast(pl.Int64, strict=False).is_in([0, 1])
        )
        .list.any()
    )
    if invalid_hourly_vectors.height:
        raise ValueError(
            "FreshRetailNet hourly vectors must each contain 24 finite sales or binary stock values"
        )

    invalid_stockout_count = normalized.filter(
        pl.col("hours_stock_status").list.slice(6, 16).list.sum().cast(pl.Int64)
        != pl.col("stockout_hours_6_22")
    )
    if invalid_stockout_count.height:
        raise ValueError(
            "FreshRetailNet stock_hour6_22_cnt must match hourly stock status at indices 6:22"
        )

    keys = [*HIERARCHY_COLUMNS, "day"]
    if normalized.group_by(keys).len().filter(pl.col("len") > 1).height:
        raise ValueError("FreshRetailNet split contains duplicate hierarchy-key/day rows")

    series_key_parts: list[pl.Expr] = []
    for column in HIERARCHY_COLUMNS:
        value = pl.col(column)
        series_key_parts.extend(
            [value.str.len_chars().cast(pl.String), pl.lit(":"), value, pl.lit("|")]
        )

    return (
        normalized.with_columns(
            pl.concat_str(series_key_parts).alias("series_id"),
            (pl.col("stockout_hours_6_22") > 0).alias("stockout_observed"),
        )
        .select(
            "series_id",
            *HIERARCHY_COLUMNS,
            "day",
            "observed_sales_normalized",
            "stockout_hours_6_22",
            "stockout_observed",
            "hours_sale",
            "hours_stock_status",
            *context_columns,
        )
        .sort(["series_id", "day"])
    )
