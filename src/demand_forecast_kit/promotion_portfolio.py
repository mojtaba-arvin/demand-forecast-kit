# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Separate promoted-SKU gross lift from category-level net outcomes."""

from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass
from math import fsum, isfinite


@dataclass(frozen=True, slots=True)
class PromotionPortfolioObservation:
    """One independent unit-period with SKU and category outcomes."""

    unit_id: str
    period: int
    treated: bool
    promoted_sku_units: float
    category_net_units: float
    available: bool
    stockout_censored: bool
    spillover_exposed: bool = False
    promoted_sku_revenue: float | None = None
    category_net_revenue: float | None = None
    promoted_sku_contribution_margin: float | None = None
    category_net_contribution_margin: float | None = None
    category_member_sku_ids: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class PromotionPortfolioDesign:
    """Frozen campaign category, SKU, windows, and resampling configuration."""

    experiment_id: str
    category_id: str
    promoted_sku_id: str
    category_member_sku_ids: tuple[str, ...]
    outcome_unit: str
    currency: str
    pre_periods: tuple[int, ...]
    post_periods: tuple[int, ...]
    min_units_per_arm: int = 10
    bootstrap_samples: int = 2000
    confidence_level: float = 0.95
    analysis_seed: int = 0


@dataclass(frozen=True, slots=True)
class PromotionPortfolioResult:
    """Separate DiD-style outcome summaries without asserting causal identification."""

    experiment_id: str
    status: str
    category_id: str
    promoted_sku_id: str
    outcome_unit: str
    treatment_units: int
    control_units: int
    promoted_sku_gross_lift: float | None
    promoted_sku_confidence_interval: tuple[float, float] | None
    category_net_lift: float | None
    category_net_confidence_interval: tuple[float, float] | None
    category_minus_promoted_sku_lift: float | None
    treatment_availability_fraction: float
    control_availability_fraction: float
    treatment_stockout_censoring_fraction: float
    control_stockout_censoring_fraction: float
    diagnostics: tuple[str, ...]
    category_member_sku_ids: tuple[str, ...] = ()
    currency: str = ""
    promoted_sku_gross_revenue_lift: float | None = None
    promoted_sku_revenue_confidence_interval: tuple[float, float] | None = None
    category_net_revenue_lift: float | None = None
    category_net_revenue_confidence_interval: tuple[float, float] | None = None
    promoted_sku_contribution_margin_lift: float | None = None
    promoted_sku_contribution_margin_confidence_interval: tuple[float, float] | None = None
    category_net_contribution_margin_lift: float | None = None
    category_net_contribution_margin_confidence_interval: tuple[float, float] | None = None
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


