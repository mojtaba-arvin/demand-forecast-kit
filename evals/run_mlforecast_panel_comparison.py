# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Compare global MLForecast panel training with per-series LightGBM/StatsForecast."""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from dataclasses import asdict
from importlib import import_module
from importlib.metadata import version
from pathlib import Path
from statistics import fmean, pstdev
from time import perf_counter
from typing import Any

import polars as pl

from demand_forecast_kit.backtesting import (
    BacktestConfig,
    BacktestReport,
    qualify_backtest_history,
    rolling_origin_splits,
    run_backtest,
)
from demand_forecast_kit.comparison import compare_paired_series_metrics
from demand_forecast_kit.metrics import mean_absolute_scaled_error
from demand_forecast_kit.models.lightgbm import LightGBMAdapter
from demand_forecast_kit.models.seasonal_naive import SeasonalNaiveAdapter
from demand_forecast_kit.models.statistical import (
    AutoETSAdapter,
    CrostonAdapter,
    ThetaAdapter,
    TSBAdapter,
)
from demand_forecast_kit.retail_benchmark import (
    COHORTS,
    build_cohort_panel,
    prepare_daily_demand,
    sha256_file,
)

run_isolated = import_module(
    f"{__package__}.isolated_measurement"
    if __package__
    else "isolated_measurement"
).run_isolated

DATASET_DOI = "https://doi.org/10.24432/C5BW33"
DATASET_URL = "https://archive.ics.uci.edu/dataset/352/online-retail"
INITIAL_TRAIN_SIZE = 180
HORIZON = 14
STEP = 7
SEASON_LENGTH = 7


def _process_peak_rss_mb() -> float | None:
    try:
        resource = import_module("resource")
    except ImportError:  # pragma: no cover - unavailable on some platforms
        return None
    peak = float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    return peak / (1024.0 * 1024.0 if sys.platform == "darwin" else 1024.0)


def _macro(values: list[float | None]) -> float | None:
    defined = [value for value in values if value is not None]
    return fmean(defined) if defined else None


def _summarize_backtest(
    report: BacktestReport, *, cohort: str, elapsed_seconds: float
) -> dict[str, Any]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for item in report.evaluations:
        actual = item.actuals
        predicted = item.quantile_forecasts[0.5]
        denominator = sum(actual)
        wape = (
            sum(abs(left - right) for left, right in zip(actual, predicted, strict=True))
            / denominator
            if denominator > 0.0
            else None
        )
        bias = (
            sum(right - left for left, right in zip(actual, predicted, strict=True)) / denominator
            if denominator > 0.0
            else None
        )
        grouped.setdefault(item.model_id, []).append(
            {
                "series_id": item.series_id,
                "fold": item.fold,
                "mase": item.mase,
                "wape": wape,
                "signed_bias": bias,
            }
        )

    summaries: list[dict[str, Any]] = []
    versions = {item.model_id: item.model_version for item in report.model_summaries}
    for model_id, rows in sorted(grouped.items()):
        summaries.append(
            {
                "cohort": cohort,
                "model_id": model_id,
                "model_version": versions[model_id],
                "series_count": len({row["series_id"] for row in rows}),
                "fold_count": len(rows),
                "fit_predict_seconds": elapsed_seconds,
                "macro_mean_mase": _macro([row["mase"] for row in rows]),
                "mase_population_std": (
                    pstdev([float(row["mase"]) for row in rows if row["mase"] is not None])
                    if sum(row["mase"] is not None for row in rows) > 1
                    else None
                ),
                "macro_mean_wape": _macro([row["wape"] for row in rows]),
                "wape_population_std": (
                    pstdev([float(row["wape"]) for row in rows if row["wape"] is not None])
                    if sum(row["wape"] is not None for row in rows) > 1
                    else None
                ),
                "macro_signed_bias": _macro([row["signed_bias"] for row in rows]),
            }
        )
    return {
        "dataset_fingerprint": report.dataset_fingerprint,
        "summaries": summaries,
        "evaluations": [
            {
                "cohort": cohort,
                "model_id": item.model_id,
                "model_version": item.model_version,
                "series_id": item.series_id,
                "fold": item.fold,
                "train_end_timestamp": item.train_end_timestamp,
                "test_start_timestamp": item.test_start_timestamp,
                "test_end_timestamp": item.test_end_timestamp,
                "mase": item.mase,
                "wape": next(
                    row["wape"]
                    for row in grouped[item.model_id]
                    if row["series_id"] == item.series_id and row["fold"] == item.fold
                ),
                "signed_bias": next(
                    row["signed_bias"]
                    for row in grouped[item.model_id]
                    if row["series_id"] == item.series_id and row["fold"] == item.fold
                ),
            }
            for item in report.evaluations
        ],
    }


