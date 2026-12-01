# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Acquire and run descriptive diagnostics on the original Zenodo retail table."""

from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

import polars as pl

from demand_forecast_kit.zenodo_retail import (
    ZENODO_RETAIL_DOI,
    ZENODO_RETAIL_RECORD_ID,
    prepare_zenodo_retail_daily,
)

EXPECTED_PARQUET_SHA256 = "bed632b98325d8c5f9c16a489cc2d5841d1e3e31a6977401662133b778f9e22e"
MAX_DOWNLOAD_BYTES = 300 * 1024 * 1024
USER_AGENT = "demand-forecast-kit/1.0 (licensed public dataset diagnostics)"


def _get_json(url: str) -> dict[str, Any]:
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urlopen(request, timeout=60) as response:
        return json.load(response)


def _download(url: str, target: Path, expected_size: int) -> tuple[str, str, int]:
    request = Request(url, headers={"User-Agent": USER_AGENT})
    sha256 = hashlib.sha256()
    md5 = hashlib.md5(usedforsecurity=False)
    total = 0
    with urlopen(request, timeout=180) as response, target.open("wb") as output:
        while chunk := response.read(1024 * 1024):
            total += len(chunk)
            if total > MAX_DOWNLOAD_BYTES:
                raise ValueError("Zenodo Parquet file exceeds the configured download limit")
            sha256.update(chunk)
            md5.update(chunk)
            output.write(chunk)
    if total != expected_size:
        raise ValueError(f"Zenodo file size mismatch: expected {expected_size}, received {total}")
    return sha256.hexdigest(), md5.hexdigest(), total


def _distribution(frame: pl.DataFrame, column: str) -> list[dict[str, Any]]:
    return frame.group_by(column).len().sort("len", descending=True).to_dicts()


def _receipt_recency_summary(frame: pl.DataFrame) -> dict[str, Any]:
    bucketed = frame.with_columns(
        pl.when(pl.col("days_since_receipt").is_null())
        .then(pl.lit("unknown"))
        .when(pl.col("days_since_receipt") < 0)
        .then(pl.lit("negative_or_invalid"))
        .when(pl.col("days_since_receipt") <= 7)
        .then(pl.lit("0-7"))
        .when(pl.col("days_since_receipt") <= 30)
        .then(pl.lit("8-30"))
        .when(pl.col("days_since_receipt") <= 90)
        .then(pl.lit("31-90"))
        .otherwise(pl.lit("91+"))
        .alias("receipt_recency_bucket")
    )
    buckets = (
        bucketed.group_by("receipt_recency_bucket")
        .agg(
            pl.len().alias("rows"),
            pl.col("series_id").n_unique().alias("series"),
            pl.col("observed_units").mean().alias("mean_observed_units"),
            pl.col("on_hand").median().alias("median_on_hand"),
            (pl.col("on_hand") == 0).sum().alias("zero_on_hand_rows"),
            (pl.col("latest_on_hand") < 0).sum().alias("negative_latest_on_hand_rows"),
            pl.col("is_audit_anomaly").cast(pl.Int64).sum().alias("audit_anomaly_rows"),
        )
        .sort("receipt_recency_bucket")
        .to_dicts()
    )
    stock_status_by_bucket = (
        bucketed.group_by(["receipt_recency_bucket", "stock_status_code"])
        .len()
        .sort(["receipt_recency_bucket", "stock_status_code"])
        .to_dicts()
    )
    return_codes_by_bucket = (
        bucketed.group_by(["receipt_recency_bucket", "return_code"])
        .len()
        .sort(["receipt_recency_bucket", "return_code"])
        .to_dicts()
    )
    return {
        "buckets": buckets,
        "raw_stock_status_codes_by_bucket": stock_status_by_bucket,
        "raw_return_codes_by_bucket": return_codes_by_bucket,
    }


def _split_summary(frame: pl.DataFrame) -> dict[str, Any]:
    rows = frame.height
    zero_on_hand = int((frame["on_hand"] == 0).sum())
    negative_latest = int((frame["latest_on_hand"] < 0).sum())
    audit_anomalies = int(frame["is_audit_anomaly"].sum())
    return {
        "rows": rows,
        "series": frame["series_id"].n_unique(),
        "stores": frame["store_id"].n_unique(),
        "products": frame["product_id"].n_unique(),
        "first_day": str(frame["day"].min()),
        "last_day": str(frame["day"].max()),
        "distinct_dates": frame["day"].n_unique(),
        "zero_on_hand_snapshot_rows": zero_on_hand,
        "zero_on_hand_snapshot_rate": zero_on_hand / rows if rows else 0.0,
        "negative_latest_on_hand_rows": negative_latest,
        "audit_anomaly_rows": audit_anomalies,
        "audit_anomaly_rate": audit_anomalies / rows if rows else 0.0,
        "raw_stock_status_code_distribution": _distribution(frame, "stock_status_code"),
        "raw_return_code_distribution": _distribution(frame, "return_code"),
        "receipt_recency": _receipt_recency_summary(frame),
    }


