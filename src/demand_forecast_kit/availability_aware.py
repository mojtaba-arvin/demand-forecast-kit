# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Leakage-safe, evidence-aware demand estimates for availability-censored sales."""

from __future__ import annotations

import math
from collections import defaultdict, deque
from typing import Any

import polars as pl

METHOD_ID = "prior-in-stock-median"
METHOD_VERSION = "1.0.0"
_AVAILABILITY_STATES = {"in_stock", "stockout", "partial", "missing", "ambiguous"}
_COHORTS = {"dense", "intermittent", "sparse"}


def _quantile(values: list[float], probability: float) -> float:
    """Return a linearly interpolated empirical quantile for a non-empty sample."""
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    weight = position - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight


def estimate_availability_aware_demand(
    frame: pl.DataFrame,
    *,
    unit: str,
    grain: str,
    source_id: str,
    source_fingerprint: str,
    history_window: int = 28,
    min_history: int = 5,
) -> pl.DataFrame:
    """Estimate latent demand only from prior, fully observed in-stock periods.

    Input rows must contain series_id, timestamp, observed_sales, and
    availability_status. Supported statuses are in_stock, stockout, partial,
    missing, and ambiguous. Partial/missing/ambiguous rows abstain: this method
    does not assume a linear sales/availability relationship.

    The estimate for a stockout row is the median of up to history_window
    preceding in-stock observations for the same series. Its interval is the
    empirical 10th–90th percentile range of that history. No future rows,
    stockout rows, or simulated availability observations enter the history.

    unit, grain, source identity, and source fingerprint are mandatory
    provenance fields. This is a software estimator, not empirical retailer
    validation and not a global correction.
    """
    required = {"series_id", "timestamp", "observed_sales", "availability_status"}
    missing = sorted(required - set(frame.columns))
    if missing:
        raise ValueError(f"availability-aware input is missing columns: {', '.join(missing)}")
    if frame.is_empty():
        raise ValueError("availability-aware input must not be empty")
    for name, value in (
        ("unit", unit),
        ("grain", grain),
        ("source_id", source_id),
        ("source_fingerprint", source_fingerprint),
    ):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{name} must be a non-empty string")
    if history_window < 1 or min_history < 2 or min_history > history_window:
        raise ValueError(
            "history_window must be positive and min_history must be 2..history_window"
        )

    has_fraction = "availability_fraction" in frame.columns
    rows = frame.sort(["series_id", "timestamp"]).iter_rows(named=True)
    history: dict[str, deque[float]] = defaultdict(lambda: deque(maxlen=history_window))
    seen: set[tuple[str, str]] = set()
    output: list[dict[str, Any]] = []

    for row in rows:
        series_id = row["series_id"]
        timestamp = row["timestamp"]
        sales = row["observed_sales"]
        status = row["availability_status"]
        if not isinstance(series_id, str) or not series_id.strip() or timestamp is None:
            raise ValueError("each row requires a non-empty series_id and timestamp")
        key = (series_id, str(timestamp))
        if key in seen:
            raise ValueError("availability-aware input contains duplicate series/timestamp rows")
        seen.add(key)
        if isinstance(sales, bool) or not isinstance(sales, (int, float)):
            raise ValueError("observed_sales must be a finite non-negative number")
        observed_sales = float(sales)
        if not math.isfinite(observed_sales) or observed_sales < 0:
            raise ValueError("observed_sales must be a finite non-negative number")
        if status not in _AVAILABILITY_STATES:
            raise ValueError(f"unsupported availability_status: {status!r}")

        fraction = row.get("availability_fraction") if has_fraction else None
        if fraction is not None:
            if isinstance(fraction, bool) or not isinstance(fraction, (int, float)):
                raise ValueError("availability_fraction must be between 0 and 1")
            if not math.isfinite(float(fraction)) or not 0 <= float(fraction) <= 1:
                raise ValueError("availability_fraction must be between 0 and 1")

        prior = list(history[series_id])
        estimate: float | None = None
        lower: float | None = None
        upper: float | None = None
        lost: float | None = None
        reason: str | None = None
        confidence = "none"

        if status == "in_stock":
            estimate = observed_sales
            lower = observed_sales
            upper = observed_sales
            lost = 0.0
            confidence = "observed"
        elif status == "stockout":
            if len(prior) < min_history:
                reason = "insufficient_prior_in_stock_history"
            else:
                estimate = _quantile(prior, 0.5)
                lower = _quantile(prior, 0.1)
                upper = _quantile(prior, 0.9)
                lost = max(estimate - observed_sales, 0.0)
                confidence = "high" if len(prior) >= 20 else "medium"
        elif status == "partial":
            reason = "partial_availability_not_supported"
        elif status == "missing":
            reason = "availability_missing"
        else:
            reason = "availability_ambiguous"

        output.append(
            {
                "series_id": series_id,
                "timestamp": timestamp,
                "availability_status": status,
                "observed_sales": observed_sales,
                "estimated_demand": estimate,
                "lower_bound": lower,
                "upper_bound": upper,
                "inferred_lost_demand": lost,
                "estimate_status": (
                    "abstained"
                    if estimate is None
                    else ("observed" if status == "in_stock" else "estimated")
                ),
                "abstention_reason": reason,
                "history_count": len(prior),
                "confidence": confidence,
                "method_id": METHOD_ID,
                "method_version": METHOD_VERSION,
                "unit": unit,
                "grain": grain,
                "source_id": source_id,
                "source_fingerprint": source_fingerprint,
            }
        )

        # Only a fully observed in-stock row may update the future history.
        if status == "in_stock":
            history[series_id].append(observed_sales)

    return pl.DataFrame(output)


