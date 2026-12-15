# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Deterministic short-history cohort selection for panel cold-start research."""

from __future__ import annotations

import hashlib
from datetime import timedelta

import polars as pl

COHORTS = ("dense", "intermittent", "very-intermittent")


def mase_scale_denominator(
    training_values: list[float] | tuple[float, ...],
    *,
    season_length: int = 7,
) -> float | None:
    """Return the in-sample seasonal MASE scale, or None when undefined/zero."""
    if type(season_length) is not int or season_length < 1:
        raise ValueError("season_length must be a positive integer")
    values = tuple(float(value) for value in training_values)
    if len(values) <= season_length:
        return None
    scale = sum(
        abs(values[index] - values[index - season_length])
        for index in range(season_length, len(values))
    ) / (len(values) - season_length)
    return scale if scale > 0.0 else None


def build_cold_start_panel(
    daily: pl.DataFrame,
    *,
    history_days: int,
    horizon_days: int = 7,
    max_series_per_cohort: int = 20,
) -> tuple[pl.DataFrame, dict[str, int], dict[str, int]]:
    """Select a reproducible panel using only the first short history window."""
    if daily.is_empty():
        raise ValueError("daily history must not be empty")
    required = {"series_id", "timestamp", "demand"}
    missing = sorted(required - set(daily.columns))
    if missing:
        raise ValueError(f"daily history is missing columns: {missing}")
    if type(history_days) is not int or not 1 <= history_days <= 30:
        raise ValueError("history_days must be an integer between 1 and 30")
    if type(horizon_days) is not int or horizon_days < 1:
        raise ValueError("horizon_days must be a positive integer")
    if type(max_series_per_cohort) is not int or max_series_per_cohort < 1:
        raise ValueError("max_series_per_cohort must be a positive integer")

    first_day = daily.get_column("timestamp").min()
    last_day = daily.get_column("timestamp").max()
    if first_day is None or last_day is None:
        raise ValueError("daily history must have valid dates")
    if (last_day - first_day).days + 1 < history_days + horizon_days:
        raise ValueError("daily history is too short for the requested history and horizon")

    cutoff = first_day + timedelta(days=history_days)
    initial = daily.filter(pl.col("timestamp") < cutoff)
    calendar_days = daily.get_column("timestamp").n_unique()
    calendar_span_days = (last_day - first_day).days + 1
    if calendar_days != calendar_span_days:
        raise ValueError("daily history must contain a gap-free daily calendar")
    total_series_count = daily.get_column("series_id").n_unique()
    calendar_counts = daily.group_by("series_id").agg(
        pl.len().alias("total_days"),
        pl.col("timestamp").n_unique().alias("unique_days"),
    )
    complete_calendar = calendar_counts.filter(
        (pl.col("total_days") == calendar_days)
        & (pl.col("unique_days") == calendar_days)
    )
    eligible = complete_calendar.filter(
        pl.col("total_days") >= history_days + horizon_days
    ).select("series_id")
    initial_counts = (
        initial.group_by("series_id")
        .agg(pl.len().alias("initial_days"))
        .filter(pl.col("initial_days") == history_days)
        .select("series_id")
    )
    activity = (
        initial.join(eligible, on="series_id", how="inner")
        .join(initial_counts, on="series_id", how="inner")
        .group_by("series_id")
        .agg((pl.col("demand") > 0.0).sum().alias("active_days"))
        .with_columns((pl.col("active_days") / history_days).alias("activity_rate"))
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
            ids,
            key=lambda value: hashlib.sha256(value.encode("utf-8")).hexdigest(),
        )[:max_series_per_cohort]

    selected_ids = [
        series_id
        for cohort in COHORTS
        for series_id in selected_by_cohort[cohort]
    ]
    if len(selected_ids) < 2:
        raise ValueError("at least two eligible series are required for panel evaluation")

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

    calendars = [
        tuple(group.get_column("timestamp").to_list())
        for group in panel.partition_by("series_id", maintain_order=True)
    ]
    if any(calendar != calendars[0] for calendar in calendars[1:]):
        raise ValueError("selected cold-start series must share one complete daily calendar")

    cohort_counts = {
        cohort: len(selected_by_cohort[cohort]) for cohort in COHORTS
    }
    selected_series_count = sum(cohort_counts.values())
    eligibility_summary = {
        "total_series_count": total_series_count,
        "complete_calendar_series_count": complete_calendar.height,
        "eligible_series_count": eligible.height,
        "excluded_incomplete_calendar_count": (
            total_series_count - complete_calendar.height
        ),
        "excluded_insufficient_history_count": (
            complete_calendar.height - eligible.height
        ),
        "selected_series_count": selected_series_count,
        "unselected_due_to_cohort_cap_count": (
            eligible.height - selected_series_count
        ),
        "required_observations": history_days + horizon_days,
    }
    return panel, cohort_counts, eligibility_summary
