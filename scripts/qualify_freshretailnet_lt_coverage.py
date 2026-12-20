# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Qualify FreshRetailNet-LT chronology and per-series coverage without tuning."""

from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
from datetime import timedelta
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

import polars as pl

from demand_forecast_kit.censored_demand import prepare_freshretailnet_daily

DATASET_ID = "Dingdong-Inc/FreshRetailNet-LT"
DATASET_REVISION = "01c3bb306415e09d3ccd2fe762f33eb3aeb2affd"
DATASET_BASE_URL = (
    "https://huggingface.co/datasets/Dingdong-Inc/FreshRetailNet-LT/"
    f"resolve/{DATASET_REVISION}/data"
)
EXPECTED_FILES = {
    "train": {"name": "train.parquet", "rows": 7_869_549, "bytes": 315_398_578},
    "eval": {"name": "eval.parquet", "rows": 70_000, "bytes": 2_009_424},
}
MAX_DOWNLOAD_BYTES = 400 * 1024 * 1024
INITIAL_TRAINING_DAYS = 180
PURGE_DAYS = 14
HOLDOUT_WINDOWS = 30
HOLDOUT_WINDOW_DAYS = 14
MINIMUM_PRE_CALIBRATION_DAYS = (
    INITIAL_TRAINING_DAYS + PURGE_DAYS + HOLDOUT_WINDOWS * HOLDOUT_WINDOW_DAYS
)
COHORTS = ("dense", "intermittent", "sparse")
USER_AGENT = "demand-forecast-kit/1.0 (CC BY 4.0 dataset qualification)"


def _download(url: str, target: Path, expected_bytes: int) -> tuple[str, int]:
    """Download one immutable-revision file and record its local SHA-256."""
    request = Request(url, headers={"User-Agent": USER_AGENT})
    digest = hashlib.sha256()
    total = 0
    with urlopen(request, timeout=300) as response, target.open("wb") as output:
        while chunk := response.read(1024 * 1024):
            total += len(chunk)
            if total > MAX_DOWNLOAD_BYTES:
                raise ValueError("FreshRetailNet-LT file exceeds the configured download limit")
            digest.update(chunk)
            output.write(chunk)
    if total != expected_bytes:
        raise ValueError(
            f"FreshRetailNet-LT byte-size mismatch for {target.name}: "
            f"expected {expected_bytes}, received {total}"
        )
    return digest.hexdigest(), total


def _read_split(path: Path, split: str) -> tuple[pl.DataFrame, dict[str, Any]]:
    """Read and validate a pinned Parquet split."""
    expected = EXPECTED_FILES[split]
    source = pl.read_parquet(path)
    if source.height != expected["rows"]:
        raise ValueError(
            f"FreshRetailNet-LT {split} row count mismatch: "
            f"expected {expected['rows']}, received {source.height}"
        )
    null_counts = source.null_count().row(0, named=True)
    normalized = prepare_freshretailnet_daily(source)
    return normalized, {
        "file": expected["name"],
        "bytes": path.stat().st_size,
        "rows": normalized.height,
        "column_null_counts": null_counts,
    }


def _longest_consecutive_days(train: pl.DataFrame) -> pl.DataFrame:
    """Return each series' longest uninterrupted run of observed dates."""
    dates = (
        train.select("series_id", "day")
        .sort(["series_id", "day"])
        .with_columns(
            pl.col("day").diff().over("series_id").dt.total_days().alias("gap_days")
        )
        .with_columns(
            (
                pl.col("gap_days").is_null() | (pl.col("gap_days") != 1)
            )
            .cast(pl.Int64)
            .cum_sum()
            .over("series_id")
            .alias("run_id")
        )
    )
    return (
        dates.group_by(["series_id", "run_id"])
        .len()
        .group_by("series_id")
        .agg(pl.col("len").max().alias("longest_consecutive_days"))
    )


def summarize_coverage(
    train_source: pl.DataFrame,
    eval_source: pl.DataFrame,
) -> tuple[dict[str, Any], pl.DataFrame]:
    """Validate raw splits and summarize coverage without using eval labels."""
    train_nulls = train_source.null_count().row(0, named=True)
    eval_nulls = eval_source.null_count().row(0, named=True)
    report, coverage = _summarize_normalized(
        prepare_freshretailnet_daily(train_source),
        prepare_freshretailnet_daily(eval_source),
    )
    report["source_missingness"] = {
        "train_column_null_counts": train_nulls,
        "evaluation_column_null_counts": eval_nulls,
        "nested_vector_nulls_checked_by_adapter": True,
        "imputation_performed": False,
    }
    return report, coverage


