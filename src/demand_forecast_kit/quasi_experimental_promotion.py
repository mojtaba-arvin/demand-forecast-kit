# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Evidence-gated Difference-in-Differences for balanced panel observations.

This module deliberately implements a narrow, transparent two-group/two-period
family with explicit pretrend and placebo magnitude gates. It does not claim
that passing diagnostics proves parallel trends or identifies a real campaign.
"""

from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass
from math import fsum, isfinite


@dataclass(frozen=True, slots=True)
class PromotionPanelObservation:
    """One unit-period outcome; repeated rows belong to the same unit cluster."""

    unit_id: str
    period: int
    treated: bool
    outcome: float


@dataclass(frozen=True, slots=True)
class DifferenceInDifferencesDesign:
    """Predeclared panel windows and conservative diagnostic thresholds."""

    experiment_id: str
    pre_periods: tuple[int, ...]
    post_periods: tuple[int, ...]
    max_pretrend_slope_difference: float
    max_placebo_effect: float
    min_units_per_arm: int = 10
    bootstrap_samples: int = 2000
    analysis_seed: int = 0
    min_common_support_fraction: float = 0.8


@dataclass(frozen=True, slots=True)
class DifferenceInDifferencesResult:
    """DiD result; failed design gates never carry a causal point estimate."""

    experiment_id: str
    status: str
    causal_estimate: float | None
    confidence_interval: tuple[float, float] | None
    treatment_units: int
    control_units: int
    pretrend_slope_difference: float | None
    placebo_effect: float | None
    diagnostics: tuple[str, ...]
    bootstrap_samples: int
    analysis_seed: int
    common_support_treatment_fraction: float | None = None
    common_support_control_fraction: float | None = None


def _mean(values: Sequence[float]) -> float:
    return fsum(values) / len(values)


def _slope(periods: Sequence[int], values: Sequence[float]) -> float:
    x_mean = _mean(periods)
    y_mean = _mean(values)
    denominator = fsum((period - x_mean) ** 2 for period in periods)
    if denominator == 0.0:
        raise ValueError("pre-periods must contain at least two distinct values")
    return (
        fsum(
            (period - x_mean) * (value - y_mean)
            for period, value in zip(periods, values, strict=True)
        )
        / denominator
    )


def estimate_difference_in_differences(
    observations: Sequence[PromotionPanelObservation],
    design: DifferenceInDifferencesDesign,
) -> DifferenceInDifferencesResult:
    """Estimate a gated DiD effect with a unit-cluster bootstrap.

    The panel must be balanced and contain at least four pre-treatment and two
    post-treatment periods. Pretrend and placebo thresholds must be declared
    before outcomes are inspected. These magnitude checks are diagnostics,
    not proof of the parallel-trends assumption.
    """
    if not design.experiment_id.strip():
        raise ValueError("experiment_id must be non-blank")
    if len(design.pre_periods) < 4:
        raise ValueError("at least four pre-treatment periods are required")
    if len(design.post_periods) < 2:
        raise ValueError("at least two post-treatment periods are required")
    if tuple(sorted(set(design.pre_periods))) != design.pre_periods:
        raise ValueError("pre_periods must be sorted and unique")
    if tuple(sorted(set(design.post_periods))) != design.post_periods:
        raise ValueError("post_periods must be sorted and unique")
    if set(design.pre_periods) & set(design.post_periods):
        raise ValueError("pre- and post-treatment periods must be disjoint")
    if design.pre_periods[-1] >= design.post_periods[0]:
        raise ValueError("all pre-treatment periods must precede post-treatment periods")
    for name, value in (
        ("max_pretrend_slope_difference", design.max_pretrend_slope_difference),
        ("max_placebo_effect", design.max_placebo_effect),
    ):
        if not isfinite(value) or value < 0.0:
            raise ValueError(f"{name} must be finite and non-negative")
    if type(design.min_units_per_arm) is not int or design.min_units_per_arm < 2:
        raise ValueError("min_units_per_arm must be an integer >= 2")
    if type(design.bootstrap_samples) is not int or design.bootstrap_samples < 100:
        raise ValueError("bootstrap_samples must be an integer >= 100")
    if type(design.analysis_seed) is not int or design.analysis_seed < 0:
        raise ValueError("analysis_seed must be a non-negative integer")
    if (
        not isfinite(design.min_common_support_fraction)
        or not 0.0 < design.min_common_support_fraction <= 1.0
    ):
        raise ValueError("min_common_support_fraction must be finite and in (0, 1]")
    if not observations:
        raise ValueError("at least one panel observation is required")

    periods = design.pre_periods + design.post_periods
    expected_periods = set(periods)
    unit_treatment: dict[str, bool] = {}
    panel: dict[str, dict[int, float]] = {}
    for row in observations:
        if not row.unit_id.strip():
            raise ValueError("unit_id must be non-blank")
        if type(row.period) is not int or row.period not in expected_periods:
            raise ValueError("observation period is outside the declared windows")
        if type(row.treated) is not bool:
            raise ValueError("treated must be boolean")
        outcome = float(row.outcome)
        if not isfinite(outcome):
            raise ValueError("outcomes must be finite and complete")
        if row.unit_id in unit_treatment and unit_treatment[row.unit_id] != row.treated:
            raise ValueError("treatment assignment must be constant within each unit")
        unit_treatment[row.unit_id] = row.treated
        unit_rows = panel.setdefault(row.unit_id, {})
        if row.period in unit_rows:
            raise ValueError("each unit must have exactly one observation per period")
        unit_rows[row.period] = outcome

    for unit_id, unit_rows in panel.items():
        if set(unit_rows) != expected_periods:
            raise ValueError(f"unit {unit_id!r} does not have a complete balanced panel")

    treatment_ids = [unit for unit, treated in unit_treatment.items() if treated]
    control_ids = [unit for unit, treated in unit_treatment.items() if not treated]
    diagnostics: list[str] = []
    if len(treatment_ids) < design.min_units_per_arm or len(control_ids) < design.min_units_per_arm:
        diagnostics.append("insufficient_independent_units_per_arm")
    if diagnostics:
        return DifferenceInDifferencesResult(
            design.experiment_id,
            "not_identified",
            None,
            None,
            len(treatment_ids),
            len(control_ids),
            None,
            None,
            tuple(diagnostics),
            design.bootstrap_samples,
            design.analysis_seed,
        )

    # Use only pre-treatment outcome levels as a transparent one-dimensional
    # support diagnostic. This is not a substitute for multivariate covariate
    # overlap or a matching model.
    treatment_baselines = [
        _mean([panel[unit][period] for period in design.pre_periods])
        for unit in treatment_ids
    ]
    control_baselines = [
        _mean([panel[unit][period] for period in design.pre_periods])
        for unit in control_ids
    ]
    common_lower = max(min(treatment_baselines), min(control_baselines))
    common_upper = min(max(treatment_baselines), max(control_baselines))
    if common_lower > common_upper:
        treatment_support_fraction = 0.0
        control_support_fraction = 0.0
    else:
        treatment_support_fraction = sum(
            common_lower <= value <= common_upper for value in treatment_baselines
        ) / len(treatment_baselines)
        control_support_fraction = sum(
            common_lower <= value <= common_upper for value in control_baselines
        ) / len(control_baselines)
    if (
        treatment_support_fraction < design.min_common_support_fraction
        or control_support_fraction < design.min_common_support_fraction
    ):
        diagnostics.append("common_support_below_predeclared_fraction")

    treatment_period_means = [
        _mean([panel[unit][period] for unit in treatment_ids]) for period in design.pre_periods
    ]
    control_period_means = [
        _mean([panel[unit][period] for unit in control_ids]) for period in design.pre_periods
    ]
    trend_difference = _slope(design.pre_periods, treatment_period_means) - _slope(
        design.pre_periods, control_period_means
    )

    split = len(design.pre_periods) // 2
    early_periods = design.pre_periods[:split]
    late_periods = design.pre_periods[split:]
    placebo_treatment = _mean(
        [
            _mean([panel[unit][period] for period in late_periods])
            - _mean([panel[unit][period] for period in early_periods])
            for unit in treatment_ids
        ]
    )
    placebo_control = _mean(
        [
            _mean([panel[unit][period] for period in late_periods])
            - _mean([panel[unit][period] for period in early_periods])
            for unit in control_ids
        ]
    )
    placebo_effect = placebo_treatment - placebo_control

    if abs(trend_difference) > design.max_pretrend_slope_difference:
        diagnostics.append("pretrend_slope_difference_exceeds_predeclared_tolerance")
    if abs(placebo_effect) > design.max_placebo_effect:
        diagnostics.append("pre_treatment_placebo_exceeds_predeclared_tolerance")
    if diagnostics:
        return DifferenceInDifferencesResult(
            design.experiment_id,
            "not_identified",
            None,
            None,
            len(treatment_ids),
            len(control_ids),
            trend_difference,
            placebo_effect,
            tuple(diagnostics),
            design.bootstrap_samples,
            design.analysis_seed,
            treatment_support_fraction,
            control_support_fraction,
        )

    def unit_change(unit_id: str) -> float:
        before = _mean([panel[unit_id][period] for period in design.pre_periods])
        after = _mean([panel[unit_id][period] for period in design.post_periods])
        return after - before

    treatment_changes = [unit_change(unit) for unit in treatment_ids]
    control_changes = [unit_change(unit) for unit in control_ids]
    estimate = _mean(treatment_changes) - _mean(control_changes)

    rng = random.Random(design.analysis_seed)
    bootstrap_estimates: list[float] = []
    for _ in range(design.bootstrap_samples):
        treatment_sample = rng.choices(treatment_changes, k=len(treatment_changes))
        control_sample = rng.choices(control_changes, k=len(control_changes))
        bootstrap_estimates.append(_mean(treatment_sample) - _mean(control_sample))
    bootstrap_estimates.sort()

    def percentile(probability: float) -> float:
        position = probability * (len(bootstrap_estimates) - 1)
        lower = int(position)
        upper = min(lower + 1, len(bootstrap_estimates) - 1)
        fraction = position - lower
        return bootstrap_estimates[lower] + fraction * (
            bootstrap_estimates[upper] - bootstrap_estimates[lower]
        )

    return DifferenceInDifferencesResult(
        design.experiment_id,
        "identified_under_declared_diagnostics",
        estimate,
        (percentile(0.025), percentile(0.975)),
        len(treatment_ids),
        len(control_ids),
        trend_difference,
        placebo_effect,
        (),
        design.bootstrap_samples,
        design.analysis_seed,
        treatment_support_fraction,
        control_support_fraction,
    )