def evaluate_availability_aware_demand(frame: pl.DataFrame) -> pl.DataFrame:
    """Report bias, interval coverage, and abstention by declared demand cohort.

    The evaluation frame must contain holdout actuals and an explicit cohort
    label. Cohort labels are supplied by the evaluation protocol rather than
    inferred from the holdout, and abstentions remain visible in the report.
    """
    required = {
        "demand_cohort",
        "actual_demand",
        "estimated_demand",
        "lower_bound",
        "upper_bound",
        "estimate_status",
    }
    missing = sorted(required - set(frame.columns))
    if missing:
        raise ValueError(f"evaluation input is missing columns: {', '.join(missing)}")
    if frame.is_empty():
        raise ValueError("evaluation input must not be empty")

    output: list[dict[str, Any]] = []
    for cohort in sorted(_COHORTS):
        cohort_rows = frame.filter(pl.col("demand_cohort") == cohort).to_dicts()
        if not cohort_rows:
            continue
        evaluated: list[tuple[float, float, float, float]] = []
        abstained = 0
        for row in cohort_rows:
            if row["estimate_status"] == "abstained":
                abstained += 1
                continue
            actual = row["actual_demand"]
            estimate = row["estimated_demand"]
            lower = row["lower_bound"]
            upper = row["upper_bound"]
            values = (actual, estimate, lower, upper)
            if any(value is None or not isinstance(value, (int, float)) for value in values):
                raise ValueError(
                    "evaluated rows require numeric actual, estimate, and interval bounds"
                )
            numeric = tuple(float(value) for value in values)
            if any(not math.isfinite(value) for value in numeric):
                raise ValueError("evaluation values must be finite")
            if numeric[2] > numeric[3]:
                raise ValueError("lower_bound must not exceed upper_bound")
            actual_value, estimate_value, lower_value, upper_value = numeric
            evaluated.append((actual_value, estimate_value, lower_value, upper_value))
        count = len(evaluated)
        output.append(
            {
                "demand_cohort": cohort,
                "evaluated_count": count,
                "abstained_count": abstained,
                "abstention_rate": abstained / len(cohort_rows),
                "bias": (
                    sum(estimate - actual for actual, estimate, _, _ in evaluated) / count
                    if count
                    else None
                ),
                "interval_coverage": (
                    sum(lower <= actual <= upper for actual, _, lower, upper in evaluated) / count
                    if count
                    else None
                ),
            }
        )
    unknown = set(frame.get_column("demand_cohort").drop_nulls().unique().to_list()) - _COHORTS
    if unknown:
        raise ValueError(f"unsupported demand_cohort values: {', '.join(sorted(unknown))}")
    return pl.DataFrame(output)