def _training_panel_for_origin(panel: pl.DataFrame, train_end: Any) -> pl.DataFrame:
    """Return only panel rows observable at or before one forecast origin."""
    return (
        panel.filter(pl.col("timestamp") <= train_end)
        .select(
            pl.col("series_id").alias("unique_id"),
            pl.col("timestamp").alias("ds"),
            pl.col("demand").alias("y"),
        )
        .sort(["unique_id", "ds"])
    )


def _run_global_mlforecast(
    panel: pl.DataFrame,
    config: BacktestConfig,
) -> dict[str, Any]:
    """Fit one global LightGBM model per origin on the complete eligible SKU panel."""
    try:
        from lightgbm import LGBMRegressor
        from mlforecast import MLForecast
    except ImportError as exc:
        raise RuntimeError(
            'Install the optional "panel-research" and "lightgbm" extras to run this benchmark.'
        ) from exc

    dataset_fingerprint = qualify_backtest_history(
        panel.select("series_id", "timestamp", "demand"), config
    ).dataset_fingerprint
    series_groups = panel.partition_by("series_id", maintain_order=True)
    if len(series_groups) < 2:
        raise ValueError("global panel evaluation requires at least two series")
    timestamps = tuple(series_groups[0].get_column("timestamp").to_list())
    if any(tuple(group.get_column("timestamp").to_list()) != timestamps for group in series_groups):
        raise ValueError("all selected panel series must share the same complete daily calendar")

    histories = {
        str(group.get_column("series_id")[0]): tuple(
            float(value) for value in group.get_column("demand").to_list()
        )
        for group in series_groups
    }
    cohort_by_series = {
        str(group.get_column("series_id")[0]): str(group.get_column("cohort")[0])
        for group in series_groups
    }
    splits = rolling_origin_splits(len(timestamps), config)
    evaluations: list[dict[str, Any]] = []
    fold_runtimes: list[float] = []
    fold_fit_runtimes: list[float] = []
    fold_predict_runtimes: list[float] = []
    fold_timings: list[dict[str, float | int]] = []

    for split in splits:
        train_end = timestamps[split.train_end - 1]
        test_start = timestamps[split.test_start]
        test_end = timestamps[split.test_end - 1]
        training_panel = _training_panel_for_origin(panel, train_end)
        forecaster = MLForecast(
            models={
                "mlforecast_global_lgbm": LGBMRegressor(
                    objective="quantile",
                    alpha=0.5,
                    n_estimators=100,
                    num_leaves=15,
                    min_child_samples=5,
                    random_state=config.seed,
                    n_jobs=1,
                    verbosity=-1,
                    deterministic=True,
                    force_col_wise=True,
                )
            },
            freq="1d",
            lags=[1, 7, 14, 28],
            date_features=["weekday"],
            num_threads=1,
        )
        fit_started = perf_counter()
        forecaster.fit(training_panel)
        fit_elapsed = perf_counter() - fit_started
        predict_started = perf_counter()
        predictions_raw = forecaster.predict(h=config.horizon)
        predict_elapsed = perf_counter() - predict_started
        fold_fit_runtimes.append(fit_elapsed)
        fold_predict_runtimes.append(predict_elapsed)
        fold_runtimes.append(fit_elapsed + predict_elapsed)
        fold_timings.append(
            {
                "fold": split.fold,
                "fit_seconds": fit_elapsed,
                "predict_seconds": predict_elapsed,
            }
        )

        predictions = (
            predictions_raw
            if isinstance(predictions_raw, pl.DataFrame)
            else pl.from_pandas(predictions_raw)
        )
        predictions = predictions.rename(
            {
                "unique_id": "series_id",
                "ds": "timestamp",
                "mlforecast_global_lgbm": "forecast",
            }
        ).with_columns(pl.col("forecast").cast(pl.Float64, strict=True).clip(lower_bound=0.0))
        actual = panel.filter(
            (pl.col("timestamp") >= test_start) & (pl.col("timestamp") <= test_end)
        ).select("series_id", "timestamp", "demand")
        joined = actual.join(
            predictions.select("series_id", "timestamp", "forecast"),
            on=["series_id", "timestamp"],
            how="inner",
        ).sort(["series_id", "timestamp"])
        expected_rows = len(histories) * config.horizon
        if joined.height != expected_rows:
            raise RuntimeError(
                f"MLForecast returned {joined.height} aligned rows; expected {expected_rows}"
            )

        for series_id, history in histories.items():
            series_rows = joined.filter(pl.col("series_id") == series_id)
            actuals = tuple(float(value) for value in series_rows.get_column("demand").to_list())
            forecasts = tuple(
                float(value) for value in series_rows.get_column("forecast").to_list()
            )
            training_values = history[split.train_start : split.train_end]
            denominator = sum(actuals)
            absolute_error = sum(
                abs(left - right) for left, right in zip(actuals, forecasts, strict=True)
            )
            signed_error = sum(right - left for left, right in zip(actuals, forecasts, strict=True))
            evaluations.append(
                {
                    "cohort": cohort_by_series[series_id],
                    "series_id": series_id,
                    "fold": split.fold,
                    "train_size": len(training_values),
                    "train_end_timestamp": str(train_end),
                    "test_start_timestamp": str(test_start),
                    "test_end_timestamp": str(test_end),
                    "mase": mean_absolute_scaled_error(
                        actuals,
                        forecasts,
                        training_values,
                        season_length=config.season_length,
                    ),
                    "wape": absolute_error / denominator if denominator > 0.0 else None,
                    "signed_bias": signed_error / denominator if denominator > 0.0 else None,
                }
            )

    summaries: list[dict[str, Any]] = []
    for cohort in COHORTS:
        rows = [item for item in evaluations if item["cohort"] == cohort]
        if not rows:
            continue
        summaries.append(
            {
                "cohort": cohort,
                "model_id": "mlforecast-global-lgbm",
                "model_version": (
                    f"mlforecast-{version('mlforecast')}+lightgbm-{version('lightgbm')}"
                ),
                "series_count": len({item["series_id"] for item in rows}),
                "fold_count": len(rows),
                "macro_mean_mase": _macro([item["mase"] for item in rows]),
                "macro_mean_wape": _macro([item["wape"] for item in rows]),
                "macro_signed_bias": _macro([item["signed_bias"] for item in rows]),
            }
        )

    return {
        "dataset_fingerprint": dataset_fingerprint,
        "model_id": "mlforecast-global-lgbm",
        "model_version": f"mlforecast-{version('mlforecast')}+lightgbm-{version('lightgbm')}",
        "training_scope": (
            "one global model fitted to the complete multi-series panel at each origin"
        ),
        "features": {
            "lags": [1, 7, 14, 28],
            "date_features": ["weekday"],
            "future_covariates": [],
        },
        "fold_count": len(splits),
        "series_count": len(histories),
        "total_fit_seconds": sum(fold_fit_runtimes),
        "total_predict_seconds": sum(fold_predict_runtimes),
        "total_fit_predict_seconds": sum(fold_runtimes),
        "mean_fit_predict_seconds_per_fold": fmean(fold_runtimes),
        "fold_timings": fold_timings,
        "summaries_by_cohort": summaries,
        "evaluations": evaluations,
    }


