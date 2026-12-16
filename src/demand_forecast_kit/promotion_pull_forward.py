# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Measure promotion-window lift separately from post-campaign reversal."""

from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass
from math import fsum, isfinite


@dataclass(frozen=True, slots=True)
class PromotionPullForwardObservation:
    """One independent unit-period outcome and its availability diagnostics."""

    unit_id: str
    period: int
    treated: bool
    outcome: float
    available: bool
    stockout_censored: bool
    spillover_exposed: bool = False
    concurrent_campaign: bool = False


@dataclass(frozen=True, slots=True)
class PromotionPullForwardDesign:
    """Frozen pre/campaign/washout windows and uncertainty configuration."""

    experiment_id: str
    outcome_name: str
    outcome_unit: str
    replenishment_cycle_rationale: str
    pre_periods: tuple[int, ...]
    campaign_periods: tuple[int, ...]
    washout_periods: tuple[int, ...]
    min_units_per_arm: int = 10
    min_washout_periods: int = 2
    bootstrap_samples: int = 2000
    confidence_level: float = 0.95
    analysis_seed: int = 0


@dataclass(frozen=True, slots=True)
class PromotionPullForwardResult:
    """Campaign lift, washout reversal, and cumulative effect as separate outputs."""

    experiment_id: str
    status: str
    outcome_name: str
    outcome_unit: str
    treatment_units: int
    control_units: int
    campaign_window_effect: float | None
    campaign_confidence_interval: tuple[float, float] | None
    washout_reversal_effect: float | None
    washout_confidence_interval: tuple[float, float] | None
    cumulative_net_effect: float | None
    cumulative_confidence_interval: tuple[float, float] | None
    treatment_availability_fraction: float
    control_availability_fraction: float
    treatment_stockout_censoring_fraction: float
    control_stockout_censoring_fraction: float
    treatment_concurrent_campaign_fraction: float
    control_concurrent_campaign_fraction: float
    diagnostics: tuple[str, ...]
    replenishment_cycle_rationale: str = ""
    causal_claim_authorized: bool = False


def _is_finite_number(value: object) -> bool:
    return (
        isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(float(value))
    )


def _mean(values: Sequence[float]) -> float:
    return fsum(values) / len(values)


def _percentile(values: Sequence[float], probability: float) -> float:
    position = probability * (len(values) - 1)
    lower = int(position)
    upper = min(lower + 1, len(values) - 1)
    fraction = position - lower
    return values[lower] + fraction * (values[upper] - values[lower])


