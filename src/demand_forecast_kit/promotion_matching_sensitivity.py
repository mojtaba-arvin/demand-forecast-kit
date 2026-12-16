# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Pre-treatment placebo and hidden-bias diagnostics for matched designs."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from math import exp, fsum, isfinite, log, sqrt

from demand_forecast_kit.promotion_matching import (
    PromotionMatchingDesign,
    PromotionMatchingResult,
    PromotionMatchingUnit,
    match_promotion_controls,
)


@dataclass(frozen=True, slots=True)
class PromotionMatchingPlaceboWindow:
    """A named outcome aggregation over a frozen pre-treatment window."""

    window_id: str
    outcome_name: str
    outcome_unit: str
    periods: tuple[int, ...]
    aggregation: str


@dataclass(frozen=True, slots=True)
class PromotionMatchingPlaceboObservation:
    """One unit's pre-treatment placebo outcome for one declared window."""

    unit_id: str
    window_id: str
    outcome: float


@dataclass(frozen=True, slots=True)
class PromotionMatchingSensitivityDesign:
    """Pre-treatment placebo windows and a hidden-assignment-odds Gamma grid."""

    experiment_id: str
    placebo_windows: tuple[PromotionMatchingPlaceboWindow, ...]
    predeclared_before_outcome_review: bool
    gamma_values: tuple[float, ...] = (1.0, 1.25, 1.5, 2.0, 3.0)
    max_abs_standardized_mean_difference: float = 0.1


@dataclass(frozen=True, slots=True)
class PromotionMatchingSensitivityResult:
    """Matching plus pre-treatment placebo and design-only hidden-bias diagnostics."""

    experiment_id: str
    treatment_start_period: int
    status: str
    matching_result: PromotionMatchingResult
    placebo_windows: tuple[PromotionMatchingPlaceboWindow, ...]
    placebo_status: str
    predeclared_before_outcome_review: bool
    max_abs_standardized_mean_difference: float
    placebo_standardized_mean_differences_before: tuple[tuple[str, float | None], ...]
    placebo_standardized_mean_differences_after: tuple[tuple[str, float | None], ...]
    gamma_values: tuple[float, ...]
    gamma_explainable_pair_fractions: tuple[tuple[float, float], ...]
    pair_gamma_thresholds: tuple[tuple[str, str, float | None, bool], ...]
    minimum_gamma_to_equalize_all_matched_pairs: float | None
    gamma_unbounded_required: bool
    diagnostics: tuple[str, ...]
    causal_estimate: None = None


def _mean(values: Sequence[float]) -> float:
    return fsum(values) / len(values)


def _sample_variance(values: Sequence[float]) -> float:
    if len(values) < 2:
        return 0.0
    average = _mean(values)
    return fsum((value - average) ** 2 for value in values) / (len(values) - 1)


def _standardized_mean_difference(
    treated: Sequence[float],
    controls: Sequence[float],
) -> float | None:
    pooled_sd = sqrt((_sample_variance(treated) + _sample_variance(controls)) / 2.0)
    difference = _mean(treated) - _mean(controls)
    if pooled_sd == 0.0:
        return 0.0 if difference == 0.0 else None
    return difference / pooled_sd


def _minimum_gamma_to_equalize_odds(
    treated_score: float,
    control_score: float,
) -> tuple[float | None, bool]:
    """Return Gamma needed for hidden-bias odds intervals to overlap.

    This is a design-only assignment-odds diagnostic. It is not a bound on an
    outcome effect and does not implement Rosenbaum outcome sensitivity bounds.
    """
    if treated_score == control_score:
        return 1.0, False
    if treated_score in (0.0, 1.0) or control_score in (0.0, 1.0):
        return None, True
    treated_log_odds = log(treated_score / (1.0 - treated_score))
    control_log_odds = log(control_score / (1.0 - control_score))
    log_gamma = abs(treated_log_odds - control_log_odds) / 2.0
    if log_gamma > 700.0:
        return None, True
    return exp(log_gamma), False


