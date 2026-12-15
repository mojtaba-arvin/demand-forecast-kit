# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Evaluate global panel and per-series baselines with 1–30 days of history."""

from __future__ import annotations

import argparse
import json
import platform
import sys
from datetime import date, datetime
from importlib import import_module
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from statistics import fmean, median
from time import perf_counter
from typing import Any

import polars as pl

from demand_forecast_kit.backtesting import BacktestConfig, qualify_backtest_history, run_backtest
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
from demand_forecast_kit.retail_benchmark import sha256_file

_cohort_module = import_module(
    f"{__package__}.cold_start_cohorts" if __package__ else "cold_start_cohorts"
)
_panel_module = import_module(
    f"{__package__}.run_mlforecast_panel_comparison"
    if __package__
    else "run_mlforecast_panel_comparison"
)
COHORTS = _cohort_module.COHORTS
build_cold_start_panel = _cohort_module.build_cold_start_panel
mase_scale_denominator = _cohort_module.mase_scale_denominator
_build_paired_comparisons = _panel_module._build_paired_comparisons
_run_global_mlforecast = _panel_module._run_global_mlforecast
_summarize_backtest = _panel_module._summarize_backtest

HORIZON_DAYS = 7
ORIGIN_STEP_DAYS = 90
HISTORY_WINDOWS_DAYS = (1, 7, 14, 30)


def _optional_version(package: str) -> str | None:
    try:
        return version(package)
    except PackageNotFoundError:
        return None


def _training_values_for_series(
    panel: pl.DataFrame,
    *,
    series_id: Any,
    train_end_timestamp: Any,
    history_days: int,
) -> list[float]:
    train_end = (
        datetime.fromisoformat(train_end_timestamp)
        if isinstance(train_end_timestamp, str)
        else train_end_timestamp
    )
    return [
        float(value)
        for value in (
            panel.filter(
                (pl.col("series_id").cast(pl.String) == str(series_id))
                & (pl.col("timestamp").cast(pl.Datetime) <= train_end)
            )
            .sort("timestamp")
            .tail(history_days)
            .get_column("demand")
            .to_list()
        )
    ]


def _add_metric_denominators(
    evaluations: list[dict[str, Any]],
    summaries: list[dict[str, Any]],
) -> None:
    for summary in summaries:
        rows = [
            row
            for row in evaluations
            if row["cohort"] == summary["cohort"]
            and row["model_id"] == summary["model_id"]
        ]
        summary.update(
            {
                "wape_denominator_sum": sum(
                    float(row["wape_denominator"]) for row in rows
                ),
                "wape_defined_count": sum(bool(row["wape_defined"]) for row in rows),
                "wape_undefined_count": sum(not bool(row["wape_defined"]) for row in rows),
                "mase_defined_count": sum(bool(row["mase_defined"]) for row in rows),
                "mase_undefined_count": sum(not bool(row["mase_defined"]) for row in rows),
                "signed_bias_defined_count": sum(
                    bool(row["signed_bias_defined"]) for row in rows
                ),
                "signed_bias_undefined_count": sum(
                    not bool(row["signed_bias_defined"]) for row in rows
                ),
                "mase_scale_defined_count": sum(
                    row["mase_scale_denominator"] is not None for row in rows
                ),
                "mase_scale_undefined_count": sum(
                    row["mase_scale_denominator"] is None for row in rows
                ),
                "mase_scale_mean": (
                    fmean(
                        float(row["mase_scale_denominator"])
                        for row in rows
                        if row["mase_scale_denominator"] is not None
                    )
                    if any(row["mase_scale_denominator"] is not None for row in rows)
                    else None
                ),
                "mase_scale_median": (
                    median(
                        float(row["mase_scale_denominator"])
                        for row in rows
                        if row["mase_scale_denominator"] is not None
                    )
                    if any(row["mase_scale_denominator"] is not None for row in rows)
                    else None
                ),
            }
        )


