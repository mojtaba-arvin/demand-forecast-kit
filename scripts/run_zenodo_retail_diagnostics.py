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
        raise ValueError(
            f"Zenodo file size mismatch: expected {expected_size}, received {total}"
        )
    return sha256.hexdigest(), md5.hexdigest(), total


def _distribution(frame: pl.DataFrame, column: str) -> list[dict[str, Any]]:
    return frame.group_by(column).len().sort("len", descending=True).to_dicts()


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
        pl.col("last_receipt_day").is_not_null()
        & pl.col("days_since_receipt").is_not_null()
    ).with_columns(
        (pl.col("day") - pl.col("last_receipt_day"))
        .dt.total_days()
        .alias("calendar_days_since_receipt")
    )
    receipt_matches = int(
        (
            receipt_checks["days_since_receipt"]
            == receipt_checks["calendar_days_since_receipt"]
        ).sum()
    )
    receipt_comparable = receipt_checks.height

    return {
        "schema_version": 1,
        "benchmark_status": "descriptive_source_diagnostics_only",
        "source": source,
        "file_integrity": hashes,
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
            "series_with_at_least_180_observed_days": int(
                (series["observed_days"] >= 180).sum()
            ),
            "explicit_zero_sales_rows": int((normalized["observed_units"] == 0).sum()),
            "negative_sales_rows_preserved": int((normalized["observed_units"] < 0).sum()),
            "zero_on_hand_rows": int((normalized["on_hand"] == 0).sum()),
            "negative_latest_on_hand_rows_preserved": int(
                (normalized["latest_on_hand"] < 0).sum()
            ),
            "audit_anomaly_rows": int(normalized["is_audit_anomaly"].sum()),
            "null_last_receipt_rows": int(normalized["last_receipt_day"].null_count()),
            "return_code_distribution": _distribution(normalized, "return_code"),
            "stock_status_code_distribution": _distribution(
                normalized, "stock_status_code"
            ),
            "sales_type_code_distribution": _distribution(normalized, "sales_type_code"),
            "receipt_age_comparison": {
                "comparable_rows": receipt_comparable,
                "exact_calendar_day_matches": receipt_matches,
                "different_from_calendar_day_delta": receipt_comparable - receipt_matches,
                "interpretation": (
                    "Diagnostic only; source inclusive/exclusive day convention "
                    "is undocumented."
                ),
            },
        },
        "interpretation_limits": [
            "The source does not identify the retailer/operator or collection methodology.",
            "QTY_ON_HAND snapshot timing and STOCK_STATUS code meanings are undocumented.",
            (
                "IS_RETURN values are preserved as integer codes; their business "
                "meanings are undocumented."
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
        raise ValueError(
            f"This diagnostic is pinned to Zenodo record {ZENODO_RETAIL_RECORD_ID}"
        )
    record = _get_json(f"https://zenodo.org/api/records/{record_id}")
    metadata = record.get("metadata", {})
    license_id = (metadata.get("license") or {}).get("id")
    if license_id != "cc-by-4.0":
        raise ValueError(f"Unexpected Zenodo license: {license_id!r}")

    matches = [
        item for item in record.get("files", [])
        if item.get("key") == "sales_txn.parquet"
    ]
    if len(matches) != 1:
        raise ValueError(f"Expected exactly one sales_txn.parquet, found {len(matches)}")
    entry = matches[0]
    checksum = str(entry.get("checksum") or "")
    if not checksum.startswith("md5:"):
        raise ValueError("Zenodo source did not publish the expected MD5 checksum")
    download_url = (entry.get("links") or {}).get("content")
    if not download_url:
        raise ValueError("Zenodo source did not provide a public content URL")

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
                "license": license_id,
                "record_updated": record.get("updated"),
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