def _validate_sensitivity_design(
    design: PromotionMatchingSensitivityDesign,
    treatment_start_period: int,
) -> None:
    if not design.experiment_id.strip():
        raise ValueError("experiment_id must be non-blank")
    if type(design.predeclared_before_outcome_review) is not bool:
        raise ValueError("predeclared_before_outcome_review must be boolean")
    if not design.predeclared_before_outcome_review:
        raise ValueError(
            "placebo windows and Gamma grid must be frozen before outcome review"
        )
    if not design.placebo_windows:
        raise ValueError("at least one pre-treatment placebo window is required")
    window_ids = [window.window_id for window in design.placebo_windows]
    if any(not value.strip() for value in window_ids):
        raise ValueError("placebo window IDs must be non-blank")
    if len(set(window_ids)) != len(window_ids):
        raise ValueError("placebo window IDs must be unique")
    occupied_periods: set[int] = set()
    for window in design.placebo_windows:
        if not window.outcome_name.strip() or not window.outcome_unit.strip():
            raise ValueError("placebo outcome name and unit must be non-blank")
        if window.aggregation not in {"mean", "sum", "last"}:
            raise ValueError("placebo aggregation must be mean, sum, or last")
        if not window.periods or any(
            type(period) is not int for period in window.periods
        ):
            raise ValueError("placebo periods must be non-empty integers")
        if tuple(sorted(set(window.periods))) != window.periods:
            raise ValueError("placebo periods must be sorted and unique")
        if window.periods[-1] >= treatment_start_period:
            raise ValueError("placebo windows must end before treatment starts")
        if occupied_periods & set(window.periods):
            raise ValueError("placebo windows must not overlap")
        occupied_periods.update(window.periods)
    if not design.gamma_values:
        raise ValueError("at least one hidden-bias Gamma value is required")
    if any(
        not isinstance(value, (int, float))
        or isinstance(value, bool)
        or not isfinite(float(value))
        or value < 1.0
        for value in design.gamma_values
    ):
        raise ValueError("Gamma values must be finite and >= 1")
    if tuple(sorted(set(design.gamma_values))) != design.gamma_values:
        raise ValueError("Gamma values must be sorted and unique")
    if (
        not isinstance(design.max_abs_standardized_mean_difference, (int, float))
        or isinstance(design.max_abs_standardized_mean_difference, bool)
        or not isfinite(float(design.max_abs_standardized_mean_difference))
        or design.max_abs_standardized_mean_difference < 0.0
    ):
        raise ValueError(
            "max_abs_standardized_mean_difference must be finite and non-negative"
        )


