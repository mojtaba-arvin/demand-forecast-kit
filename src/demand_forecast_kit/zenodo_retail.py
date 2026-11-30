# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Adapter for the original Zenodo retail transactions and stock table."""

from __future__ import annotations

import polars as pl

ZENODO_RETAIL_RECORD_ID = 19784493
ZENODO_RETAIL_DOI = "10.5281/zenodo.19784493"


def prepare_zenodo_retail_daily(frame: pl.DataFrame) -> pl.DataFrame:
    """Normalize original sales_txn.parquet rows without inventing semantics.

    The source uses uppercase column names and stores IS_RETURN as the
    three-valued integer code -1/0/1. This adapter preserves that code verbatim
    as return_code; it deliberately does not convert it to a boolean.
    Likewise, STOCK_STATUS and SALES_TYPE remain uninterpreted strings.
    Receipt-recency fields are retained independently and are not converted
    into purchase orders, receipt quantities, or supplier lead times.
    """
    required = {
        "TXN_DT",
        "STORE",
        "PRODUCT_NO",
        "PRODUCT_DIVISION",
        "PRODUCT_CATEGORY",
        "PRODUCT_SUBCATEGORY",
        "PRODUCT_SEGMENT",
        "IS_RETURN",
        "QTY_SOLD",
        "SALES_AMT",
        "COGS",
        "DSC_AMT",
        "DISCOUNT_PCT",
        "QTY_ON_HAND",
        "IS_AUDIT_ANOMALY",
        "STOCK_UNIT_COST_PRICE",
        "STOCK_UNIT_SELLING_PRICE",
        "LATEST_OH_QTY",
        "STOCK_STATUS",
        "SALES_TYPE",
        "LAST_RCPT_DT",
        "LAST_SOLD_DT",
        "DAYS_SINCE_RECEIPT",
        "DAYS_SINCE_SALE",
        "IS_PHASING_OUT",
    }
    missing = sorted(required - set(frame.columns))
    if missing:
        raise ValueError(f"Zenodo retail source is missing columns: {', '.join(missing)}")
    if frame.is_empty():
        raise ValueError("Zenodo retail source must not be empty")

    normalized = frame.select(
        pl.col("STORE").cast(pl.String, strict=False).alias("store_id"),
        pl.col("PRODUCT_NO").cast(pl.String, strict=False).alias("product_id"),
        pl.col("PRODUCT_DIVISION").cast(pl.String, strict=False).alias("product_division"),
        pl.col("PRODUCT_CATEGORY").cast(pl.String, strict=False).alias("product_category"),
        pl.col("PRODUCT_SUBCATEGORY").cast(pl.String, strict=False).alias("product_subcategory"),
        pl.col("PRODUCT_SEGMENT").cast(pl.String, strict=False).alias("product_segment"),
        pl.col("TXN_DT")
        .cast(pl.String, strict=False)
        .str.strptime(pl.Date, format="%Y-%m-%d", strict=False)
        .alias("day"),
        pl.col("IS_RETURN").cast(pl.Int64, strict=False).alias("return_code"),
        pl.col("QTY_SOLD").cast(pl.Float64, strict=False).alias("observed_units"),
        pl.col("SALES_AMT").cast(pl.Float64, strict=False).alias("sales_amount"),
        pl.col("COGS").cast(pl.Float64, strict=False).alias("cost_of_goods_sold"),
        pl.col("DSC_AMT").cast(pl.Float64, strict=False).alias("discount_amount"),
        pl.col("DISCOUNT_PCT").cast(pl.Float64, strict=False).alias("discount_pct"),
        pl.col("QTY_ON_HAND").cast(pl.Float64, strict=False).alias("on_hand"),
        pl.col("IS_AUDIT_ANOMALY").cast(pl.Boolean, strict=False).alias("is_audit_anomaly"),
        pl.col("STOCK_UNIT_COST_PRICE")
        .cast(pl.Float64, strict=False)
        .alias("stock_unit_cost_price"),
        pl.col("STOCK_UNIT_SELLING_PRICE")
        .cast(pl.Float64, strict=False)
        .alias("stock_unit_selling_price"),
        pl.col("LATEST_OH_QTY").cast(pl.Float64, strict=False).alias("latest_on_hand"),
        pl.col("STOCK_STATUS").cast(pl.String, strict=False).alias("stock_status_code"),
        pl.col("SALES_TYPE").cast(pl.String, strict=False).alias("sales_type_code"),
        pl.col("LAST_RCPT_DT")
        .cast(pl.String, strict=False)
        .str.strptime(pl.Date, format="%Y-%m-%d", strict=False)
        .alias("last_receipt_day"),
        pl.col("LAST_SOLD_DT")
        .cast(pl.String, strict=False)
        .str.strptime(pl.Date, format="%Y-%m-%d", strict=False)
        .alias("last_sold_day"),
        pl.col("DAYS_SINCE_RECEIPT").cast(pl.Int64, strict=False).alias("days_since_receipt"),
        pl.col("DAYS_SINCE_SALE").cast(pl.Int64, strict=False).alias("days_since_sale"),
        pl.col("IS_PHASING_OUT").cast(pl.Boolean, strict=False).alias("is_phasing_out"),
    )

    invalid_identity_or_date = normalized.filter(
        pl.col("store_id").is_null()
        | (pl.col("store_id") == "")
        | pl.col("product_id").is_null()
        | (pl.col("product_id") == "")
        | pl.col("day").is_null()
    )
    if invalid_identity_or_date.height:
        raise ValueError("Zenodo retail rows require non-empty IDs and valid TXN_DT dates")

    numeric_columns = [
        "observed_units",
        "sales_amount",
        "cost_of_goods_sold",
        "discount_amount",
        "discount_pct",
        "on_hand",
        "stock_unit_cost_price",
        "stock_unit_selling_price",
        "latest_on_hand",
    ]
    invalid_numeric = normalized.filter(
        pl.any_horizontal(
            [pl.col(column).is_null() | ~pl.col(column).is_finite() for column in numeric_columns]
        )
    )
    if invalid_numeric.height:
        raise ValueError("Zenodo retail numeric observations must be finite numbers")

    if normalized.filter(pl.col("return_code").is_null()).height:
        raise ValueError("Zenodo retail IS_RETURN must be an integer code")

    keys = ["store_id", "product_id", "day"]
    if normalized.group_by(keys).len().filter(pl.col("len") > 1).height:
        raise ValueError("Zenodo retail source contains duplicate store-product-day rows")

    return (
        normalized.with_columns(
            pl.concat_str(
                [
                    pl.col("store_id").str.len_chars().cast(pl.String),
                    pl.lit(":"),
                    pl.col("store_id"),
                    pl.lit(":"),
                    pl.col("product_id").str.len_chars().cast(pl.String),
                    pl.lit(":"),
                    pl.col("product_id"),
                ]
            ).alias("series_id")
        )
        .select(
            "series_id",
            "store_id",
            "product_id",
            "product_division",
            "product_category",
            "product_subcategory",
            "product_segment",
            "day",
            "return_code",
            "observed_units",
            "sales_amount",
            "cost_of_goods_sold",
            "discount_amount",
            "discount_pct",
            "on_hand",
            "is_audit_anomaly",
            "stock_unit_cost_price",
            "stock_unit_selling_price",
            "latest_on_hand",
            "stock_status_code",
            "sales_type_code",
            "last_receipt_day",
            "last_sold_day",
            "days_since_receipt",
            "days_since_sale",
            "is_phasing_out",
        )
        .sort(["series_id", "day"])
    )