def _series_metric_means(
    evaluations: list[dict[str, Any]],
    *,
    cohort: str,
    metric: str,
) -> dict[str, float]:
    grouped: dict[str, list[float]] = defaultdict(list)
    for row in evaluations:
        if row["cohort"] != cohort:
            continue
        value = row.get("signed_bias") if metric == "absolute_signed_bias" else row.get(metric)
        if value is not None:
            normalized = float(value)
            if metric == "absolute_signed_bias":
                grouped[row["series_id"]].append(normalized)
            else:
                grouped[row["series_id"]].append(normalized)
    if metric == "absolute_signed_bias":
        return {series_id: abs(fmean(values)) for series_id, values in grouped.items() if values}
    return {series_id: fmean(values) for series_id, values in grouped.items() if values}


def _apply_holm_adjustment(
    comparisons: list[dict[str, Any]],
    *,
    primary_metrics: tuple[str, ...] = ("mase", "wape"),
) -> list[dict[str, Any]]:
    """Apply Holm step-down correction across evaluated primary comparisons."""
    family = [
        index
        for index, row in enumerate(comparisons)
        if row.get("status") == "evaluated"
        and row.get("metric") in primary_metrics
        and isinstance(row.get("p_value"), (int, float))
    ]
    ordered = sorted(family, key=lambda index: float(comparisons[index]["p_value"]))
    family_size = len(ordered)
    running_adjusted = 0.0
    for rank, index in enumerate(ordered):
        raw = float(comparisons[index]["p_value"])
        candidate = min(1.0, (family_size - rank) * raw)
        running_adjusted = max(running_adjusted, candidate)
        comparisons[index]["holm_adjusted_p_value"] = running_adjusted
        comparisons[index]["holm_family_size"] = family_size
        comparisons[index]["primary_metric"] = True
    for index, row in enumerate(comparisons):
        if index not in family:
            row["holm_adjusted_p_value"] = None
            row["holm_family_size"] = family_size
            row["primary_metric"] = row.get("metric") in primary_metrics
    return comparisons


