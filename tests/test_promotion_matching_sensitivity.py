from __future__ import annotations

import pytest

from demand_forecast_kit.promotion_matching import (
    PromotionMatchingDesign,
    PromotionMatchingUnit,
)
from demand_forecast_kit.promotion_matching_sensitivity import (
    PromotionMatchingPlaceboObservation,
    PromotionMatchingPlaceboWindow,
    PromotionMatchingSensitivityDesign,
    assess_promotion_matching_design,
)


def units(*, control_score_shift: float = 0.0) -> tuple[PromotionMatchingUnit, ...]:
    rows = []
    for index in range(10):
        score = 0.4 + index * 0.01
        rows.append(
            PromotionMatchingUnit(
                f"treated-{index}",
                True,
                score,
                (float(index), float(index % 3)),
            )
        )
        rows.append(
            PromotionMatchingUnit(
                f"control-{index}",
                False,
                score + control_score_shift,
                (float(index), float(index % 3)),
            )
        )
    return tuple(rows)


def matching_design(**overrides: object) -> PromotionMatchingDesign:
    values: dict[str, object] = {
        "experiment_id": "matching-sensitivity-001",
        "propensity_score_model": "frozen-score-v1",
        "covariate_names": ("baseline_units", "baseline_price"),
        "caliper": 0.05,
        "treatment_start_period": 4,
        "covariate_lookback_periods": (0, 1, 2, 3),
        "missingness_policy": "complete_case",
        "cohort_selection_basis": "pre_treatment",
        "predeclared_before_outcome_review": True,
        "min_common_support_fraction": 0.8,
        "max_abs_standardized_mean_difference": 0.1,
        "min_matched_units_per_arm": 2,
        "min_control_effective_sample_size": 2.0,
        "tie_break_seed": 13,
    }
    values.update(overrides)
    return PromotionMatchingDesign(**values)  # type: ignore[arg-type]


def placebo_windows() -> tuple[PromotionMatchingPlaceboWindow, ...]:
    return (
        PromotionMatchingPlaceboWindow(
            "pre-campaign-window-a",
            "net_units",
            "units",
            (0, 1),
            "mean",
        ),
        PromotionMatchingPlaceboWindow(
            "pre-campaign-window-b",
            "net_units",
            "units",
            (2, 3),
            "mean",
        ),
    )


def placebo_rows(
    matching_units: tuple[PromotionMatchingUnit, ...],
    *,
    imbalanced: bool = False,
) -> tuple[PromotionMatchingPlaceboObservation, ...]:
    rows = []
    for unit in matching_units:
        for window in placebo_windows():
            outcome = 10.0 if imbalanced and unit.treated else 0.0
            rows.append(
                PromotionMatchingPlaceboObservation(
                    unit.unit_id, window.window_id, outcome
                )
            )
    return tuple(rows)


def sensitivity_design(**overrides: object) -> PromotionMatchingSensitivityDesign:
    values: dict[str, object] = {
        "experiment_id": "matching-sensitivity-001",
        "placebo_windows": placebo_windows(),
        "predeclared_before_outcome_review": True,
        "gamma_values": (1.0, 1.25, 1.5, 2.0, 3.0),
        "max_abs_standardized_mean_difference": 0.1,
    }
    values.update(overrides)
    return PromotionMatchingSensitivityDesign(**values)  # type: ignore[arg-type]


def test_pre_treatment_placebo_balance_and_gamma_grid_are_reported() -> None:
    observations = units()
    result = assess_promotion_matching_design(
        observations,
        matching_design(),
        placebo_rows(observations),
        sensitivity_design(),
    )

    assert (
        result.status
        == "matched_design_with_pre_treatment_placebo_and_gamma_diagnostics"
    )
    assert result.placebo_status == "balanced"
    assert result.predeclared_before_outcome_review is True
    assert result.treatment_start_period == 4
    assert result.placebo_windows == placebo_windows()
    assert result.max_abs_standardized_mean_difference == pytest.approx(0.1)
    assert result.causal_estimate is None
    assert result.placebo_standardized_mean_differences_before == (
        ("pre-campaign-window-a", 0.0),
        ("pre-campaign-window-b", 0.0),
    )
    assert result.placebo_standardized_mean_differences_after == (
        ("pre-campaign-window-a", 0.0),
        ("pre-campaign-window-b", 0.0),
    )
    assert result.gamma_explainable_pair_fractions == tuple(
        (gamma, 1.0) for gamma in sensitivity_design().gamma_values
    )
    assert result.minimum_gamma_to_equalize_all_matched_pairs == pytest.approx(1.0)
    assert len(result.pair_gamma_thresholds) == len(result.matching_result.matches)
    assert all(
        minimum == 1.0 and not unbounded
        for _, _, minimum, unbounded in result.pair_gamma_thresholds
    )