def run_cold_start_comparison(
    source: Path,
    *,
    history_windows_days: tuple[int, ...] = HISTORY_WINDOWS_DAYS,
    max_series_per_cohort: int = 20,
    output: Path = Path("artifacts/uci-electricity-mlforecast-cold-start.json"),
) -> dict[str, Any]:
    """Run deterministic short-history scenarios on the rights-cleared UCI dataset."""
    daily_path = output.with_suffix(".daily.parquet")
    preparation = prepare_uci_electricity(source, daily_path)
    daily = pl.read_parquet(daily_path)
    scenarios: list[dict[str, Any]] = []

    for history_days in history_windows_days:
        panel, cohort_counts, eligibility_summary = build_cold_start_panel(
            daily,
            history_days=history_days,
            horizon_days=HORIZON_DAYS,
            max_series_per_cohort=max_series_per_cohort,
        )
        config = BacktestConfig(
            initial_train_size=history_days,
            horizon=HORIZON_DAYS,
            step=ORIGIN_STEP_DAYS,
            season_length=7,
            max_train_size=history_days,
            quantile_levels=(0.5,),
            coverage_levels=(),
            seed=42,
        )
        qualification = qualify_backtest_history(
            panel.select("series_id", "timestamp", "demand"),
            config,
        )

        baseline_summaries: list[dict[str, Any]] = []
        baseline_evaluations: list[dict[str, Any]] = []
        baseline_failures: list[dict[str, str]] = []
        mase_scale_cache: dict[tuple[str, str], float | None] = {}
        for cohort in COHORTS:
            cohort_panel = panel.filter(pl.col("cohort") == cohort).drop("cohort")
            if cohort_panel.is_empty():
                continue
            adapters: list[Any] = [SeasonalNaiveAdapter(season_length=7)]
            if cohort == "dense":
                adapters.extend(
                    [
                        LightGBMAdapter(num_boost_round=100),
                        AutoETSAdapter(season_length=7),
                        ThetaAdapter(season_length=7, decomposition_type="additive"),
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
                started = perf_counter()
                try:
                    report = run_backtest(cohort_panel, [adapter], config)
                except Exception as exc:
                    baseline_failures.append(
                        {
                            "evaluation_role": "per_series_fallback_candidate",
                            "cohort": cohort,
                            "model_id": adapter.model_id,
                            "reason": f"{type(exc).__name__}: {exc}",
                        }
                    )
                    continue
                elapsed = perf_counter() - started
                summarized = _summarize_backtest(
                    report,
                    cohort=cohort,
                    elapsed_seconds=elapsed,
                )
                denominators = {
                    (item.model_id, item.series_id, item.fold): sum(item.actuals)
                    for item in report.evaluations
                }
                mase_scales: dict[tuple[str, str, int], float | None] = {}
                for item in report.evaluations:
                    cache_key = (str(item.series_id), item.train_end_timestamp)
                    if cache_key not in mase_scale_cache:
                        mase_scale_cache[cache_key] = mase_scale_denominator(
                            _training_values_for_series(
                                panel,
                                series_id=item.series_id,
                                train_end_timestamp=item.train_end_timestamp,
                                history_days=history_days,
                            ),
                            season_length=7,
                        )
                    mase_scales[(item.model_id, item.series_id, item.fold)] = (
                        mase_scale_cache[cache_key]
                    )
                for row in summarized["evaluations"]:
                    key = (row["model_id"], row["series_id"], row["fold"])
                    denominator = float(denominators[key])
                    row["wape_denominator"] = denominator
                    row["wape_defined"] = denominator > 0.0
                    row["signed_bias_defined"] = denominator > 0.0
                    row["mase_defined"] = row["mase"] is not None
                    row["mase_scale_denominator"] = mase_scales[key]
                _add_metric_denominators(
                    summarized["evaluations"],
                    summarized["summaries"],
                )
                for summary in summarized["summaries"]:
                    summary["evaluation_role"] = "per_series_fallback_candidate"
                for evaluation in summarized["evaluations"]:
                    evaluation["evaluation_role"] = "per_series_fallback_candidate"
                baseline_summaries.extend(summarized["summaries"])
                baseline_evaluations.extend(summarized["evaluations"])

        global_result: dict[str, Any] | None = None
        global_failure: dict[str, str] | None = None
        try:
            global_result = _run_global_mlforecast(panel, config)
        except Exception as exc:
            global_failure = {
                "evaluation_role": "global_panel_candidate",
                "error_type": type(exc).__name__,
                "reason": str(exc),
            }

        if global_result is not None:
            global_result["evaluation_role"] = "global_panel_candidate"
            for summary in global_result["summaries_by_cohort"]:
                summary["evaluation_role"] = "global_panel_candidate"
                summary["model_id"] = "mlforecast-global-lgbm"
            for row in global_result["evaluations"]:
                row["evaluation_role"] = "global_panel_candidate"
                row["model_id"] = "mlforecast-global-lgbm"
                test_start = date.fromisoformat(row["test_start_timestamp"])
                test_end = date.fromisoformat(row["test_end_timestamp"])
                actuals = panel.filter(
                    (pl.col("series_id").cast(pl.String) == str(row["series_id"]))
                    & (pl.col("timestamp") >= test_start)
                    & (pl.col("timestamp") <= test_end)
                ).get_column("demand").to_list()
                denominator = sum(float(value) for value in actuals)
                row["wape_denominator"] = denominator
                row["wape_defined"] = denominator > 0.0
                row["signed_bias_defined"] = denominator > 0.0
                row["mase_defined"] = row["mase"] is not None
                cache_key = (str(row["series_id"]), row["train_end_timestamp"])
                if cache_key not in mase_scale_cache:
                    mase_scale_cache[cache_key] = mase_scale_denominator(
                        _training_values_for_series(
                            panel,
                            series_id=row["series_id"],
                            train_end_timestamp=row["train_end_timestamp"],
                            history_days=history_days,
                        ),
                        season_length=7,
                    )
                row["mase_scale_denominator"] = mase_scale_cache[cache_key]
            _add_metric_denominators(
                global_result["evaluations"],
                global_result["summaries_by_cohort"],
            )

        comparisons = (
            _build_paired_comparisons(
                global_result["evaluations"],
                baseline_evaluations,
            )
            if global_result is not None
            else []
        )
        scenarios.append(
            {
                "history_days": history_days,
                "history_bucket": (
                    "1-7 days"
                    if history_days <= 7
                    else "8-14 days"
                    if history_days <= 14
                    else "15-30 days"
                ),
                "horizon_days": HORIZON_DAYS,
                "max_train_size_days": history_days,
                "origin_step_days": ORIGIN_STEP_DAYS,
                "dataset_fingerprint": qualification.dataset_fingerprint,
                "qualification": qualification.to_dict(),
                "selected_series_by_cohort": cohort_counts,
                "eligibility_summary": eligibility_summary,
                "global_model_status": (
                    "evaluated" if global_result is not None else "unsupported_or_failed"
                ),
                "outcome_classification": {
                    "global_panel": (
                        "evaluated" if global_result is not None else "unsupported_or_failed"
                    ),
                    "per_series_fallback": (
                        "evaluated" if baseline_summaries else "unavailable"
                    ),
                    "production_default": "unchanged",
                },
                "global_model": global_result,
                "global_model_failure": global_failure,
                "baseline_summaries": baseline_summaries,
                "baseline_failures": baseline_failures,
                "paired_comparisons": comparisons,
            }
        )

    payload: dict[str, Any] = {
        "schema_version": 1,
        "benchmark": "uci-electricity-global-mlforecast-cold-start",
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
                "Use the accepted UCI Electricity preparation contract: convert 15-minute "
                "kW observations to kWh and aggregate by client and Portuguese-local day."
            ),
        },
        "runtime": {
            "python": sys.version.split()[0],
            "implementation": platform.python_implementation(),
            "platform": platform.platform(),
            "polars": _optional_version("polars"),
            "mlforecast": _optional_version("mlforecast"),
            "lightgbm": _optional_version("lightgbm"),
            "statsforecast": _optional_version("statsforecast"),
        },
        "preparation": preparation,
        "configuration": {
            "history_windows_days": list(history_windows_days),
            "horizon_days": HORIZON_DAYS,
            "origin_step_days": ORIGIN_STEP_DAYS,
            "max_series_per_cohort": max_series_per_cohort,
            "cohort_assignment": (
                "active-day rate computed only from each scenario's initial history window"
            ),
            "max_train_size_equals_history_window": True,
            "seed": 42,
        },
        "scenarios": scenarios,
        "interpretation": (
            "This is a short-history characterization on UCI Electricity, not a second "
            "retail population. It records model failures, undefined denominators, and "
            "unsupported history windows explicitly; very large MASE values must be read "
            "alongside their reported seasonal scale denominator. It does not establish "
            "retail SKU accuracy, stockout behavior, "
            "inventory savings, replenishment performance, or production suitability."
        ),
        "limitations": [
            "The 1–30 day history windows are evaluated independently and are not pooled "
            "with the 365-day UCI Electricity confirmatory protocol.",
            "Short-history cohort labels are descriptive activity-rate strata, not universal "
            "definitions of dense, intermittent, or very-intermittent demand.",
            "A global model failure at a short history length is reported as unsupported or "
            "failed; it is not silently replaced by a per-series result.",
            "No production default or adapter contract is changed by this research script.",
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
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Path to the UCI Electricity source file")
    parser.add_argument(
        "--max-series-per-cohort",
        type=int,
        default=20,
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("artifacts/uci-electricity-mlforecast-cold-start.json"),
    )
    args = parser.parse_args()
    result = run_cold_start_comparison(
        args.source,
        max_series_per_cohort=args.max_series_per_cohort,
        output=args.output,
    )
    print(
        json.dumps(
            [
                {
                    "history_days": item["history_days"],
                    "global_model_status": item["global_model_status"],
                    "selected_series_by_cohort": item["selected_series_by_cohort"],
                }
                for item in result["scenarios"]
            ],
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
