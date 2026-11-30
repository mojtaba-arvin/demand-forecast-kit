# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Adapters for observed retail stock and receipt-recency observations."""

from __future__ import annotations

import polars as pl

ZENODO_APPAREL_DATASET_DOI = "10.5281/zenodo.19784493"


def prepare_zenodo_apparel_daily(frame: pl.DataFrame) -> pl.DataFrame:
    """Normalize daily stock/receipt-recency rows without inferring lead times.

    Negative on-hand values, negative return quantities, null receipt dates,
    and audit anomalies are preserved as source observations. The adapter
    does not reconstruct purchase orders, receipt quantities, or supplier
    lead times from receipt-recency fields.
    """
    required = {
        "date",
        "store_id",
        "article_id",
        "units",
        "sales_amount",
        "on_hand",
        "last_receipt_date",
        "days_since_receipt",
        "is_return",
        "is_audit_anomaly",
    }
    missing = sorted(required - set(frame.columns))
    if missing:
        raise ValueError(f"Zenodo apparel split is missing columns: {', '.join(missing)}")
    if frame.is_empty():
        raise ValueError("Zenodo apparel split must not be empty")

    normalized = frame.select(
        pl.col("store_id").cast(pl.String, strict=False).alias("store_id"),
        pl.col("article_id").cast(pl.String, strict=False).alias("article_id"),
        pl.col("date")
        .cast(pl.String, strict=False)
        .str.strptime(pl.Date, format="%Y-%m-%d", strict=False)
        .alias("day"),
        pl.col("units").cast(pl.Float64, strict=False).alias("observed_units"),
        pl.col("sales_amount").cast(pl.Float64, strict=False).alias("sales_amount"),
        pl.col("on_hand").cast(pl.Float64, strict=False).alias("on_hand"),
        pl.col("last_receipt_date")
        .cast(pl.String, strict=False)
        .str.strptime(pl.Date, format="%Y-%m-%d", strict=False)
        .alias("last_receipt_day"),
        pl.col("days_since_receipt")
        .cast(pl.Int64, strict=False)
        .alias("days_since_receipt"),
        pl.col("is_return").cast(pl.Boolean, strict=False).alias("is_return"),
        pl.col("is_audit_anomaly")
        .cast(pl.Boolean, strict=False)
        .alias("is_audit_anomaly"),
    )

    invalid_identity_or_date = normalized.filter(
        pl.col("store_id").is_null()
        | (pl.col("store_id") == "")
        | pl.col("article_id").is_null()
        | (pl.col("article_id") == "")
        | pl.col("day").is_null()
    )
    if invalid_identity_or_date.height:
        raise ValueError("Zenodo apparel rows require non-empty IDs and valid YYYY-MM-DD dates")

    invalid_measurements = normalized.filter(
        pl.col("observed_units").is_null()
        | ~pl.col("observed_units").is_finite()
        | pl.col("sales_amount").is_null()
        | ~pl.col("sales_amount").is_finite()
        | pl.col("on_hand").is_null()
        | ~pl.col("on_hand").is_finite()
    )
    if invalid_measurements.height:
        raise ValueError("Zenodo apparel units, sales and on-hand values must be finite numbers")

    keys = ["store_id", "article_id", "day"]
    if normalized.group_by(keys).len().filter(pl.col("len") > 1).height:
        raise ValueError("Zenodo apparel split contains duplicate store-article-day rows")

    return (
        normalized.with_columns(
            pl.concat_str(["store_id", "article_id"], separator="::").alias("series_id")
        )
        .select(
            "series_id",
            "store_id",
            "article_id",
            "day",
            "observed_units",
            "sales_amount",
            "on_hand",
            "last_receipt_day",
            "days_since_receipt",
            "is_return",
            "is_audit_anomaly",
        )
        .sort(["series_id", "day"])
    )