def _chronological_split_diagnostics(frame: pl.DataFrame) -> dict[str, Any]:
    dates = frame["day"].unique().sort().to_list()
    if len(dates) < 210:
        return {
            "status": "insufficient_history",
            "distinct_dates": len(dates),
            "minimum_required_dates": 210,
        }

    cut_index = min(max(int(len(dates) * 0.7), 180), len(dates) - 30)
    first_evaluation_day = dates[cut_index]
    train = frame.filter(pl.col("day") < first_evaluation_day)
    evaluation = frame.filter(pl.col("day") >= first_evaluation_day)
    coverage = frame.group_by("series_id").agg(
        pl.col("day").filter(pl.col("day") < first_evaluation_day).n_unique().alias("train_days"),
        pl.col("day")
        .filter(pl.col("day") >= first_evaluation_day)
        .n_unique()
        .alias("evaluation_days"),
    )
    train_eligible = coverage.filter(pl.col("train_days") >= 180)
    evaluation_eligible = coverage.filter(pl.col("evaluation_days") >= 30)
    both_eligible = coverage.filter(
        (pl.col("train_days") >= 180) & (pl.col("evaluation_days") >= 30)
    )
    return {
        "status": "completed",
        "split_method": "first 70% of ordered dates for train; final 30% for evaluation",
        "first_evaluation_day": str(first_evaluation_day),
        "train": _split_summary(train),
        "evaluation": _split_summary(evaluation),
        "series_eligibility": {
            "total_series": coverage.height,
            "at_least_180_train_days": train_eligible.height,
            "at_least_30_evaluation_days": evaluation_eligible.height,
            "at_least_180_train_and_30_evaluation_days": both_eligible.height,
        },
        "leakage_guard": (
            "The cutoff is chronological and fixed before split summaries. Receipt-recency "
            "buckets and stock-status distributions are calculated independently inside "
            "each partition; evaluation rows do not contribute to train statistics."
        ),
    }


def build_diagnostics(
    frame: pl.DataFrame,
    source: dict[str, Any],
    hashes: dict[str, Any],
) -> dict[str, Any]:
    normalized = prepare_zenodo_retail_daily(frame)
    series = normalized.group_by(["store_id", "product_id"]).agg(
        pl.len().alias("rows"),
        pl.col("day").n_unique().alias("observed_days"),
        pl.col("day").min().alias("first_day"),
        pl.col("day").max().alias("last_day"),
    )
    receipt_checks = normalized.filter(
        pl.col("last_receipt_day").is_not_null() & pl.col("days_since_receipt").is_not_null()
    ).with_columns(
        (pl.col("day") - pl.col("last_receipt_day"))
        .dt.total_days()
        .alias("calendar_days_since_receipt")
    )
    receipt_day_delta_matches = (
        receipt_checks["days_since_receipt"] == receipt_checks["calendar_days_since_receipt"]
    )
    receipt_matches = int(receipt_day_delta_matches.sum())
    receipt_comparable = receipt_checks.height

    return {
        "schema_version": 1,
        "benchmark_status": "descriptive_source_diagnostics_only",
        "source": source,
        "file_integrity": hashes,
        "source_field_semantics": {
            "QTY_SOLD": "Preserved as observed_units; return-netting convention is undocumented.",
            "QTY_ON_HAND": "Preserved as on_hand; snapshot timing is undocumented.",
            "LATEST_OH_QTY": "Preserved as latest_on_hand; exact snapshot meaning is undocumented.",
            "LAST_RCPT_DT": "Preserved as last_receipt_day; it is not a purchase-order event.",
            "DAYS_SINCE_RECEIPT": (
                "Preserved as source-reported days_since_receipt; calendar-day consistency "
                "is measured separately, but the inclusive/exclusive convention is undocumented."
            ),
            "IS_RETURN": "Preserved as raw return_code (-1/0/1); meanings undocumented.",
            "STOCK_STATUS": "Preserved as raw stock_status_code; code meanings are undocumented.",
            "SALES_TYPE": "Preserved as raw sales_type_code; code meanings are undocumented.",
            "IS_AUDIT_ANOMALY": (
                "Preserved as the source audit flag; the business criteria behind the flag "
                "are undocumented."
            ),
        },
        "chronological_splits": _chronological_split_diagnostics(normalized),
        "observations": {
            "rows": normalized.height,
            "columns_in_source": frame.width,
            "unique_store_product_series": series.height,
            "distinct_stores": normalized["store_id"].n_unique(),
            "distinct_products": normalized["product_id"].n_unique(),
            "first_day": str(normalized["day"].min()),
            "last_day": str(normalized["day"].max()),
            "distinct_observed_dates": normalized["day"].n_unique(),
            "rows_per_series": {
                "min": int(series["rows"].min()),
                "median": float(series["rows"].median()),
                "p90": float(series["rows"].quantile(0.9)),
                "max": int(series["rows"].max()),
            },
            "series_with_at_least_180_observed_days": int((series["observed_days"] >= 180).sum()),
            "explicit_zero_sales_rows": int((normalized["observed_units"] == 0).sum()),
            "negative_sales_rows_preserved": int((normalized["observed_units"] < 0).sum()),
            "zero_on_hand_rows": int((normalized["on_hand"] == 0).sum()),
            "negative_latest_on_hand_rows_preserved": int((normalized["latest_on_hand"] < 0).sum()),
            "audit_anomaly_rows": int(normalized["is_audit_anomaly"].sum()),
            "null_last_receipt_rows": int(normalized["last_receipt_day"].null_count()),
            "return_code_distribution": _distribution(normalized, "return_code"),
            "stock_status_code_distribution": _distribution(normalized, "stock_status_code"),
            "sales_type_code_distribution": _distribution(normalized, "sales_type_code"),
            "receipt_age_comparison": {
                "comparable_rows": receipt_comparable,
                "exact_calendar_day_matches": receipt_matches,
                "different_from_calendar_day_delta": receipt_comparable - receipt_matches,
                "interpretation": (
                    "Diagnostic only; source inclusive/exclusive day convention is undocumented."
                ),
            },
        },
        "interpretation_limits": [
            "The source does not identify the retailer/operator or collection methodology.",
            "QTY_ON_HAND snapshot timing and STOCK_STATUS code meanings are undocumented.",
            (
                "IS_RETURN values are preserved as integer codes; "
                "their business meanings are undocumented."
            ),
            (
                "Receipt dates and elapsed-day fields are not purchase-order events, "
                "receipt quantities, or realized supplier lead times."
            ),
            (
                "No lost-sales truth, inventory cost/service result, or supplier "
                "performance is inferred."
            ),
            "No global calibration correction is enabled from this source.",
        ],
    }


