# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Deterministic propensity-score matching diagnostics without causal claims."""

from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass
from math import fsum, isfinite, sqrt


@dataclass(frozen=True, slots=True)
class PromotionMatchingUnit:
    """One independent unit with pre-treatment covariates and a supplied score."""

    unit_id: str
    treated: bool
    propensity_score: float
    covariates: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class PromotionMatchingDesign:
    """Predeclared matching choices; the caller owns score-model provenance."""

    experiment_id: str
    propensity_score_model: str
    covariate_names: tuple[str, ...]
    caliper: float
    treatment_start_period: int
    covariate_lookback_periods: tuple[int, ...]
    missingness_policy: str
    cohort_selection_basis: str
    predeclared_before_outcome_review: bool
    with_replacement: bool = False
    tie_break_seed: int = 0
    min_common_support_fraction: float = 0.8
    max_abs_standardized_mean_difference: float = 0.1
    min_matched_units_per_arm: int = 2
    min_control_effective_sample_size: float = 2.0
    estimand: str = "ATT"


@dataclass(frozen=True, slots=True)
class PropensityScoreDistribution:
    """Observed score range for one assignment arm."""

    count: int
    minimum: float
    maximum: float
    mean: float


@dataclass(frozen=True, slots=True)
class PromotionMatch:
    """One treated unit and its selected control unit."""

    treated_unit_id: str
    control_unit_id: str
    score_distance: float


@dataclass(frozen=True, slots=True)
class PromotionMatchingResult:
    """Matched design diagnostics; matching alone never emits a causal estimate."""

    experiment_id: str
    status: str
    estimand: str
    propensity_score_model: str
    treatment_start_period: int
    covariate_lookback_periods: tuple[int, ...]
    missingness_policy: str
    cohort_selection_basis: str
    predeclared_before_outcome_review: bool
    treatment_units: int
    control_units: int
    matched_treatment_units: int
    matched_control_assignments: int
    unmatched_treatment_units: int
    unmatched_control_units: int
    support_excluded_treatment_units: int
    support_excluded_control_units: int
    control_effective_sample_size: float
    caliper: float
    with_replacement: bool
    tie_break_seed: int
    min_common_support_fraction: float
    max_abs_standardized_mean_difference: float
    treatment_score_distribution: PropensityScoreDistribution
    control_score_distribution: PropensityScoreDistribution
    standardized_mean_differences_before: tuple[tuple[str, float | None], ...]
    standardized_mean_differences_after: tuple[tuple[str, float | None], ...]
    matches: tuple[PromotionMatch, ...]
    diagnostics: tuple[str, ...]
    causal_estimate: None = None


def _is_finite_number(value: object) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and isfinite(float(value))
    )


def _mean(values: Sequence[float]) -> float:
    return fsum(values) / len(values)


def _sample_variance(values: Sequence[float]) -> float:
    if len(values) < 2:
        return 0.0
    average = _mean(values)
    return fsum((value - average) ** 2 for value in values) / (len(values) - 1)


def _score_distribution(values: Sequence[float]) -> PropensityScoreDistribution:
    return PropensityScoreDistribution(
        count=len(values),
        minimum=min(values),
        maximum=max(values),
        mean=_mean(values),
    )


def _standardized_mean_differences(
    treated: Sequence[PromotionMatchingUnit],
    controls: Sequence[PromotionMatchingUnit],
    covariate_names: Sequence[str],
) -> tuple[tuple[str, float | None], ...]:
    results: list[tuple[str, float | None]] = []
    for index, name in enumerate(covariate_names):
        treated_values = [unit.covariates[index] for unit in treated]
        control_values = [unit.covariates[index] for unit in controls]
        treated_mean = _mean(treated_values)
        control_mean = _mean(control_values)
        pooled_sd = sqrt(
            (_sample_variance(treated_values) + _sample_variance(control_values)) / 2.0
        )
        if pooled_sd == 0.0:
            difference = treated_mean - control_mean
            results.append((name, 0.0 if difference == 0.0 else None))
        else:
            results.append((name, (treated_mean - control_mean) / pooled_sd))
    return tuple(results)


def _effective_sample_size(weights: Sequence[int]) -> float:
    total = sum(weights)
    squared = sum(weight * weight for weight in weights)
    return 0.0 if squared == 0 else total * total / squared


