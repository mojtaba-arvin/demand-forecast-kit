# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Acquire the pinned FreshRetailNet release and validate its stockout contract."""

from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

import polars as pl

from demand_forecast_kit.censored_demand import (
    FRESHRETAILNET_DATASET_ID,
    prepare_freshretailnet_daily,
)

DATASET_REVISION = "01a4be637d72261d180f14a96c3c1aec8c0c1e1e"
DATASET_BASE_URL = (
    "https://huggingface.co/datasets/Dingdong-Inc/FreshRetailNet-50K/"
    f"resolve/{DATASET_REVISION}/data"
)
EXPECTED_FILES = {
    "train": {
        "name": "train.parquet",
        "sha256": "6706832db892bbae4969c19d87e07975d2543d2ba7d7d4756360654785de5a3d",
        "rows": 4_500_000,
    },
    "eval": {
        "name": "eval.parquet",
        "sha256": "1b118840664280c6b88bffc84c80ee1f54c05d911e354b7599e5da10995e960e",
        "rows": 350_000,
    },
}
MAX_DOWNLOAD_BYTES = 300 * 1024 * 1024
USER_AGENT = "demand-forecast-kit/1.0 (licensed public dataset diagnostics)"


def _download(url: str, target: Path, expected_sha256: str) -> tuple[str, int]:
    request = Request(url, headers={"User-Agent": USER_AGENT})
    digest = hashlib.sha256()
    total = 0
    with urlopen(request, timeout=300) as response, target.open("wb") as output:
        while chunk := response.read(1024 * 1024):
            total += len(chunk)
            if total > MAX_DOWNLOAD_BYTES:
                raise ValueError("FreshRetailNet file exceeds the configured download limit")
            digest.update(chunk)
            output.write(chunk)
    actual = digest.hexdigest()
    if actual != expected_sha256:
        raise ValueError(
            f"FreshRetailNet SHA-256 mismatch for {target.name}: expected "
            f"{expected_sha256}, received {actual}"
        )
    return actual, total


def _summarize(
    path: Path,
    split: str,
    expected_rows: int,
) -> tuple[dict[str, Any], pl.DataFrame]:
    source = pl.read_parquet(path)
    if source.height != expected_rows:
        raise ValueError(
            f"FreshRetailNet {split} row count mismatch: expected {expected_rows}, "
            f"received {source.height}"
        )
    normalized = prepare_freshretailnet_daily(source)
    hourly_sales = normalized.with_columns(
        pl.col("hours_sale").list.sum().alias("hourly_sales_total")
    ).with_columns(
        (pl.col("hourly_sales_total") - pl.col("observed_sales_normalized"))
        .abs()
        .alias("hourly_daily_sales_abs_delta")
    )
    report = {
        "rows": normalized.height,
        "unique_hierarchical_series": normalized["series_id"].n_unique(),
        "distinct_cities": normalized["city_id"].n_unique(),
        "distinct_stores": normalized["store_id"].n_unique(),
        "distinct_products": normalized["product_id"].n_unique(),
        "first_day": str(normalized["day"].min()),
        "last_day": str(normalized["day"].max()),
        "distinct_dates": normalized["day"].n_unique(),
        "rows_with_any_stockout": int(normalized["stockout_observed"].sum()),
        "stockout_hours_total": int(normalized["stockout_hours_6_22"].sum()),
        "zero_observed_sales_rows": int(
            (normalized["observed_sales_normalized"] == 0).sum()
        ),
        "hourly_daily_sales_comparison": {
            "rows_with_nonzero_abs_delta_over_1e-6": int(
                (hourly_sales["hourly_daily_sales_abs_delta"] > 1e-6).sum()
            ),
            "max_abs_delta": float(
                hourly_sales["hourly_daily_sales_abs_delta"].max()
            ),
            "interpretation": (
                "Diagnostic only; values are globally normalized and no physical "
                "unit conversion is inferred."
            ),
        },
        "stock_status_hours": 24,
        "stockout_count_window_indices": [6, 22],
    }
    return report, normalized


def run(output: Path) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="freshretailnet-") as directory:
        root = Path(directory)
        split_reports: dict[str, Any] = {}
        normalized_splits: dict[str, pl.DataFrame] = {}
        integrity: dict[str, Any] = {}

        for split, expected in EXPECTED_FILES.items():
            local_file = root / expected["name"]
            url = f"{DATASET_BASE_URL}/{expected['name']}"
            sha256, size = _download(url, local_file, expected["sha256"])
            report, normalized = _summarize(
                local_file,
                split,
                expected["rows"],
            )
            split_reports[split] = report
            normalized_splits[split] = normalized
            integrity[split] = {
                "file": expected["name"],
                "bytes": size,
                "sha256": sha256,
                "sha256_matches_pinned_source": True,
            }

        train = normalized_splits["train"]
        evaluation = normalized_splits["eval"]
        if train["day"].max() >= evaluation["day"].min():
            raise ValueError("FreshRetailNet train/eval dates overlap or are not chronological")
        shared_series = (
            train.select("series_id")
            .unique()
            .join(
                evaluation.select("series_id").unique(),
                on="series_id",
                how="inner",
            )
        )

        report = {
            "schema_version": 1,
            "benchmark_status": "source_integrity_and_adapter_contract_verified",
            "source": {
                "dataset_id": FRESHRETAILNET_DATASET_ID,
                "revision": DATASET_REVISION,
                "license": "CC BY 4.0",
                "technical_report": "https://arxiv.org/abs/2505.16319",
            },
            "file_integrity": integrity,
            "splits": split_reports,
            "split_integrity": {
                "train_last_day": str(train["day"].max()),
                "eval_first_day": str(evaluation["day"].min()),
                "strict_chronology": True,
                "series_present_in_both_splits": shared_series.height,
            },
            "interpretation_limits": [
                "Sales values are globally normalized, not physical units.",
                (
                    "This source has no purchase orders, receipts, on-hand balances, "
                    "or realized supplier lead times."
                ),
                (
                    "The 90-day horizon cannot satisfy the 180-day initial training "
                    "requirement in Issue #75."
                ),
                (
                    "Stockout annotations are evaluated as published; latent demand "
                    "is not reconstructed."
                ),
                "No inventory cost/service outcome or global calibration correction is inferred.",
            ],
        }

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("artifacts/freshretailnet-diagnostics.json"),
    )
    args = parser.parse_args()
    report = run(args.output)
    print(
        json.dumps(
            {
                "dataset_id": report["source"]["dataset_id"],
                "revision": report["source"]["revision"],
                "train_rows": report["splits"]["train"]["rows"],
                "eval_rows": report["splits"]["eval"]["rows"],
                "report": str(args.output),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
