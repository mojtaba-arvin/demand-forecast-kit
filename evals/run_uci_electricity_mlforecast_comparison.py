# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Confirmatory cross-domain MLForecast comparison on UCI Electricity."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import sys
from datetime import timedelta
from importlib.metadata import version
from pathlib import Path
from time import perf_counter
from typing import Any

import polars as pl

from demand_forecast_kit.backtesting import BacktestConfig, run_backtest
from demand_forecast_kit.datasets import (
    UCI_ELECTRICITY_DOI,
    UCI_ELECTRICITY_SOURCE,
    prepare_uci_electricity,
)
from demand_forecast_kit.models.lightgbm import LightGBMAdapter
from demand_forecast_kit.models.seasonal_naive import SeasonalNaiveAdapter
from demand_forecast_kit.models.statistical import (
    AutoETSAdapter,
    CrostonAdapter,
    ThetaAdapter,
    TSBAdapter,
)
from demand_forecast_kit.retail_benchmark import COHORTS, sha256_file
try:
    from .run_mlforecast_panel_comparison import (
        _build_paired_comparisons,
        _run_global_mlforecast,
        _summarize_backtest,
    )
except ImportError:
    from run_mlforecast_panel_comparison import (
        _build_paired_comparisons,
        _run_global_mlforecast,
        _summarize_backtest,
    )

INITIAL_TRAIN_DAYS = 365
HORIZON_DAYS = 7
ORIGIN_STEP_DAYS = 90
SEASON_LENGTH_DAYS = 7


def build_electricity_panel(
    daily: pl.DataFrame,
    *,
    max_series_per_cohort: int = 20,
    cohort_window_days: int = INITIAL_TRAIN_DAYS,
) -> tuple[pl.DataFrame, dict[str, int]]:
    """Select deterministic client cohorts using only the initial training window."""
    if daily.is_empty():
        raise ValueError("daily electricity history must not be empty")
    required = {"series_id", "timestamp", "demand"}
    missing = sorted(required - set(daily.columns))
    if missing:
        raise ValueError(f"daily electricity history is missing columns: {missing}")
    if type(max_series_per_cohort) is not int or max_series_per_cohort < 1:
        raise ValueError("max_series_per_cohort must be a positive integer")
    first_day = daily.get_column("timestamp").min()
    last_day = daily.get_column("timestamp").max()
    if first_day is None or last_day is None:
        raise ValueError("daily electricity history must have valid dates")
    if (last_day - first_day).days + 1 < cohort_window_days + HORIZON_DAYS:
        raise ValueError("daily electricity history is too short for the frozen cohort protocol")
    cutoff = first_day + timedelta(days=cohort_window_days)
    initial = daily.filter(pl.col("timestamp") < cutoff)
    activity = (
        initial.group_by("series_id")
        .agg((pl.col("demand") > 0.0).sum().alias("active_days"))
        .with_columns((pl.col("active_days") / cohort_window_days).alias("activity_rate"))
        .filter(pl.col("active_days") >= 8)
    )
    selected_by_cohort: dict[str, list[str]] = {}
    for cohort in COHORTS:
        if cohort == "dense":
            candidates = activity.filter(pl.col("activity_rate") >= 0.5)
        elif cohort == "intermittent":
            candidates = activity.filter(
                (pl.col("activity_rate") >= 0.05) & (pl.col("activity_rate") < 0.5)
            )
        else:
            candidates = activity.filter(pl.col("activity_rate") < 0.05)
        ids = [str(value) for value in candidates.get_column("series_id").to_list()]
        selected_by_cohort[cohort] = sorted(
            ids, key=lambda value: hashlib.sha256(value.encode("utf-8")).hexdigest()
        )[:max_series_per_cohort]
    selected_ids = [series_id for cohort in COHORTS for series_id in selected_by_cohort[cohort]]
    if len(selected_ids) < 2:
        raise ValueError("at least two eligible client series are required")
    cohort_by_id = {
        series_id: cohort
        for cohort, series_ids in selected_by_cohort.items()
        for series_id in series_ids
    }
    panel = (
        daily.filter(pl.col("series_id").is_in(selected_ids))
        .with_columns(pl.col("series_id").replace_strict(cohort_by_id).alias("cohort"))
        .sort(["series_id", "timestamp"])
    )
    counts = {cohort: len(selected_by_cohort[cohort]) for cohort in COHORTS}
    return panel, counts