def estimate_promotion_portfolio_effects(
    observations: Sequence[PromotionPortfolioObservation],
    design: PromotionPortfolioDesign,
) -> PromotionPortfolioResult:
    """Report SKU gross and category net changes as distinct estimands.

    The caller must assign independent units at a level that contains expected
    interference. Any spillover-exposed control or stockout-censored/unavailable
    observation fails closed. Computed differences are not causal proof.
    """
    for name, value in (
        ("experiment_id", design.experiment_id),
        ("category_id", design.category_id),
        ("promoted_sku_id", design.promoted_sku_id),
        ("outcome_unit", design.outcome_unit),
        ("currency", design.currency),
    ):
        if not value.strip():
            raise ValueError(f"{name} must be non-blank")
    if (
        not design.category_member_sku_ids
        or any(
            not isinstance(sku_id, str) or not sku_id.strip()
            for sku_id in design.category_member_sku_ids
        )
        or len(set(design.category_member_sku_ids)) != len(design.category_member_sku_ids)
        or design.promoted_sku_id not in design.category_member_sku_ids
    ):
        raise ValueError(
            "category_member_sku_ids must be non-empty, unique, non-blank, and include "
            "the promoted SKU"
        )
    if tuple(sorted(design.category_member_sku_ids)) != design.category_member_sku_ids:
        raise ValueError("category_member_sku_ids must be sorted for a frozen membership boundary")
    if len(design.pre_periods) < 2:
        raise ValueError("at least two pre-treatment periods are required")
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
    if type(design.min_units_per_arm) is not int or design.min_units_per_arm < 2:
        raise ValueError("min_units_per_arm must be an integer >= 2")
    if type(design.bootstrap_samples) is not int or design.bootstrap_samples < 100:
        raise ValueError("bootstrap_samples must be an integer >= 100")
    if not isfinite(design.confidence_level) or not 0.0 < design.confidence_level < 1.0:
        raise ValueError("confidence_level must be finite and strictly between 0 and 1")
    if type(design.analysis_seed) is not int or design.analysis_seed < 0:
        raise ValueError("analysis_seed must be a non-negative integer")
    if not observations:
        raise ValueError("at least one portfolio observation is required")

    expected_periods = set(design.pre_periods + design.post_periods)
    assignments: dict[str, bool] = {}
    panel: dict[str, dict[int, PromotionPortfolioObservation]] = {}
    for row in observations:
        if not row.unit_id.strip():
            raise ValueError("unit_id must be non-blank")
        if type(row.period) is not int or row.period not in expected_periods:
            raise ValueError("observation period is outside the declared windows")
        if type(row.treated) is not bool:
            raise ValueError("treated must be boolean")
        if type(row.available) is not bool or type(row.stockout_censored) is not bool:
            raise ValueError("availability and stockout indicators must be boolean")
        if type(row.spillover_exposed) is not bool:
            raise ValueError("spillover_exposed must be boolean")
        if not _is_finite_number(row.promoted_sku_units) or not _is_finite_number(
            row.category_net_units
        ):
            raise ValueError("portfolio unit outcomes must be finite and complete")
        for value in (
            row.promoted_sku_revenue,
            row.category_net_revenue,
            row.promoted_sku_contribution_margin,
            row.category_net_contribution_margin,
        ):
            if value is not None and not _is_finite_number(value):
                raise ValueError("revenue and contribution-margin outcomes must be finite")
        if row.unit_id in assignments and assignments[row.unit_id] != row.treated:
            raise ValueError("treatment assignment must be constant within each unit")
        assignments[row.unit_id] = row.treated
        unit_rows = panel.setdefault(row.unit_id, {})
        if row.period in unit_rows:
            raise ValueError("each unit must have exactly one observation per period")
        unit_rows[row.period] = row

    if any(row.category_member_sku_ids != design.category_member_sku_ids for row in observations):
        raise ValueError("observation category membership must exactly match the frozen design")

    for unit_id, unit_rows in panel.items():
        if set(unit_rows) != expected_periods:
            raise ValueError(f"unit {unit_id!r} does not have a complete balanced panel")

    treatment_ids = [unit for unit, treated in assignments.items() if treated]
    control_ids = [unit for unit, treated in assignments.items() if not treated]
    if len(treatment_ids) < design.min_units_per_arm or len(control_ids) < design.min_units_per_arm:
        raise ValueError("insufficient independent units per arm")

    treatment_rows = [row for unit in treatment_ids for row in panel[unit].values()]
    control_rows = [row for unit in control_ids for row in panel[unit].values()]
    treatment_availability = sum(row.available for row in treatment_rows) / len(treatment_rows)
    control_availability = sum(row.available for row in control_rows) / len(control_rows)
    treatment_stockouts = sum(row.stockout_censored for row in treatment_rows) / len(treatment_rows)
    control_stockouts = sum(row.stockout_censored for row in control_rows) / len(control_rows)

    diagnostics: list[str] = []
    if any(row.spillover_exposed for row in control_rows):
        diagnostics.append("control_units_exposed_to_cross_unit_spillover")
    if any(not row.available for row in (*treatment_rows, *control_rows)):
        diagnostics.append("unavailable_outcomes_cannot_be_interpreted_as_demand")
    if any(row.stockout_censored for row in (*treatment_rows, *control_rows)):
        diagnostics.append("stockout_censored_outcomes_require_separate_bounds")
    monetary_fields = (
        "promoted_sku_revenue",
        "category_net_revenue",
        "promoted_sku_contribution_margin",
        "category_net_contribution_margin",
    )
    if any(
        getattr(row, field) is None
        for row in (*treatment_rows, *control_rows)
        for field in monetary_fields
    ):
        diagnostics.append("revenue_or_contribution_margin_outcomes_missing")
    if diagnostics:
        return PromotionPortfolioResult(
            design.experiment_id,
            "not_identified",
            design.category_id,
            design.promoted_sku_id,
            design.outcome_unit,
            len(treatment_ids),
            len(control_ids),
            None,
            None,
            None,
            None,
            None,
            treatment_availability,
            control_availability,
            treatment_stockouts,
            control_stockouts,
            tuple(diagnostics),
            category_member_sku_ids=design.category_member_sku_ids,
            currency=design.currency,
        )

    def unit_change(unit_id: str, outcome_name: str) -> float:
        unit_rows = panel[unit_id]
        before = _mean(
            [float(getattr(unit_rows[period], outcome_name)) for period in design.pre_periods]
        )
        after = _mean(
            [float(getattr(unit_rows[period], outcome_name)) for period in design.post_periods]
        )
        return after - before

    treatment_sku_changes = [unit_change(unit, "promoted_sku_units") for unit in treatment_ids]
    control_sku_changes = [unit_change(unit, "promoted_sku_units") for unit in control_ids]
    treatment_category_changes = [unit_change(unit, "category_net_units") for unit in treatment_ids]
    control_category_changes = [unit_change(unit, "category_net_units") for unit in control_ids]
    outcome_fields = (
        "promoted_sku_revenue",
        "category_net_revenue",
        "promoted_sku_contribution_margin",
        "category_net_contribution_margin",
    )
    treatment_monetary_changes = {
        field: [unit_change(unit, field) for unit in treatment_ids] for field in outcome_fields
    }
    control_monetary_changes = {
        field: [unit_change(unit, field) for unit in control_ids] for field in outcome_fields
    }
    sku_effect = _mean(treatment_sku_changes) - _mean(control_sku_changes)
    category_effect = _mean(treatment_category_changes) - _mean(control_category_changes)
    monetary_effects = {
        field: _mean(treatment_monetary_changes[field]) - _mean(control_monetary_changes[field])
        for field in outcome_fields
    }

    rng = random.Random(design.analysis_seed)
    sku_bootstrap: list[float] = []
    category_bootstrap: list[float] = []
    monetary_bootstrap: dict[str, list[float]] = {field: [] for field in outcome_fields}
    for _ in range(design.bootstrap_samples):
        treatment_indices = rng.choices(range(len(treatment_ids)), k=len(treatment_ids))
        control_indices = rng.choices(range(len(control_ids)), k=len(control_ids))
        sku_bootstrap.append(
            _mean([treatment_sku_changes[index] for index in treatment_indices])
            - _mean([control_sku_changes[index] for index in control_indices])
        )
        category_bootstrap.append(
            _mean([treatment_category_changes[index] for index in treatment_indices])
            - _mean([control_category_changes[index] for index in control_indices])
        )
        for field in outcome_fields:
            monetary_bootstrap[field].append(
                _mean(
                    [treatment_monetary_changes[field][index] for index in treatment_indices]
                )
                - _mean(
                    [control_monetary_changes[field][index] for index in control_indices]
                )
            )
    sku_bootstrap.sort()
    category_bootstrap.sort()
    alpha = 1.0 - design.confidence_level
    sku_interval = (
        _percentile(sku_bootstrap, alpha / 2.0),
        _percentile(sku_bootstrap, 1.0 - alpha / 2.0),
    )
    category_interval = (
        _percentile(category_bootstrap, alpha / 2.0),
        _percentile(category_bootstrap, 1.0 - alpha / 2.0),
    )
    monetary_intervals: dict[str, tuple[float, float]] = {}
    for field, values in monetary_bootstrap.items():
        values.sort()
        monetary_intervals[field] = (
            _percentile(values, alpha / 2.0),
            _percentile(values, 1.0 - alpha / 2.0),
        )

    return PromotionPortfolioResult(
        design.experiment_id,
        "computed_under_declared_diagnostics",
        design.category_id,
        design.promoted_sku_id,
        design.outcome_unit,
        len(treatment_ids),
        len(control_ids),
        sku_effect,
        sku_interval,
        category_effect,
        category_interval,
        category_effect - sku_effect,
        treatment_availability,
        control_availability,
        treatment_stockouts,
        control_stockouts,
        (),
        category_member_sku_ids=design.category_member_sku_ids,
        currency=design.currency,
        promoted_sku_gross_revenue_lift=monetary_effects["promoted_sku_revenue"],
        promoted_sku_revenue_confidence_interval=monetary_intervals["promoted_sku_revenue"],
        category_net_revenue_lift=monetary_effects["category_net_revenue"],
        category_net_revenue_confidence_interval=monetary_intervals["category_net_revenue"],
        promoted_sku_contribution_margin_lift=monetary_effects["promoted_sku_contribution_margin"],
        promoted_sku_contribution_margin_confidence_interval=monetary_intervals[
            "promoted_sku_contribution_margin"
        ],
        category_net_contribution_margin_lift=monetary_effects[
            "category_net_contribution_margin"
        ],
        category_net_contribution_margin_confidence_interval=monetary_intervals[
            "category_net_contribution_margin"
        ],
    )