def test_placebo_imbalance_fails_the_matching_assessment() -> None:
    observations = units()
    result = assess_promotion_matching_design(
        observations,
        matching_design(),
        placebo_rows(observations, imbalanced=True),
        sensitivity_design(),
    )

    assert result.status == "not_matched"
    assert result.placebo_status == "imbalanced"
    assert "pre_treatment_placebo_imbalance_exceeds_threshold" in result.diagnostics
    assert result.causal_estimate is None


def test_missing_placebo_data_is_explicitly_not_assessed() -> None:
    observations = units()
    result = assess_promotion_matching_design(
        observations,
        matching_design(),
        (),
        sensitivity_design(),
    )

    assert result.status == "matched_design_placebo_not_assessed"
    assert result.placebo_status == "not_assessed"
    assert result.placebo_standardized_mean_differences_after == ()
    assert "pre_treatment_placebo_data_missing_or_incomplete" in result.diagnostics


def test_gamma_explainable_fraction_is_monotone_for_shifted_scores() -> None:
    observations = units(control_score_shift=0.005)
    gammas = (1.0, 1.05, 1.1, 1.5, 2.0)
    result = assess_promotion_matching_design(
        observations,
        matching_design(caliper=0.01),
        placebo_rows(observations),
        sensitivity_design(gamma_values=gammas),
    )

    fractions = [fraction for _, fraction in result.gamma_explainable_pair_fractions]
    assert fractions == sorted(fractions)
    assert fractions[0] < 1.0
    assert fractions[-1] == 1.0
    assert result.minimum_gamma_to_equalize_all_matched_pairs is not None
    assert result.minimum_gamma_to_equalize_all_matched_pairs > 1.0


def test_post_treatment_placebo_window_is_rejected() -> None:
    window = PromotionMatchingPlaceboWindow(
        "post-campaign",
        "net_units",
        "units",
        (4, 5),
        "mean",
    )
    with pytest.raises(ValueError, match="before treatment starts"):
        assess_promotion_matching_design(
            units(),
            matching_design(),
            (),
            sensitivity_design(placebo_windows=(window,)),
        )


def test_incomplete_or_duplicate_placebo_rows_are_not_silently_accepted() -> None:
    observations = units()
    rows = placebo_rows(observations)
    with pytest.raises(ValueError, match="one placebo outcome per window"):
        assess_promotion_matching_design(
            observations,
            matching_design(),
            (*rows, rows[0]),
            sensitivity_design(),
        )

    incomplete = assess_promotion_matching_design(
        observations,
        matching_design(),
        rows[:-1],
        sensitivity_design(),
    )
    assert incomplete.placebo_status == "not_assessed"
    assert "pre_treatment_placebo_data_missing_or_incomplete" in incomplete.diagnostics


def test_gamma_grid_must_be_sorted_unique_and_at_least_one() -> None:
    for values, message in (
        ((1.0, 1.0), "sorted and unique"),
        ((1.5, 1.0), "sorted and unique"),
        ((0.9, 1.0), "finite and >= 1"),
    ):
        with pytest.raises(ValueError, match=message):
            assess_promotion_matching_design(
                units(),
                matching_design(),
                placebo_rows(units()),
                sensitivity_design(gamma_values=values),
            )


def test_unsupported_placebo_aggregation_is_rejected() -> None:
    window = PromotionMatchingPlaceboWindow(
        "pre-window",
        "net_units",
        "units",
        (0, 1),
        "median",
    )
    with pytest.raises(ValueError, match="mean, sum, or last"):
        assess_promotion_matching_design(
            units(),
            matching_design(),
            (),
            sensitivity_design(placebo_windows=(window,)),
        )


def test_placebo_and_gamma_grid_must_be_predeclared() -> None:
    observations = units()
    with pytest.raises(ValueError, match="frozen before outcome review"):
        assess_promotion_matching_design(
            observations,
            matching_design(),
            placebo_rows(observations),
            sensitivity_design(predeclared_before_outcome_review=False),
        )

    with pytest.raises(ValueError, match="must be boolean"):
        assess_promotion_matching_design(
            observations,
            matching_design(),
            placebo_rows(observations),
            sensitivity_design(predeclared_before_outcome_review=1),
        )
