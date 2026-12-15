from __future__ import annotations

import random

import pytest

from demand_forecast_kit.randomized_promotion import (
    PromotionExperimentUnit,
    RandomizedPromotionDesign,
    estimate_randomized_promotion_effect,
)


def design(*, randomized: bool = True) -> RandomizedPromotionDesign:
    return RandomizedPromotionDesign(
        experiment_id="promo-holdout-001",
        assignment_method="complete_randomization",
        randomized=randomized,
        assignment_seed=42,
        treatment_probability=0.5,
        outcome_name="net_units",
        outcome_unit="units",
        outcome_window_start="2026-01-01",
        outcome_window_end="2026-01-14",
        analysis_unit="store-sku",
    )


def test_randomized_estimator_recovers_known_itt_effect_with_uncertainty() -> None:
    rng = random.Random(123)
    units = []
    for index in range(200):
        assigned = index < 100
        outcome = 20.0 + (5.0 if assigned else 0.0) + rng.gauss(0.0, 1.0)
        units.append(
            PromotionExperimentUnit(
                unit_id=f"unit-{index}",
                assigned_treatment=assigned,
                outcome=outcome,
                exposed=assigned,
            )
        )

    result = estimate_randomized_promotion_effect(
        units, design(), bootstrap_samples=500, permutation_samples=500
    )

    assert result.estimand == "intention-to-treat"
    assert result.assignment_method == "complete_randomization"
    assert result.assignment_seed == 42
    assert result.analysis_seed == 0
    assert result.treatment_probability == 0.5
    assert result.outcome_name == "net_units"
    assert result.analysis_unit == "store-sku"
    assert result.treatment_units == 100
    assert result.control_units == 100
    assert result.absolute_effect == pytest.approx(5.0, abs=0.35)
    assert result.confidence_interval[0] > 0.0
    assert result.confidence_interval[0] < result.confidence_interval[1]
    assert result.randomization_p_value < 0.05


def test_noncompliance_is_reported_but_assignment_defines_itt() -> None:
    units = tuple(
        PromotionExperimentUnit(
            unit_id=f"unit-{index}",
            assigned_treatment=index < 4,
            outcome=15.0 + (4.0 if index < 4 else 0.0),
            exposed=index in {1, 2, 3, 5},
        )
        for index in range(8)
    )

    result = estimate_randomized_promotion_effect(
        units, design(), bootstrap_samples=100, permutation_samples=100
    )

    assert result.contaminated_treatment_units == 1
    assert result.exposed_control_units == 1
    assert result.absolute_effect == pytest.approx(4.0)


def test_associational_or_nonrandom_design_cannot_return_a_causal_estimate() -> None:
    units = tuple(
        PromotionExperimentUnit(
            unit_id=f"unit-{index}",
            assigned_treatment=index < 3,
            outcome=float(index + 1),
            exposed=index < 3,
        )
        for index in range(6)
    )

    with pytest.raises(ValueError, match="complete_randomization"):
        estimate_randomized_promotion_effect(units, design(randomized=False))


def test_duplicate_units_and_incomplete_arms_are_rejected() -> None:
    duplicate = (
        PromotionExperimentUnit("same", True, 10.0, True),
        PromotionExperimentUnit("same", False, 8.0, False),
    )
    with pytest.raises(ValueError, match="unique"):
        estimate_randomized_promotion_effect(duplicate, design())

    incomplete = (PromotionExperimentUnit("only", True, 10.0, True),)
    with pytest.raises(ValueError, match="at least two"):
        estimate_randomized_promotion_effect(incomplete, design())



def test_randomization_inference_rejects_non_complete_assignment_methods() -> None:
    units = tuple(
        PromotionExperimentUnit(
            unit_id=f"unit-{index}",
            assigned_treatment=index < 4,
            outcome=float(index),
            exposed=index < 4,
        )
        for index in range(8)
    )
    bernoulli_design = RandomizedPromotionDesign(
        experiment_id="promo-bernoulli-001",
        assignment_method="bernoulli_randomization",
        randomized=True,
        assignment_seed=42,
        treatment_probability=0.5,
        outcome_name="net_revenue",
        outcome_unit="EUR",
        outcome_window_start="2026-01-01",
        outcome_window_end="2026-01-14",
        analysis_unit="store",
    )

    with pytest.raises(ValueError, match="complete_randomization"):
        estimate_randomized_promotion_effect(units, bernoulli_design)


def test_signed_outcomes_are_supported_and_relative_lift_requires_positive_control() -> None:
    units = tuple(
        PromotionExperimentUnit(
            unit_id=f"unit-{index}",
            assigned_treatment=index < 4,
            outcome=-5.0 if index < 4 else -10.0,
            exposed=index < 4,
        )
        for index in range(8)
    )

    result = estimate_randomized_promotion_effect(
        units,
        design(),
        bootstrap_samples=100,
        permutation_samples=100,
        analysis_seed=7,
    )

    assert result.absolute_effect == pytest.approx(5.0)
    assert result.relative_lift is None
    assert result.analysis_seed == 7