def run(record_id: int, output: Path) -> dict[str, Any]:
    if record_id != ZENODO_RETAIL_RECORD_ID:
        raise ValueError(f"This diagnostic is pinned to Zenodo record {ZENODO_RETAIL_RECORD_ID}")
    record = _get_json(f"https://zenodo.org/api/records/{record_id}")
    metadata = record.get("metadata", {})
    license_id = (metadata.get("license") or {}).get("id")
    if license_id != "cc-by-4.0":
        raise ValueError(f"Unexpected Zenodo license: {license_id!r}")

    matches = [item for item in record.get("files", []) if item.get("key") == "sales_txn.parquet"]
    if len(matches) != 1:
        raise ValueError(f"Expected exactly one sales_txn.parquet, found {len(matches)}")
    entry = matches[0]
    checksum = str(entry.get("checksum") or "")
    if not checksum.startswith("md5:"):
        raise ValueError("Zenodo source did not publish the expected MD5 checksum")
    links = entry.get("links") or {}
    download_url = links.get("download") or links.get("content")
    if not download_url:
        from urllib.parse import quote

        download_url = (
            f"https://zenodo.org/records/{record_id}/files/{quote(entry['key'])}?download=1"
        )

    with tempfile.TemporaryDirectory(prefix="zenodo-retail-") as directory:
        local_file = Path(directory) / "sales_txn.parquet"
        sha256, md5, size = _download(download_url, local_file, int(entry["size"]))
        if md5 != checksum[4:]:
            raise ValueError("Downloaded Parquet file does not match the Zenodo MD5 checksum")
        if sha256 != EXPECTED_PARQUET_SHA256:
            raise ValueError("Downloaded Parquet file does not match the pinned SHA-256")
        source_frame = pl.read_parquet(local_file)
        if source_frame.height != 491_857 or source_frame.width != 25:
            raise ValueError(
                "Unexpected source shape: "
                f"{source_frame.height} rows x {source_frame.width} columns"
            )
        report = build_diagnostics(
            source_frame,
            {
                "record_id": record_id,
                "doi": ZENODO_RETAIL_DOI,
                "title": metadata.get("title"),
                "description": metadata.get("description"),
                "creators": [
                    {
                        "name": creator.get("name"),
                        "affiliation": creator.get("affiliation"),
                        "orcid": creator.get("orcid"),
                    }
                    for creator in metadata.get("creators", [])
                ],
                "publication_date": metadata.get("publication_date"),
                "version": metadata.get("version"),
                "license": license_id,
                "record_created": record.get("created"),
                "record_updated": record.get("updated"),
                "record_files": [
                    {
                        "key": item.get("key"),
                        "size": item.get("size"),
                        "checksum": item.get("checksum"),
                        "type": item.get("type"),
                        "mimetype": item.get("mimetype"),
                    }
                    for item in record.get("files", [])
                ],
                "file": entry["key"],
            },
            {
                "bytes": size,
                "zenodo_md5_verified": True,
                "sha256": sha256,
                "sha256_matches_pinned_source": True,
            },
        )

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record-id", type=int, default=ZENODO_RETAIL_RECORD_ID)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("artifacts/zenodo-retail-diagnostics.json"),
    )
    args = parser.parse_args()
    report = run(args.record_id, args.output)
    print(
        json.dumps(
            {
                "record_id": report["source"]["record_id"],
                "rows": report["observations"]["rows"],
                "series": report["observations"]["unique_store_product_series"],
                "sha256": report["file_integrity"]["sha256"],
                "report": str(args.output),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
