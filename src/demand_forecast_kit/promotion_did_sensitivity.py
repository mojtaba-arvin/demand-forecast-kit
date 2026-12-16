# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Predeclared DiD window/cohort sensitivity without best-of-grid estimates."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from math import isfinite

from demand_forecast_kit.quasi_experimental_promotion import (
    DifferenceInDifferencesDesign,
    PromotionPanelObservation,
    estimate_difference_in_differences,
)


@dataclass(frozen=True, slots=True)
class PromotionDiDSensitivitySpecification:
    """One frozen time-window and comparison-cohort alternative."""

    specification_id: str
    cohort_definition: str
    treated_unit_ids: tuple[str, ...]
    control_unit_ids: tuple[str, ...]
    pre_periods: tuple[int, ...]
    post_periods: tuple[int, ...]
    cohort_selection_basis: str = "pre_treatment"


@dataclass(frozen=True, slots=True)
class PromotionDiDSensitivityDesign:
    """A complete, predeclared grid and its stability rule."""

    experiment_id: str
    outcome_name: str
    outcome_unit: str
    primary_specification_id: str
    specifications: tuple[PromotionDiDSensitivitySpecification, ...]
    max_absolute_effect_deviation: float
    min_valid_specification_fraction: float
    max_pretrend_slope_difference: float
    max_placebo_effect: float
    min_units_per_arm: int = 10
    bootstrap_samples: int = 2000
    analysis_seed: int = 0
    min_common_support_fraction: float = 0.8
    require_same_effect_direction: bool = True
    predeclared_before_outcome_review: bool = True


@dataclass(frozen=True, slots=True)
class PromotionDiDSensitivitySpecificationResult:
    """Result for one declared specification, including every failure."""

    specification_id: str
    cohort_definition: str
    cohort_selection_basis: str
    treatment_units: int
    control_units: int
    status: str
    estimate: float | None
    confidence_interval: tuple[float, float] | None
    pretrend_slope_difference: float | None
    placebo_effect: float | None
    common_support_treatment_fraction: float | None
    common_support_control_fraction: float | None
    diagnostics: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class PromotionDiDSensitivityResult:
    """Sensitivity verdict; no pooled or best-of-grid estimate is produced."""

    experiment_id: str
    outcome_name: str
    outcome_unit: str
    status: str
    primary_specification_id: str
    primary_estimate: float | None
    primary_confidence_interval: tuple[float, float] | None
    attempted_specifications: int
    valid_specifications: int
    valid_specification_fraction: float
    max_absolute_effect_deviation: float
    min_valid_specification_fraction: float
    require_same_effect_direction: bool
    stable_effect: bool
    specifications: tuple[PromotionDiDSensitivitySpecificationResult, ...]
    diagnostics: tuple[str, ...]


def _is_finite_number(value: object) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and isfinite(float(value))
    )


def _effect_direction(value: float) -> int:
    return 1 if value > 0.0 else -1 if value < 0.0 else 0