def _summarize_normalized(
    train: pl.DataFrame,
    evaluation: pl.DataFrame,
) -> tuple[dict[str, Any], pl.DataFrame]:
    """Summarize normalized splits; evaluation labels never determine eligibility."""
    train_start = train["day"].min()
    train_end = train["day"].max()
    eval_start = evaluation["day"].min()
    eval_end = evaluation["day"].max()
    initial_end = train_start + timedelta(days=INITIAL_TRAINING_DAYS - 1)

    coverage = (
        train.group_by("series_id")
        .agg(
            pl.col("day").min().alias("first_day"),
            pl.col("day").max().alias("last_day"),
            pl.col("day").n_unique().alias("observed_days"),
        )
        .with_columns(
            ((pl.col("last_day") - pl.col("first_day")).dt.total_days() + 1).alias(
                "calendar_span_days"
            )
        )
        .with_columns(
            (pl.col("calendar_span_days") - pl.col("observed_days")).alias(
                "missing_calendar_days"
            ),
            (
                pl.col("observed_days") / pl.col("calendar_span_days")
            ).alias("observed_day_fraction"),
        )
        .join(_longest_consecutive_days(train), on="series_id", how="left")
    )

    initial_activity = (
        train.filter(pl.col("day").is_between(train_start, initial_end, closed="both"))
        .group_by("series_id")
        .agg(
            (pl.col("observed_sales_normalized") > 0)
            .sum()
            .cast(pl.Int64)
            .alias("active_days_initial_180d")
        )
    )
    coverage = (
        coverage.join(initial_activity, on="series_id", how="left")
        .with_columns(pl.col("active_days_initial_180d").fill_null(0))
        .with_columns(
            pl.when(pl.col("active_days_initial_180d") >= 90)
            .then(pl.lit("dense"))
            .when(pl.col("active_days_initial_180d") >= 9)
            .then(pl.lit("intermittent"))
            .when(pl.col("active_days_initial_180d") >= 8)
            .then(pl.lit("sparse"))
            .otherwise(pl.lit("insufficient_initial_window_activity"))
            .alias("cohort"),
            (
                pl.col("longest_consecutive_days") >= MINIMUM_PRE_CALIBRATION_DAYS
            ).alias("meets_pre_calibration_614_day_floor"),
        )
        .sort("series_id")
    )

    cohort_summary: dict[str, Any] = {}
    for cohort in COHORTS:
        selected = coverage.filter(pl.col("cohort") == cohort)
        if selected.is_empty():
            cohort_summary[cohort] = {
                "series_count": 0,
                "series_meeting_614_day_floor": 0,
                "median_calendar_span_days": None,
                "p90_calendar_span_days": None,
                "median_observed_days": None,
                "median_longest_consecutive_days": None,
            }
            continue
        cohort_summary[cohort] = {
            "series_count": selected.height,
            "series_meeting_614_day_floor": selected.filter(
                pl.col("meets_pre_calibration_614_day_floor")
            ).height,
            "median_calendar_span_days": selected["calendar_span_days"].median(),
            "p90_calendar_span_days": selected["calendar_span_days"].quantile(0.9),
            "median_observed_days": selected["observed_days"].median(),
            "median_longest_consecutive_days": selected[
                "longest_consecutive_days"
            ].median(),
        }

    shared_series = (
        train.select("series_id")
        .unique()
        .join(evaluation.select("series_id").unique(), on="series_id", how="inner")
    )
    shared_dates = (
        train.select("day")
        .unique()
        .join(evaluation.select("day").unique(), on="day", how="inner")
    )
    insufficient = coverage.filter(
        pl.col("cohort") == "insufficient_initial_window_activity"
    ).height
    report = {
        "schema_version": 1,
        "qualification_status": "coverage_screen_only_not_independent_evidence",
        "source": {
            "dataset_id": DATASET_ID,
            "revision": DATASET_REVISION,
            "license": "CC BY 4.0",
            "publisher": "Dingdong-Inc",
            "technical_report": None,
            "date_semantics": (
                "dt is date-only; timezone semantics are not documented and are not inferred"
            ),
            "sales_units": (
                "globally normalized; exact coefficient is undocumented, so no physical units "
                "are inferred"
            ),
        },
        "train": {
            "rows": train.height,
            "series_count": coverage.height,
            "first_day": str(train_start),
            "last_day": str(train_end),
            "distinct_dates": train["day"].n_unique(),
        },
        "evaluation": {
            "rows": evaluation.height,
            "series_count": evaluation["series_id"].n_unique(),
            "first_day": str(eval_start),
            "last_day": str(eval_end),
            "labels_excluded_from_cohort_and_eligibility": True,
        },
        "split_integrity": {
            "strict_global_chronology": train_end < eval_start,
            "train_eval_date_overlap_count": shared_dates.height,
            "series_present_in_both_splits": shared_series.height,
        },
        "cohort_definition": {
            "window_start": str(train_start),
            "window_end": str(initial_end),
            "window_days": INITIAL_TRAINING_DAYS,
            "active_day_definition": "observed_sales_normalized > 0",
            "dense": "at least 90 active days",
            "intermittent": "9 to 89 active days",
            "sparse": "8 active days (below 5%, with protocol minimum of 8)",
            "below_sparse_minimum": insufficient,
        },
        "chronology_floor": {
            "minimum_pre_calibration_days": MINIMUM_PRE_CALIBRATION_DAYS,
            "components": {
                "initial_training_days": INITIAL_TRAINING_DAYS,
                "purge_days": PURGE_DAYS,
                "non_overlapping_holdout_windows": HOLDOUT_WINDOWS,
                "days_per_holdout_window": HOLDOUT_WINDOW_DAYS,
            },
            "series_meeting_floor": coverage.filter(
                pl.col("meets_pre_calibration_614_day_floor")
            ).height,
            "by_cohort": cohort_summary,
            "calibration_allocation_included": False,
            "full_issue_75_eligibility_claimed": False,
        },
        "interpretation_limits": [
            (
                "The 614-day floor is a preliminary lower bound before any separate "
                "calibration allocation."
            ),
            "A series meeting this floor is not thereby accepted for Issue #75.",
            (
                "FreshRetailNet-LT and FreshRetailNet-50K share the same publisher; "
                "independence is unproven."
            ),
            (
                "The evaluation split contains exposed labels and is excluded from all "
                "cohort and eligibility calculations."
            ),
            (
                "Sales are globally normalized and are not physical units; the exact "
                "coefficient is undocumented."
            ),
            "The date-only dt field has no documented timezone semantics; none are inferred.",
            (
                "Column null counts are reported; nested vector nulls are rejected by "
                "the adapter; no imputation is performed."
            ),
            (
                "The source has no numeric on-hand snapshots, purchase orders, physical "
                "receipts, supplier identities, or realized supplier lead times."
            ),
            "No global calibration correction or inventory/service outcome claim is authorized.",
        ],
    }
    return report, coverage