def assess_promotion_matching_design(
    units: Sequence[PromotionMatchingUnit],
    matching_design: PromotionMatchingDesign,
    placebo_observations: Sequence[PromotionMatchingPlaceboObservation],
    sensitivity_design: PromotionMatchingSensitivityDesign,
) -> PromotionMatchingSensitivityResult:
    """Run matching, pre-treatment placebo balance, and hidden-bias odds checks.

    Placebo observations must be aggregated using each window's declared
    pre-treatment periods and aggregation. The Gamma diagnostic reports the
    fraction of matched pairs whose observed propensity-odds intervals could
    overlap under a hidden treatment-odds multiplier no larger than Gamma.
    It does not use post-treatment outcomes and is not an outcome-effect bound.
    """
    if sensitivity_design.experiment_id != matching_design.experiment_id:
        raise ValueError("matching and sensitivity experiment IDs must match")
    matching = match_promotion_controls(units, matching_design)
    _validate_sensitivity_design(
        sensitivity_design,
        matching_design.treatment_start_period,
    )
    unit_by_id = {unit.unit_id: unit for unit in units}
    window_by_id = {
        window.window_id: window for window in sensitivity_design.placebo_windows
    }
    placebo_values: dict[tuple[str, str], float] = {}

    for observation in placebo_observations:
        if observation.unit_id not in unit_by_id:
            raise ValueError("placebo observation references an unknown matching unit")
        if observation.window_id not in window_by_id:
            raise ValueError("placebo observation references an undeclared window")
        if not isinstance(observation.outcome, (int, float)) or isinstance(
            observation.outcome, bool
        ) or not isfinite(float(observation.outcome)):
            raise ValueError("placebo outcomes must be finite numbers")
        key = (observation.unit_id, observation.window_id)
        if key in placebo_values:
            raise ValueError("each unit must have one placebo outcome per window")
        placebo_values[key] = float(observation.outcome)

    expected_keys = {
        (unit.unit_id, window.window_id)
        for unit in units
        for window in sensitivity_design.placebo_windows
    }
    placebo_complete = set(placebo_values) == expected_keys
    placebo_before: list[tuple[str, float | None]] = []
    placebo_after: list[tuple[str, float | None]] = []
    diagnostics: list[str] = []

    if not placebo_complete:
        placebo_status = "not_assessed"
        diagnostics.append("pre_treatment_placebo_data_missing_or_incomplete")
    else:
        for window in sensitivity_design.placebo_windows:
            treated_values = [
                placebo_values[(unit.unit_id, window.window_id)]
                for unit in units
                if unit.treated
            ]
            control_values = [
                placebo_values[(unit.unit_id, window.window_id)]
                for unit in units
                if not unit.treated
            ]
            placebo_before.append(
                (
                    window.window_id,
                    _standardized_mean_difference(treated_values, control_values),
                )
            )
            matched_treated_values = [
                placebo_values[(match.treated_unit_id, window.window_id)]
                for match in matching.matches
            ]
            matched_control_values = [
                placebo_values[(match.control_unit_id, window.window_id)]
                for match in matching.matches
            ]
            if matched_treated_values:
                placebo_after.append(
                    (
                        window.window_id,
                        _standardized_mean_difference(
                            matched_treated_values,
                            matched_control_values,
                        ),
                    )
                )
            else:
                placebo_after.append((window.window_id, None))

        if any(
            value is None
            or abs(value) > sensitivity_design.max_abs_standardized_mean_difference
            for _, value in placebo_after
        ):
            placebo_status = "imbalanced"
            diagnostics.append("pre_treatment_placebo_imbalance_exceeds_threshold")
        else:
            placebo_status = "balanced"

    gamma_pairs: list[tuple[str, str, float | None, bool]] = []
    for match in matching.matches:
        minimum_gamma, unbounded = _minimum_gamma_to_equalize_odds(
            float(unit_by_id[match.treated_unit_id].propensity_score),
            float(unit_by_id[match.control_unit_id].propensity_score),
        )
        gamma_pairs.append(
            (match.treated_unit_id, match.control_unit_id, minimum_gamma, unbounded)
        )

    gamma_fractions = tuple(
        (
            gamma,
            (
                sum(
                    minimum is not None and minimum <= gamma
                    for _, _, minimum, _ in gamma_pairs
                )
                / len(gamma_pairs)
                if gamma_pairs
                else 0.0
            ),
        )
        for gamma in sensitivity_design.gamma_values
    )
    unbounded_required = any(unbounded for _, _, _, unbounded in gamma_pairs)
    finite_pair_thresholds = [
        minimum
        for _, _, minimum, unbounded in gamma_pairs
        if minimum is not None and not unbounded
    ]
    minimum_gamma = (
        None
        if not gamma_pairs or unbounded_required
        else max(finite_pair_thresholds, default=1.0)
    )

    if matching.status != "matched_design":
        diagnostics.extend(matching.diagnostics)
        status = "not_matched"
    elif placebo_status == "imbalanced":
        status = "not_matched"
    elif placebo_status == "not_assessed":
        status = "matched_design_placebo_not_assessed"
    else:
        status = "matched_design_with_pre_treatment_placebo_and_gamma_sensitivity"

    return PromotionMatchingSensitivityResult(
        sensitivity_design.experiment_id,
        matching_design.treatment_start_period,
        status,
        matching,
        sensitivity_design.placebo_windows,
        placebo_status,
        sensitivity_design.predeclared_before_outcome_review,
        sensitivity_design.max_abs_standardized_mean_difference,
        tuple(placebo_before),
        tuple(placebo_after),
        sensitivity_design.gamma_values,
        gamma_fractions,
        tuple(gamma_pairs),
        minimum_gamma,
        unbounded_required,
        tuple(diagnostics),
    )