def _validate_design(design: PromotionDiDSensitivityDesign) -> None:
    for name, value in (
        ("experiment_id", design.experiment_id),
        ("outcome_name", design.outcome_name),
        ("outcome_unit", design.outcome_unit),
        ("primary_specification_id", design.primary_specification_id),
    ):
        if not value.strip():
            raise ValueError(f"{name} must be non-blank")
    if type(design.predeclared_before_outcome_review) is not bool:
        raise ValueError("predeclared_before_outcome_review must be boolean")
    if not design.predeclared_before_outcome_review:
        raise ValueError(
            "freeze sensitivity grid and rule before outcome review"
        )
    if type(design.require_same_effect_direction) is not bool:
        raise ValueError("require_same_effect_direction must be boolean")
    if len(design.specifications) < 2:
        raise ValueError("at least two predeclared specifications are required")
    specification_ids = [spec.specification_id for spec in design.specifications]
    if any(not value.strip() for value in specification_ids):
        raise ValueError("specification IDs must be non-blank")
    if len(set(specification_ids)) != len(specification_ids):
        raise ValueError("specification IDs must be unique")
    if design.primary_specification_id not in set(specification_ids):
        raise ValueError(
            "primary_specification_id must identify a declared specification"
        )
    if (
        not _is_finite_number(design.max_absolute_effect_deviation)
        or design.max_absolute_effect_deviation < 0.0
    ):
        raise ValueError(
            "max_absolute_effect_deviation must be finite and non-negative"
        )
    if (
        not _is_finite_number(design.min_valid_specification_fraction)
        or not 0.0 < design.min_valid_specification_fraction <= 1.0
    ):
        raise ValueError(
            "min_valid_specification_fraction must be finite and in (0, 1]"
        )
    for name, value in (
        ("max_pretrend_slope_difference", design.max_pretrend_slope_difference),
        ("max_placebo_effect", design.max_placebo_effect),
    ):
        if not _is_finite_number(value) or value < 0.0:
            raise ValueError(f"{name} must be finite and non-negative")
    if type(design.min_units_per_arm) is not int or design.min_units_per_arm < 10:
        raise ValueError("min_units_per_arm must be an integer >= 10")
    if type(design.bootstrap_samples) is not int or design.bootstrap_samples < 100:
        raise ValueError("bootstrap_samples must be an integer >= 100")
    if type(design.analysis_seed) is not int or design.analysis_seed < 0:
        raise ValueError("analysis_seed must be a non-negative integer")
    if (
        not _is_finite_number(design.min_common_support_fraction)
        or not 0.0 < design.min_common_support_fraction <= 1.0
    ):
        raise ValueError("min_common_support_fraction must be finite and in (0, 1]")


def _invalid_specification_result(
    specification: PromotionDiDSensitivitySpecification,
    treatment_units: int,
    control_units: int,
    diagnostic: str,
) -> PromotionDiDSensitivitySpecificationResult:
    return PromotionDiDSensitivitySpecificationResult(
        specification.specification_id,
        specification.cohort_definition,
        specification.cohort_selection_basis,
        treatment_units,
        control_units,
        "not_identified",
        None,
        None,
        None,
        None,
        None,
        None,
        (diagnostic,),
    )