def run(output: Path, coverage_output: Path) -> dict[str, Any]:
    """Download the pinned public source ephemerally and write redacted aggregates."""
    with tempfile.TemporaryDirectory(prefix="freshretailnet-lt-") as directory:
        root = Path(directory)
        normalized: dict[str, pl.DataFrame] = {}
        integrity: dict[str, Any] = {}
        for split, expected in EXPECTED_FILES.items():
            local_file = root / expected["name"]
            sha256, size = _download(
                f"{DATASET_BASE_URL}/{expected['name']}",
                local_file,
                expected["bytes"],
            )
            frame, file_report = _read_split(local_file, split)
            normalized[split] = frame
            integrity[split] = {
                **file_report,
                "sha256": sha256,
                "fetched_from_pinned_revision": True,\n                "sha256_recorded": True,
            }
        report, coverage = _summarize_normalized(
            normalized["train"],
            normalized["eval"],
        )
        report["source_missingness"] = {
            "train_column_null_counts": integrity["train"]["column_null_counts"],
            "evaluation_column_null_counts": integrity["eval"]["column_null_counts"],
            "nested_vector_nulls_checked_by_adapter": True,
            "imputation_performed": False,
        }
        report["file_integrity"] = integrity
    output.parent.mkdir(parents=True, exist_ok=True)
    coverage_output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8")
    coverage.write_csv(coverage_output)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("artifacts/freshretailnet-lt-qualification.json"),
    )
    parser.add_argument(
        "--coverage-output",
        type=Path,
        default=Path("artifacts/freshretailnet-lt-series-coverage.csv"),
    )
    args = parser.parse_args()
    report = run(args.output, args.coverage_output)
    print(
        json.dumps(
            {
                "dataset_id": report["source"]["dataset_id"],
                "revision": report["source"]["revision"],
                "train_rows": report["train"]["rows"],
                "train_series": report["train"]["series_count"],
                "series_meeting_614_day_floor": report["chronology_floor"][
                    "series_meeting_floor"
                ],
                "report": str(args.output),
                "coverage": str(args.coverage_output),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