def run_comparison(
    source: Path,
    *,
    max_series_per_cohort: int = 20,
    output: Path = Path("artifacts/uci-electricity-mlforecast-comparison.json"),
) -> dict[str, Any]:
    """Compare global MLForecast with per-series LightGBM/StatsForecast on 370 clients."""
    daily_path = output.with_suffix(".daily.parquet")
    preparation = prepare_uci_electricity(source, daily_path)
    daily = pl.read_parquet(daily_path)
    panel, cohort_counts = build_electricity_panel(
        daily, max_series_per_cohort=max_series_per_cohort
    )
    config = BacktestConfig(
        initial_train_size=INITIAL_TRAIN_DAYS,
        horizon=HORIZON_DAYS,
        step=ORIGIN_STEP_DAYS,
        season_length=SEASON_LENGTH_DAYS,
        quantile_levels=(0.5,),
        coverage_levels=(),
        seed=42,
    )

    baseline_summaries: list[dict[str, Any]] = []
    baseline_evaluations: list[dict[str, Any]] = []
    baseline_failures: list[dict[str, str]] = []
    for cohort in COHORTS:
        cohort_panel = panel.filter(pl.col("cohort") == cohort).drop("cohort")
        if cohort_panel.is_empty():
            continue
        adapters: list[Any] = [SeasonalNaiveAdapter(season_length=SEASON_LENGTH_DAYS)]
        if cohort == "dense":
            adapters.extend(
                [
                    LightGBMAdapter(num_boost_round=100),
                    AutoETSAdapter(season_length=SEASON_LENGTH_DAYS),
                    ThetaAdapter(
                        season_length=SEASON_LENGTH_DAYS,
                        decomposition_type="additive",
                    ),
                ]
            )
        else:
            adapters.extend(
                [
                    CrostonAdapter(variant="sba", conformal_windows=2),
                    TSBAdapter(conformal_windows=2),
                ]
            )
        for adapter in adapters:
            try:
                started = perf_counter()
                report = run_backtest(cohort_panel, [adapter], config)
                elapsed = perf_counter() - started
            except Exception as exc:
                baseline_failures.append(
                    {
                        "cohort": cohort,
                        "model_id": adapter.model_id,
                        "reason": f"{type(exc).__name__}: {exc}",
                    }
                )
                continue
            result = _summarize_backtest(report, cohort=cohort, elapsed_seconds=elapsed)
            baseline_summaries.extend(result["summaries"])
            baseline_evaluations.extend(result["evaluations"])

    global_result = _run_global_mlforecast(panel, config)
    comparisons = _build_paired_comparisons(
        global_result["evaluations"], baseline_evaluations
    )
    payload: dict[str, Any] = {
        "schema_version": 1,
        "benchmark": "uci-electricity-global-mlforecast-confirmatory",
        "provenance": {
            "dataset": "ElectricityLoadDiagrams20112014",
            "creator": "Artur Trindade",
            "citation": (
                "Trindade, A. (2015). ElectricityLoadDiagrams20112014. "
                "UCI Machine Learning Repository."
            ),
            "doi": UCI_ELECTRICITY_DOI,
            "source_url": "https://archive.ics.uci.edu/dataset/321/electricity",
            "download_url": UCI_ELECTRICITY_SOURCE,
            "license": "CC BY 4.0",
            "source_file_sha256": sha256_file(source),
            "preprocessing": (
                "Convert 15-minute kW observations to kWh by dividing by four; "
                "aggregate by client and Portuguese-local calendar day; preserve "
                "source DST semantics and leading zeroes."
            ),
        },
        "runtime": {
            "python": sys.version.split()[0],
            "implementation": platform.python_implementation(),
            "platform": platform.platform(),
            "polars": version("polars"),
            "mlforecast": version("mlforecast"),
            "lightgbm": version("lightgbm"),
            "statsforecast": version("statsforecast"),
        },
        "preparation": preparation,
        "configuration": {
            "series_count": panel.get_column("series_id").n_unique(),
            "selected_series_by_cohort": cohort_counts,
            "initial_train_days": INITIAL_TRAIN_DAYS,
            "horizon_days": HORIZON_DAYS,
            "origin_step_days": ORIGIN_STEP_DAYS,
            "season_length_days": SEASON_LENGTH_DAYS,
            "cohort_window_days": INITIAL_TRAIN_DAYS,
            "cohort_assignment": "active-day rate computed only in the initial training window",
            "seed": config.seed,
        },
        "baseline_summaries": baseline_summaries,
        "baseline_failures": baseline_failures,
        "global_model": global_result,
        "paired_comparisons": comparisons,
        "interpretation": (
            "This is an independent cross-domain electricity-load replication of the "
            "global panel forecasting method. It is not a second retail population and "
            "cannot establish retail SKU accuracy, stockout behavior, inventory savings, "
            "or replenishment performance. Holm correction is applied within this "
            "dataset's predeclared model/cohort/primary-metric comparison family."
        ),
        "limitations": [
            "The 365-day initial window, 7-day horizon and 90-day origin step are specific "
            "to this daily electricity dataset and are not directly pooled with the retail "
            "protocol.",
            "Only observed energy consumption is evaluated; no exogenous future covariates "
            "are used.",
            "Process-wide memory and production-scale resource claims are outside this benchmark.",
        ],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        + "\n",
        encoding="utf-8",
    )
    daily_path.unlink(missing_ok=True)
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Extracted LD2011_2014.txt file")
    parser.add_argument("--max-series-per-cohort", type=int, default=20)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("artifacts/uci-electricity-mlforecast-comparison.json"),
    )
    args = parser.parse_args()
    result = run_comparison(
        args.source,
        max_series_per_cohort=args.max_series_per_cohort,
        output=args.output,
    )
    print(json.dumps(result["paired_comparisons"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