def evaluate_promotion_did_sensitivity(
    observations: Sequence[PromotionPanelObservation],
    design: PromotionDiDSensitivityDesign,
) -> PromotionDiDSensitivityResult:
    """Evaluate every frozen DiD window/cohort specification.

    Cohort membership is supplied as explicit unit IDs and must be selected
    using pre-treatment information only. Each specification reruns the same
    DiD estimator and its pretrend, placebo, support, and cluster-bootstrap
    gates. The primary specification is the sole effect anchor: estimates are
    never averaged, ranked, or selected from the sensitivity grid.
    """
    _validate_design(design)
    available_unit_ids = {row.unit_id for row in observations}
    results: list[PromotionDiDSensitivitySpecificationResult] = []

    for specification in design.specifications:
        if not specification.cohort_definition.strip():
            raise ValueError("cohort_definition must be non-blank")
        if specification.cohort_selection_basis != "pre_treatment":
            raise ValueError("cohort selection must use pre-treatment information only")
        treated_ids = specification.treated_unit_ids
        control_ids = specification.control_unit_ids
        if any(not unit_id.strip() for unit_id in (*treated_ids, *control_ids)):
            raise ValueError("cohort unit IDs must be non-blank")
        if (
            len(set(treated_ids)) != len(treated_ids)
            or len(set(control_ids)) != len(control_ids)
        ):
            raise ValueError("cohort unit IDs must be unique within each arm")
        if set(treated_ids) & set(control_ids):
            raise ValueError("treated and control cohorts must be disjoint")

        missing_treated = set(treated_ids) - available_unit_ids
        missing_control = set(control_ids) - available_unit_ids
        if missing_treated or missing_control:
            results.append(
                _invalid_specification_result(
                    specification,
                    len(treated_ids) - len(missing_treated),
                    len(control_ids) - len(missing_control),
                    "predeclared_cohort_unit_missing",
                )
            )
            continue

        if any(
            type(period) is not int
            for period in specification.pre_periods + specification.post_periods
        ):
            results.append(
                _invalid_specification_result(
                    specification,
                    len(treated_ids),
                    len(control_ids),
                    "specification_periods_must_be_integers",
                )
            )
            continue

        cohort_ids = set(treated_ids) | set(control_ids)
        declared_periods = set(
            specification.pre_periods + specification.post_periods
        )
        cohort_rows = [
            row
            for row in observations
            if row.unit_id in cohort_ids and row.period in declared_periods
        ]
        expected_assignment = {unit_id: True for unit_id in treated_ids}
        expected_assignment.update({unit_id: False for unit_id in control_ids})
        if any(row.treated != expected_assignment[row.unit_id] for row in cohort_rows):
            results.append(
                _invalid_specification_result(
                    specification,
                    len(treated_ids),
                    len(control_ids),
                    "predeclared_cohort_assignment_mismatch",
                )
            )
            continue

        estimator_design = DifferenceInDifferencesDesign(
            experiment_id=f"{design.experiment_id}:{specification.specification_id}",
            pre_periods=specification.pre_periods,
            post_periods=specification.post_periods,
            max_pretrend_slope_difference=design.max_pretrend_slope_difference,
            max_placebo_effect=design.max_placebo_effect,
            min_units_per_arm=design.min_units_per_arm,
            bootstrap_samples=design.bootstrap_samples,
            analysis_seed=design.analysis_seed,
            min_common_support_fraction=design.min_common_support_fraction,
        )
        try:
            estimate = estimate_difference_in_differences(cohort_rows, estimator_design)
        except (TypeError, ValueError) as error:
            results.append(
                _invalid_specification_result(
                    specification,
                    len(treated_ids),
                    len(control_ids),
                    f"invalid_specification_data:{error}",
                )
            )
            continue

        results.append(
            PromotionDiDSensitivitySpecificationResult(
                specification.specification_id,
                specification.cohort_definition,
                specification.cohort_selection_basis,
                estimate.treatment_units,
                estimate.control_units,
                estimate.status,
                estimate.causal_estimate,
                estimate.confidence_interval,
                estimate.pretrend_slope_difference,
                estimate.placebo_effect,
                estimate.common_support_treatment_fraction,
                estimate.common_support_control_fraction,
                estimate.diagnostics,
            )
        )

    result_by_id = {result.specification_id: result for result in results}
    primary = result_by_id[design.primary_specification_id]
    valid_estimates: list[
        tuple[PromotionDiDSensitivitySpecificationResult, float]
    ] = []
    for result in results:
        if (
            result.status == "identified_under_declared_diagnostics"
            and result.estimate is not None
        ):
            valid_estimates.append((result, result.estimate))
    valid_fraction = len(valid_estimates) / len(results)
    diagnostics: list[str] = []

    primary_valid = (
        primary.status == "identified_under_declared_diagnostics"
        and primary.estimate is not None
    )
    if not primary_valid:
        diagnostics.append("primary_specification_not_identified")
    if valid_fraction < design.min_valid_specification_fraction:
        diagnostics.append("valid_specification_fraction_below_predeclared_minimum")

    primary_estimate: float | None = None
    if primary_valid:
        assert primary.estimate is not None
        primary_value = primary.estimate
        primary_estimate = primary_value
        primary_direction = _effect_direction(primary_value)
        for _, estimate in valid_estimates:
            if (
                design.require_same_effect_direction
                and _effect_direction(estimate) != primary_direction
            ):
                diagnostics.append("effect_direction_reverses_across_specifications")
                break
        if any(
            abs(estimate - primary_value) > design.max_absolute_effect_deviation
            for _, estimate in valid_estimates
        ):
            diagnostics.append("effect_magnitude_exceeds_predeclared_deviation_band")

    if not primary_valid:
        status = "not_identified"
    elif valid_fraction < design.min_valid_specification_fraction:
        status = "insufficient_valid_specifications"
    elif diagnostics:
        status = "unstable_under_declared_sensitivity"
    else:
        status = "stable_under_declared_sensitivity"

    return PromotionDiDSensitivityResult(
        design.experiment_id,
        design.outcome_name,
        design.outcome_unit,
        status,
        design.primary_specification_id,
        primary_estimate,
        primary.confidence_interval if primary_valid else None,
        len(results),
        len(valid_estimates),
        valid_fraction,
        design.max_absolute_effect_deviation,
        design.min_valid_specification_fraction,
        design.require_same_effect_direction,
        status == "stable_under_declared_sensitivity",
        tuple(results),
        tuple(diagnostics),
    )