def match_promotion_controls(
    units: Sequence[PromotionMatchingUnit],
    design: PromotionMatchingDesign,
) -> PromotionMatchingResult:
    """Match treated units to nearest controls on caller-supplied propensity scores.

    The propensity score must be estimated from pre-treatment covariates only.
    This function validates its range and records the model label, but cannot
    independently audit the score model or prove conditional exchangeability.
    Matching is a design aid and never returns a causal effect.
    """
    if not design.experiment_id.strip():
        raise ValueError("experiment_id must be non-blank")
    if not design.propensity_score_model.strip():
        raise ValueError("propensity_score_model must be non-blank")
    if design.estimand != "ATT":
        raise ValueError("only the ATT matching design is currently supported")
    if type(design.treatment_start_period) is not int:
        raise ValueError("treatment_start_period must be an integer")
    if not design.covariate_lookback_periods or any(
        type(period) is not int for period in design.covariate_lookback_periods
    ):
        raise ValueError("covariate lookback periods must be non-empty integers")
    if tuple(sorted(set(design.covariate_lookback_periods))) != (
        design.covariate_lookback_periods
    ):
        raise ValueError("covariate lookback periods must be sorted and unique")
    if design.covariate_lookback_periods[-1] >= design.treatment_start_period:
        raise ValueError("covariate lookback periods must end before treatment starts")
    if design.missingness_policy != "complete_case":
        raise ValueError("only complete_case missingness handling is supported")
    if design.cohort_selection_basis != "pre_treatment":
        raise ValueError("cohort selection must use pre-treatment information only")
    if type(design.predeclared_before_outcome_review) is not bool:
        raise ValueError("predeclared_before_outcome_review must be boolean")
    if not design.predeclared_before_outcome_review:
        raise ValueError("matching design must be frozen before outcome review")
    if not design.covariate_names or any(
        not name.strip() for name in design.covariate_names
    ):
        raise ValueError("at least one non-blank pre-treatment covariate is required")
    if len(set(design.covariate_names)) != len(design.covariate_names):
        raise ValueError("covariate_names must be unique")
    if not _is_finite_number(design.caliper) or design.caliper <= 0.0:
        raise ValueError("caliper must be finite and positive")
    if (
        not _is_finite_number(design.min_common_support_fraction)
        or not 0.0 < design.min_common_support_fraction <= 1.0
    ):
        raise ValueError("min_common_support_fraction must be finite and in (0, 1]")
    if (
        not _is_finite_number(design.max_abs_standardized_mean_difference)
        or design.max_abs_standardized_mean_difference <= 0.0
    ):
        raise ValueError(
            "max_abs_standardized_mean_difference must be finite and positive"
        )
    if (
        type(design.min_matched_units_per_arm) is not int
        or design.min_matched_units_per_arm < 1
    ):
        raise ValueError("min_matched_units_per_arm must be an integer >= 1")
    if (
        not _is_finite_number(design.min_control_effective_sample_size)
        or design.min_control_effective_sample_size <= 0.0
    ):
        raise ValueError(
            "min_control_effective_sample_size must be finite and positive"
        )
    if type(design.tie_break_seed) is not int or design.tie_break_seed < 0:
        raise ValueError("tie_break_seed must be a non-negative integer")
    if type(design.with_replacement) is not bool:
        raise ValueError("with_replacement must be boolean")
    if not units:
        raise ValueError("at least one matching unit is required")

    seen: set[str] = set()
    treated: list[PromotionMatchingUnit] = []
    controls: list[PromotionMatchingUnit] = []
    for unit in units:
        if not unit.unit_id.strip() or unit.unit_id in seen:
            raise ValueError("unit IDs must be non-blank and unique")
        seen.add(unit.unit_id)
        if type(unit.treated) is not bool:
            raise ValueError("treated must be boolean")
        if (
            not _is_finite_number(unit.propensity_score)
            or not 0.0 <= unit.propensity_score <= 1.0
        ):
            raise ValueError("propensity scores must be finite and in [0, 1]")
        if len(unit.covariates) != len(design.covariate_names):
            raise ValueError(
                "every unit must provide every declared pre-treatment covariate"
            )
        if any(not _is_finite_number(value) for value in unit.covariates):
            raise ValueError("pre-treatment covariates must be finite and complete")
        (treated if unit.treated else controls).append(unit)

    if len(treated) < 2 or len(controls) < 2:
        raise ValueError("at least two independent units per arm are required")

    treated_scores = [unit.propensity_score for unit in treated]
    control_scores = [unit.propensity_score for unit in controls]
    common_lower = max(min(treated_scores), min(control_scores))
    common_upper = min(max(treated_scores), max(control_scores))
    if common_lower > common_upper:
        treated_support_fraction = 0.0
        control_support_fraction = 0.0
    else:
        treated_support_fraction = sum(
            common_lower <= score <= common_upper for score in treated_scores
        ) / len(treated_scores)
        control_support_fraction = sum(
            common_lower <= score <= common_upper for score in control_scores
        ) / len(control_scores)

    support_treated = (
        [
            unit
            for unit in treated
            if common_lower <= unit.propensity_score <= common_upper
        ]
        if common_lower <= common_upper
        else []
    )
    support_controls = (
        [
            unit
            for unit in controls
            if common_lower <= unit.propensity_score <= common_upper
        ]
        if common_lower <= common_upper
        else []
    )
    diagnostics: list[str] = []
    if (
        treated_support_fraction < design.min_common_support_fraction
        or control_support_fraction < design.min_common_support_fraction
    ):
        diagnostics.append("common_support_below_predeclared_fraction")

    before = _standardized_mean_differences(treated, controls, design.covariate_names)
    rng = random.Random(design.tie_break_seed)
    available_controls = list(support_controls)
    rng.shuffle(available_controls)
    matches: list[PromotionMatch] = []
    matched_treated: list[PromotionMatchingUnit] = []
    matched_controls: list[PromotionMatchingUnit] = []
    control_use_counts: dict[str, int] = {}

    for treated_unit in sorted(support_treated, key=lambda unit: unit.unit_id):
        candidates = (
            available_controls
            if design.with_replacement
            else [
                unit
                for unit in available_controls
                if control_use_counts.get(unit.unit_id, 0) == 0
            ]
        )
        if not candidates:
            continue
        nearest = min(
            candidates,
            key=lambda unit: abs(unit.propensity_score - treated_unit.propensity_score),
        )
        distance = abs(nearest.propensity_score - treated_unit.propensity_score)
        if distance > design.caliper:
            continue
        matches.append(PromotionMatch(treated_unit.unit_id, nearest.unit_id, distance))
        matched_treated.append(treated_unit)
        matched_controls.append(nearest)
        control_use_counts[nearest.unit_id] = (
            control_use_counts.get(nearest.unit_id, 0) + 1
        )

    after = (
        _standardized_mean_differences(
            matched_treated, matched_controls, design.covariate_names
        )
        if matched_treated
        else tuple((name, None) for name in design.covariate_names)
    )
    effective_size = _effective_sample_size(tuple(control_use_counts.values()))
    if len(matched_treated) < design.min_matched_units_per_arm:
        diagnostics.append("insufficient_matched_units")
    if effective_size < design.min_control_effective_sample_size:
        diagnostics.append("control_effective_sample_size_below_threshold")
    if any(
        value is None or abs(value) > design.max_abs_standardized_mean_difference
        for _, value in after
    ):
        diagnostics.append("post_match_covariate_imbalance_exceeds_threshold")

    return PromotionMatchingResult(
        experiment_id=design.experiment_id,
        status="matched_design" if not diagnostics else "not_matched",
        estimand=design.estimand,
        propensity_score_model=design.propensity_score_model,
        treatment_start_period=design.treatment_start_period,
        covariate_lookback_periods=design.covariate_lookback_periods,
        missingness_policy=design.missingness_policy,
        cohort_selection_basis=design.cohort_selection_basis,
        predeclared_before_outcome_review=design.predeclared_before_outcome_review,
        treatment_units=len(treated),
        control_units=len(controls),
        matched_treatment_units=len(matched_treated),
        matched_control_assignments=len(matched_controls),
        unmatched_treatment_units=len(treated) - len(matched_treated),
        unmatched_control_units=len(controls) - len(control_use_counts),
        support_excluded_treatment_units=len(treated) - len(support_treated),
        support_excluded_control_units=len(controls) - len(support_controls),
        control_effective_sample_size=effective_size,
        caliper=design.caliper,
        with_replacement=design.with_replacement,
        tie_break_seed=design.tie_break_seed,
        min_common_support_fraction=design.min_common_support_fraction,
        max_abs_standardized_mean_difference=(
            design.max_abs_standardized_mean_difference
        ),
        treatment_score_distribution=_score_distribution(treated_scores),
        control_score_distribution=_score_distribution(control_scores),
        standardized_mean_differences_before=before,
        standardized_mean_differences_after=after,
        matches=tuple(matches),
        diagnostics=tuple(diagnostics),
    )