def _build_paired_comparisons(
    global_evaluations: list[dict[str, Any]],
    baseline_evaluations: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Compare global forecasts with per-series baselines at the SKU cluster level."""
    comparisons: list[dict[str, Any]] = []
    metrics = ("mase", "wape", "absolute_signed_bias")
    cohorts = sorted({row["cohort"] for row in global_evaluations})
    baseline_models = sorted({row["model_id"] for row in baseline_evaluations})
    for cohort in cohorts:
        candidate_by_metric = {
            metric: _series_metric_means(global_evaluations, cohort=cohort, metric=metric)
            for metric in metrics
        }
        for baseline_model in baseline_models:
            baseline_rows = [
                row
                for row in baseline_evaluations
                if row["cohort"] == cohort and row["model_id"] == baseline_model
            ]
            if not baseline_rows:
                continue
            for metric in metrics:
                baseline_values = _series_metric_means(baseline_rows, cohort=cohort, metric=metric)
                candidate_values = candidate_by_metric[metric]
                common_series = sorted(set(baseline_values) & set(candidate_values))
                if len(common_series) < 2:
                    comparisons.append(
                        {
                            "cohort": cohort,
                            "baseline_model": baseline_model,
                            "metric": metric,
                            "status": "insufficient_paired_series",
                            "paired_series_count": len(common_series),
                        }
                    )
                    continue
                comparison = compare_paired_series_metrics(
                    {key: baseline_values[key] for key in common_series},
                    {key: candidate_values[key] for key in common_series},
                    baseline_name=baseline_model,
                    candidate_name="mlforecast-global-lgbm",
                    bootstrap_samples=2000,
                    permutation_samples=5000,
                    seed=42,
                )
                comparisons.append(
                    {
                        "cohort": cohort,
                        "baseline_model": baseline_model,
                        "metric": metric,
                        "status": "evaluated",
                        "paired_series_ids": common_series,
                        "paired_series_count": len(common_series),
                        **asdict(comparison),
                    }
                )
    return _apply_holm_adjustment(comparisons)


def run_comparison(
    workbook: Path,
    *,
    max_skus_per_cohort: int = 10,
    output: Path = Path("artifacts/uci-online-retail-mlforecast-comparison.json"),
) -> dict[str, Any]:
    """Run panel-global MLForecast and per-series baselines on identical origins."""
    transactions = pl.read_excel(workbook, engine="calamine")
    daily = prepare_daily_demand(transactions)
    panel, cohort_counts = build_cohort_panel(
        daily,
        max_skus_per_cohort=max_skus_per_cohort,
        cohort_window_days=INITIAL_TRAIN_SIZE,
    )
    config = BacktestConfig(
        initial_train_size=INITIAL_TRAIN_SIZE,
        horizon=HORIZON,
        step=STEP,
        season_length=SEASON_LENGTH,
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
    baseline_fingerprints: dict[str, str] = {}
    baseline_failures: list[dict[str, Any]] = []
    isolated_resource_measurements: list[dict[str, Any]] = []
    for cohort in COHORTS:
        cohort_panel = panel.filter(pl.col("cohort") == cohort).drop("cohort")
        if cohort_panel.is_empty():
            continue
        adapters: list[Any] = [SeasonalNaiveAdapter(season_length=SEASON_LENGTH)]
        if cohort == "dense":
            adapters.extend(
                [
                    LightGBMAdapter(num_boost_round=100),
                    AutoETSAdapter(season_length=SEASON_LENGTH),
                    ThetaAdapter(
                        season_length=SEASON_LENGTH,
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
            measurement = run_isolated(
                run_backtest,
                args=(cohort_panel, [adapter], config),
                timeout_seconds=3600.0,
            )
            if measurement["status"] != "success":
                isolated_resource_measurements.append(
                    {
                        "scope": "per_series_candidate",
                        "cohort": cohort,
                        "model_id": adapter.model_id,
                        "status": measurement["status"],
                        "termination_reason": measurement["termination_reason"],
                        "fit_predict_seconds": measurement["elapsed_seconds"],
                        "timing_granularity": "combined_backtest_per_cohort",
                        "baseline_rss_mb": measurement["baseline_rss_mb"],
                        "peak_rss_mb": measurement["peak_rss_mb"],
                        "rss_measurement_method": measurement["rss_measurement_method"],
                        "peak_rss_delta_mb": measurement["peak_rss_delta_mb"],
                        "exit_code": measurement["exit_code"],
                        "error_type": measurement["error_type"],
                        "error": measurement["error"],
                        "python_stderr": measurement["python_stderr"],
                    }
                )
            if measurement["status"] != "success":
                baseline_failures.append(
                    {
                        "cohort": cohort,
                        "model_id": adapter.model_id,
                        "reason": (
                            f'{measurement["error_type"]}: {measurement["error"]}'
                        ),
                    }
                )
                continue
            report = measurement["result"]
            baseline_fingerprints.setdefault(cohort, report.dataset_fingerprint)
            isolated_resource_measurements.append(
                {
                    "scope": "per_series_candidate",
                    "cohort": cohort,
                    "model_id": adapter.model_id,
                    "model_version": report.model_summaries[0].model_version,
                    "dataset_fingerprint": report.dataset_fingerprint,
                    "status": measurement["status"],
                    "termination_reason": measurement["termination_reason"],
                    "fit_predict_seconds": measurement["elapsed_seconds"],
                    "timing_granularity": "combined_backtest_per_cohort",
                    "baseline_rss_mb": measurement["baseline_rss_mb"],
                    "peak_rss_mb": measurement["peak_rss_mb"],
                    "rss_measurement_method": measurement["rss_measurement_method"],
                    "peak_rss_delta_mb": measurement["peak_rss_delta_mb"],
                    "exit_code": measurement["exit_code"],
                    "error_type": None,
                    "error": None,
                    "python_stderr": measurement["python_stderr"],
                }
            )
            baseline_result = _summarize_backtest(
                report,
                cohort=cohort,
                elapsed_seconds=measurement["elapsed_seconds"],
            )
            baseline_summaries.extend(baseline_result["summaries"])
            baseline_evaluations.extend(baseline_result["evaluations"])

    global_measurement = run_isolated(
        _run_global_mlforecast,
        args=(panel, config),
        timeout_seconds=3600.0,
    )
    global_result = (
        global_measurement["result"]
        if global_measurement["status"] == "success"
        else None
    )
    isolated_resource_measurements.append(
        {
            "scope": "global_panel_candidate",
            "cohort": "all",
            "model_id": "mlforecast-global-lgbm",
            "status": global_measurement["status"],
            "termination_reason": global_measurement["termination_reason"],
            "model_version": (
                global_result["model_version"] if global_result is not None else None
            ),
            "dataset_fingerprint": (
                global_result["dataset_fingerprint"]
                if global_result is not None
                else None
            ),
            "fit_seconds": (
                global_result["total_fit_seconds"]
                if global_result is not None
                else None
            ),
            "predict_seconds": (
                global_result["total_predict_seconds"]
                if global_result is not None
                else None
            ),
            "fit_predict_seconds": global_measurement["elapsed_seconds"],
            "timing_granularity": "separate_fit_and_predict",
            "baseline_rss_mb": global_measurement["baseline_rss_mb"],
            "peak_rss_mb": global_measurement["peak_rss_mb"],
            "rss_measurement_method": global_measurement["rss_measurement_method"],
            "peak_rss_delta_mb": global_measurement["peak_rss_delta_mb"],
            "exit_code": global_measurement["exit_code"],
            "error_type": global_measurement["error_type"],
            "error": global_measurement["error"],
            "python_stderr": global_measurement["python_stderr"],
        }
    )
    if global_result is None:
        raise RuntimeError(
            "isolated global MLForecast candidate failed: "
            f'{global_measurement["error_type"]}: {global_measurement["error"]}'
        )
    if qualification.dataset_fingerprint != global_result["dataset_fingerprint"]:
        raise RuntimeError("global panel fingerprint does not match the qualified input panel")

    payload: dict[str, Any] = {
        "schema_version": 1,
        "benchmark": "uci-online-retail-global-mlforecast-comparison",
        "provenance": {
            "dataset": "UCI Online Retail",
            "creator": "Daqing Chen",
            "citation": "Chen, D. (2015). Online Retail. UCI Machine Learning Repository.",
            "doi": DATASET_DOI,
            "source_url": DATASET_URL,
            "license": "CC BY 4.0",
            "source_file_sha256": sha256_file(workbook),
            "dataset_fingerprint": qualification.dataset_fingerprint,
            "preprocessing": (
                "Exclude cancellation invoices and non-positive quantities; aggregate positive "
                "quantities by StockCode and calendar day; fill no-sale days with zero. "
                "This measures gross outbound unit demand, not net returns."
            ),
        },
        "configuration": {
            "initial_train_size_days": INITIAL_TRAIN_SIZE,
            "forecast_horizon_days": HORIZON,
            "origin_step_days": STEP,
            "season_length": SEASON_LENGTH,
            "quantile_levels": [0.5],
            "seed": config.seed,
            "max_skus_per_cohort": max_skus_per_cohort,
            "series_counts_by_cohort": cohort_counts,
            "fold_count": global_result["fold_count"],
        },
        "global_model": global_result,
        "per_series_baselines": baseline_summaries,
        "per_series_baseline_evaluations": baseline_evaluations,
        "paired_comparisons": _build_paired_comparisons(
            global_result["evaluations"], baseline_evaluations
        ),
        "baseline_dataset_fingerprints_by_cohort": baseline_fingerprints,
        "baseline_failures": baseline_failures,
        "process_peak_rss_mb": _process_peak_rss_mb(),
        "memory_measurement_scope": (
            "Compare candidate memory only through isolated_resource_measurements. "
            "process_peak_rss_mb is the parent coordinator process high-water mark "
            "and is not a candidate metric."
        ),
        "resource_measurement_protocol": {
            "process_start_method": "spawn",
            "baseline_rss_measurement": (
                "current resident pages from /proc/self/statm where available; "
                "resource high-water mark is the portable fallback"
            ),
            "peak_rss_measurement": (
                "10 ms sampled current RSS from /proc/self/statm; resource ru_maxrss "
                "is used only when /proc is unavailable and is labelled per worker"
            ),
            "peak_rss_delta_definition": (
                "max(0, child peak RSS minus child baseline RSS); use for incremental "
                "candidate memory, while peak_rss_mb remains absolute process high-water"
            ),
            "termination_classification": (
                "SIGKILL is labelled sigkill_or_oom because the process exit code alone "
                "cannot distinguish an OOM killer from an external SIGKILL."
            ),
            "timeout_seconds_per_candidate": 3600.0,
            "cpu_time_limit_seconds": None,
            "address_space_limit_bytes": None,
            "resource_limits_note": (
                "No per-process CPU or address-space cap is imposed; every candidate "
                "uses the same runner-provided limits in a fresh child process."
            ),
        },
        "isolated_resource_measurements": isolated_resource_measurements,
        "cold_start_evaluation": (
            "Not evaluated: this benchmark requires a 180-day initial training history per SKU."
        ),
        "limitations": [
            "This is a point-forecast comparison; it does not evaluate "
            "probabilistic interval calibration.",
            "UCI Online Retail contains transaction sales, not numeric on-hand snapshots, "
            "stockout labels, purchase-order events, physical receipts, or supplier "
            "realized lead times.",
            "Results apply only to the deterministic selected SKU sample "
            "and this historical retailer.",
            "This benchmark does not establish inventory savings, service-level "
            "improvement, or production performance.",
            "The global model is trained across the panel at each origin; per-series "
            "baselines retain their existing one-series adapter lifecycle.",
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
    parser.add_argument("workbook", type=Path, help="Path to the UCI Online Retail.xlsx file")
    parser.add_argument("--max-skus-per-cohort", type=int, default=10)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("artifacts/uci-online-retail-mlforecast-comparison.json"),
    )
    args = parser.parse_args()
    result = run_comparison(
        args.workbook,
        max_skus_per_cohort=args.max_skus_per_cohort,
        output=args.output,
    )
    print(json.dumps(result["global_model"]["summaries_by_cohort"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