def estimate_promotion_pull_forward(
    observations: Sequence[PromotionPullForwardObservation],
    design: PromotionPullForwardDesign,
) -> PromotionPullForwardResult:
    """Separate immediate campaign response from washout and cumulative effects.

    The cumulative measure sums campaign and washout outcomes relative to the
    unit's pre-period mean. It is descriptive under the declared comparison
    design and does not prove that the control group identifies the counterfactual.
    """
    for name, value in (
        ("experiment_id", design.experiment_id),
        ("outcome_name", design.outcome_name),
        ("outcome_unit", design.outcome_unit),
        ("replenishment_cycle_rationale", design.replenishment_cycle_rationale),
    ):
        if not value.strip():
            raise ValueError(f"{name} must be non-blank")
    if len(design.pre_periods) < 2:
        raise ValueError("at least two pre-treatment periods are required")
    if not design.campaign_periods:
        raise ValueError("at least one campaign period is required")
    if tuple(sorted(set(design.pre_periods))) != design.pre_periods:
        raise ValueError("pre_periods must be sorted and unique")
    if tuple(sorted(set(design.campaign_periods))) != design.campaign_periods:
        raise ValueError("campaign_periods must be sorted and unique")
    if tuple(sorted(set(design.washout_periods))) != design.washout_periods:
        raise ValueError("washout_periods must be sorted and unique")
    all_windows = (
        set(design.pre_periods) | set(design.campaign_periods) | set(design.washout_periods)
    )
    if len(all_windows) != len(design.pre_periods) + len(design.campaign_periods) + len(
        design.washout_periods
    ):
        raise ValueError("pre, campaign, and washout periods must be disjoint")
    if design.pre_periods[-1] >= design.campaign_periods[0]:
        raise ValueError("pre-treatment periods must precede the campaign window")
    if design.washout_periods and (design.campaign_periods[-1] >= design.washout_periods[0]):
        raise ValueError("washout periods must follow the campaign window")
    if type(design.min_units_per_arm) is not int or design.min_units_per_arm < 2:
        raise ValueError("min_units_per_arm must be an integer >= 2")
    if type(design.min_washout_periods) is not int or design.min_washout_periods < 1:
        raise ValueError("min_washout_periods must be an integer >= 1")
    if type(design.bootstrap_samples) is not int or design.bootstrap_samples < 100:
        raise ValueError("bootstrap_samples must be an integer >= 100")
    if not isfinite(design.confidence_level) or not 0.0 < design.confidence_level < 1.0:
        raise ValueError("confidence_level must be finite and strictly between 0 and 1")
    if type(design.analysis_seed) is not int or design.analysis_seed < 0:
        raise ValueError("analysis_seed must be a non-negative integer")
    if not observations:
        raise ValueError("at least one pull-forward observation is required")

    expected_periods = set(design.pre_periods + design.campaign_periods + design.washout_periods)
    assignments: dict[str, bool] = {}
    panel: dict[str, dict[int, PromotionPullForwardObservation]] = {}
    for row in observations:
        if not row.unit_id.strip():
            raise ValueError("unit_id must be non-blank")
        if type(row.period) is not int or row.period not in expected_periods:
            raise ValueError("observation period is outside the declared windows")
        if type(row.treated) is not bool:
            raise ValueError("treated must be boolean")
        if (
            type(row.available) is not bool
            or type(row.stockout_censored) is not bool
            or type(row.spillover_exposed) is not bool
            or type(row.concurrent_campaign) is not bool
        ):
            raise ValueError(
                "availability, censoring, spillover, and campaign flags must be boolean"
            )
        if not _is_finite_number(row.outcome):
            raise ValueError("outcomes must be finite and complete")
        if row.unit_id in assignments and assignments[row.unit_id] != row.treated:
            raise ValueError("treatment assignment must be constant within each unit")
        assignments[row.unit_id] = row.treated
        unit_rows = panel.setdefault(row.unit_id, {})
        if row.period in unit_rows:
            raise ValueError("each unit must have exactly one observation per period")
        unit_rows[row.period] = row

    for unit_id, unit_rows in panel.items():
        if set(unit_rows) != expected_periods:
            raise ValueError(f"unit {unit_id!r} does not have a complete balanced panel")

    treatment_ids = [unit for unit, treated in assignments.items() if treated]
    control_ids = [unit for unit, treated in assignments.items() if not treated]
    if len(treatment_ids) < design.min_units_per_arm or len(control_ids) < design.min_units_per_arm:
        raise ValueError("insufficient independent units per arm")

    treatment_rows = [row for unit in treatment_ids for row in panel[unit].values()]
    control_rows = [row for unit in control_ids for row in panel[unit].values()]

    def fraction(values: Sequence[bool]) -> float:
        return sum(values) / len(values)

    treatment_availability = fraction([row.available for row in treatment_rows])
    control_availability = fraction([row.available for row in control_rows])
    treatment_stockouts = fraction([row.stockout_censored for row in treatment_rows])
    control_stockouts = fraction([row.stockout_censored for row in control_rows])
    treatment_concurrent = fraction([row.concurrent_campaign for row in treatment_rows])
    control_concurrent = fraction([row.concurrent_campaign for row in control_rows])

    diagnostics: list[str] = []
    if any(row.spillover_exposed for row in control_rows):
        diagnostics.append("control_units_exposed_to_cross_unit_spillover")
    if any(not row.available for row in (*treatment_rows, *control_rows)):
        diagnostics.append("unavailable_outcomes_cannot_be_interpreted_as_demand")
    if any(row.stockout_censored for row in (*treatment_rows, *control_rows)):
        diagnostics.append("stockout_censored_outcomes_require_separate_bounds")
    if any(row.concurrent_campaign for row in (*treatment_rows, *control_rows)):
        diagnostics.append("concurrent_campaign_contamination")
    if diagnostics:
        return PromotionPullForwardResult(
            design.experiment_id,
            "not_identified",
            design.outcome_name,
            design.outcome_unit,
            len(treatment_ids),
            len(control_ids),
            None,
            None,
            None,
            None,
            None,
            None,
            treatment_availability,
            control_availability,
            treatment_stockouts,
            control_stockouts,
            treatment_concurrent,
            control_concurrent,
            tuple(diagnostics),
            replenishment_cycle_rationale=design.replenishment_cycle_rationale,
        )

    if len(design.washout_periods) < design.min_washout_periods:
        return PromotionPullForwardResult(
            design.experiment_id,
            "incomplete_horizon",
            design.outcome_name,
            design.outcome_unit,
            len(treatment_ids),
            len(control_ids),
            None,
            None,
            None,
            None,
            None,
            None,
            treatment_availability,
            control_availability,
            treatment_stockouts,
            control_stockouts,
            treatment_concurrent,
            control_concurrent,
            ("insufficient_predeclared_washout_history",),
            replenishment_cycle_rationale=design.replenishment_cycle_rationale,
        )

    def unit_window_change(unit_id: str, periods: Sequence[int]) -> float:
        unit_rows = panel[unit_id]
        baseline = _mean([unit_rows[period].outcome for period in design.pre_periods])
        return _mean([unit_rows[period].outcome for period in periods]) - baseline

    def unit_cumulative_change(unit_id: str) -> float:
        unit_rows = panel[unit_id]
        baseline = _mean([unit_rows[period].outcome for period in design.pre_periods])
        post_periods = design.campaign_periods + design.washout_periods
        post_total = fsum(unit_rows[period].outcome for period in post_periods)
        return post_total - baseline * len(post_periods)

    treatment_campaign = [
        unit_window_change(unit, design.campaign_periods) for unit in treatment_ids
    ]
    control_campaign = [unit_window_change(unit, design.campaign_periods) for unit in control_ids]
    treatment_washout = [unit_window_change(unit, design.washout_periods) for unit in treatment_ids]
    control_washout = [unit_window_change(unit, design.washout_periods) for unit in control_ids]
    treatment_cumulative = [unit_cumulative_change(unit) for unit in treatment_ids]
    control_cumulative = [unit_cumulative_change(unit) for unit in control_ids]

    campaign_effect = _mean(treatment_campaign) - _mean(control_campaign)
    washout_effect = _mean(treatment_washout) - _mean(control_washout)
    cumulative_effect = _mean(treatment_cumulative) - _mean(control_cumulative)

    rng = random.Random(design.analysis_seed)
    campaign_bootstrap: list[float] = []
    washout_bootstrap: list[float] = []
    cumulative_bootstrap: list[float] = []
    for _ in range(design.bootstrap_samples):
        treatment_indices = rng.choices(range(len(treatment_ids)), k=len(treatment_ids))
        control_indices = rng.choices(range(len(control_ids)), k=len(control_ids))
        campaign_bootstrap.append(
            _mean([treatment_campaign[index] for index in treatment_indices])
            - _mean([control_campaign[index] for index in control_indices])
        )
        washout_bootstrap.append(
            _mean([treatment_washout[index] for index in treatment_indices])
            - _mean([control_washout[index] for index in control_indices])
        )
        cumulative_bootstrap.append(
            _mean([treatment_cumulative[index] for index in treatment_indices])
            - _mean([control_cumulative[index] for index in control_indices])
        )

    alpha = 1.0 - design.confidence_level

    def interval(values: list[float]) -> tuple[float, float]:
        values.sort()
        return (
            _percentile(values, alpha / 2.0),
            _percentile(values, 1.0 - alpha / 2.0),
        )

    return PromotionPullForwardResult(
        design.experiment_id,
        "computed_under_declared_diagnostics",
        design.outcome_name,
        design.outcome_unit,
        len(treatment_ids),
        len(control_ids),
        campaign_effect,
        interval(campaign_bootstrap),
        washout_effect,
        interval(washout_bootstrap),
        cumulative_effect,
        interval(cumulative_bootstrap),
        treatment_availability,
        control_availability,
        treatment_stockouts,
        control_stockouts,
        treatment_concurrent,
        control_concurrent,
        (),
        replenishment_cycle_rationale=design.replenishment_cycle_rationale,
    )
