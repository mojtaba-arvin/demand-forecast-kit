from __future__ import annotations

import pytest

from demand_forecast_kit.promotion_matching import (
    PromotionMatchingDesign,
    PromotionMatchingUnit,
    match_promotion_controls,
)


def design(**overrides: object) -> PromotionMatchingDesign:
    values: dict[str, object] = {
        "experiment_id": "promotion-match-001",
        "propensity_score_model": "frozen-logistic-score-v1",
        "covariate_names": ("baseline_demand", "baseline_price"),
        "caliper": 0.15,
        "treatment_start_period": 4,
        "covariate_lookback_periods": (0, 1, 2, 3),
        "missingness_policy": "complete_case",
        "cohort_selection_basis": "pre_treatment",
        "predeclared_before_outcome_review": True,
        "tie_break_seed": 17,
        "min_common_support_fraction": 0.8,
        "max_abs_standardized_mean_difference": 0.1,
        "min_matched_units_per_arm": 2,
        "min_control_effective_sample_size": 2.0,
    }
    values.update(overrides)
    return PromotionMatchingDesign(**values)  # type: ignore[arg-type]


def units() -> tuple[PromotionMatchingUnit, ...]:
    rows = []
    for index in range(10):
        covariates = (float(index), float(index % 3))
        rows.append(
            PromotionMatchingUnit(
                unit_id=f"treated-{index}",
                treated=True,
                propensity_score=0.4 + index * 0.01,
                covariates=covariates,
            )
        )
        rows.append(
            PromotionMatchingUnit(
                unit_id=f"control-{index}",
                treated=False,
                propensity_score=0.4 + index * 0.01,
                covariates=covariates,
            )
        )
    return tuple(rows)


def test_matching_reports_deterministic_cohort_balance_and_no_causal_estimate() -> None:
    result = match_promotion_controls(units(), design())

    assert result.status == "matched_design"
    assert result.estimand == "ATT"
    assert result.treatment_start_period == 4
    assert result.covariate_lookback_periods == (0, 1, 2, 3)
    assert result.missingness_policy == "complete_case"
    assert result.cohort_selection_basis == "pre_treatment"
    assert result.predeclared_before_outcome_review is True
    assert result.matched_treatment_units == 10
    assert result.matched_control_assignments == 10
    assert result.unmatched_treatment_units == 0
    assert result.control_effective_sample_size == pytest.approx(10.0)
    assert result.unmatched_control_units == 0
    assert result.caliper == pytest.approx(0.15)
    assert result.with_replacement is False
    assert result.tie_break_seed == 17
    assert result.causal_estimate is None
    assert result.standardized_mean_differences_before == (
        ("baseline_demand", 0.0),
        ("baseline_price", 0.0),
    )
    assert result.standardized_mean_differences_after == (
        ("baseline_demand", 0.0),
        ("baseline_price", 0.0),
    )
    assert result.treatment_score_distribution.count == 10
    assert result.control_score_distribution.count == 10
    assert result.matches == match_promotion_controls(units(), design()).matches


def test_disjoint_propensity_support_fails_closed() -> None:
    observations = tuple(
        PromotionMatchingUnit(
            unit_id=f"{'treated' if treated else 'control'}-{index}",
            treated=treated,
            propensity_score=(0.8 + index * 0.01) if treated else (0.1 + index * 0.01),
            covariates=(float(index), float(index)),
        )
        for treated in (True, False)
        for index in range(5)
    )

    result = match_promotion_controls(observations, design())

    assert result.status == "not_matched"
    assert result.causal_estimate is None
    assert result.matched_treatment_units == 0
    assert "common_support_below_predeclared_fraction" in result.diagnostics


def test_post_match_covariate_imbalance_fails_closed() -> None:
    observations = tuple(
        PromotionMatchingUnit(
            unit_id=f"{'treated' if treated else 'control'}-{index}",
            treated=treated,
            propensity_score=0.5 + index * 0.001,
            covariates=(float(index + (100 if treated else 0)), float(index)),
        )
        for treated in (True, False)
        for index in range(8)
    )

    result = match_promotion_controls(observations, design(caliper=0.1))

    assert result.status == "not_matched"
    assert result.causal_estimate is None
    assert "post_match_covariate_imbalance_exceeds_threshold" in result.diagnostics


def test_with_replacement_reports_control_effective_sample_size() -> None:
    observations = tuple(
        [
            PromotionMatchingUnit("treated-a", True, 0.50, (1.0, 1.0)),
            PromotionMatchingUnit("treated-b", True, 0.51, (1.0, 1.0)),
            PromotionMatchingUnit("treated-c", True, 0.52, (1.0, 1.0)),
            PromotionMatchingUnit("treated-d", True, 0.53, (1.0, 1.0)),
            PromotionMatchingUnit("control-a", False, 0.50, (1.0, 1.0)),
            PromotionMatchingUnit("control-b", False, 0.53, (1.0, 1.0)),
        ]
    )

    reused = match_promotion_controls(
        observations,
        design(with_replacement=True, min_common_support_fraction=0.5),
    )
    unique = match_promotion_controls(
        observations,
        design(with_replacement=False, min_common_support_fraction=0.5),
    )

    assert reused.matched_treatment_units == 4
    assert reused.control_effective_sample_size < 4.0
    assert unique.matched_treatment_units == 2


def test_caliper_boundary_is_inclusive_and_outside_distance_is_unmatched() -> None:
    observations = (
        PromotionMatchingUnit("treated-a", True, 0.5, (1.0, 1.0)),
        PromotionMatchingUnit("treated-b", True, 0.6, (2.0, 2.0)),
        PromotionMatchingUnit("control-a", False, 0.4, (1.0, 1.0)),
        PromotionMatchingUnit("control-b", False, 0.6, (2.0, 2.0)),
    )

    result = match_promotion_controls(
        observations,
        design(
            caliper=0.1,
            min_common_support_fraction=0.5,
            min_matched_units_per_arm=1,
        ),
    )

    assert result.matched_treatment_units == 1
    assert result.matches[0].score_distance == pytest.approx(0.1)


def test_missing_covariates_and_duplicate_units_are_rejected() -> None:
    incomplete = (
        PromotionMatchingUnit("treated-a", True, 0.5, (1.0,)),
        PromotionMatchingUnit("treated-b", True, 0.6, (2.0,)),
        PromotionMatchingUnit("control-a", False, 0.4, (1.0,)),
        PromotionMatchingUnit("control-b", False, 0.5, (2.0,)),
    )
    with pytest.raises(ValueError, match="every unit"):
        match_promotion_controls(incomplete, design())

    duplicate = (*units(), units()[0])
    with pytest.raises(ValueError, match="unique"):
        match_promotion_controls(duplicate, design())


def test_ties_are_resolved_deterministically_by_declared_seed() -> None:
    observations = (
        PromotionMatchingUnit("treated-a", True, 0.5, (1.0, 1.0)),
        PromotionMatchingUnit("treated-b", True, 0.5, (2.0, 2.0)),
        PromotionMatchingUnit("control-a", False, 0.5, (1.0, 1.0)),
        PromotionMatchingUnit("control-b", False, 0.5, (2.0, 2.0)),
    )

    first = match_promotion_controls(
        observations, design(min_common_support_fraction=0.5)
    )
    second = match_promotion_controls(
        observations, design(min_common_support_fraction=0.5)
    )

    assert first.matches == second.matches
    assert len({match.control_unit_id for match in first.matches}) == 2


def test_invalid_matching_design_contracts_are_rejected() -> None:
    for invalid_design, message in (
        (design(experiment_id=" "), "experiment_id"),
        (design(propensity_score_model=" "), "propensity_score_model"),
        (design(estimand="ATE"), "ATT"),
        (design(treatment_start_period=3), "before treatment starts"),
        (design(treatment_start_period=True), "treatment_start_period"),
        (design(covariate_lookback_periods=()), "lookback periods"),
        (design(covariate_lookback_periods=(0, 2, 1, 3)), "sorted and unique"),
        (design(covariate_lookback_periods=(0, 1, 2, 3.5)), "lookback periods"),
        (design(missingness_policy="mean_impute"), "complete_case"),
        (
            design(cohort_selection_basis="post_treatment"),
            "pre-treatment information only",
        ),
        (
            design(predeclared_before_outcome_review=False),
            "frozen before outcome review",
        ),
        (design(predeclared_before_outcome_review=1), "must be boolean"),
        (design(covariate_names=()), "pre-treatment covariate"),
        (design(covariate_names=("x", "x")), "unique"),
        (design(caliper=0.0), "caliper"),
        (design(caliper=True), "caliper"),
        (design(min_common_support_fraction=0.0), "min_common_support_fraction"),
        (design(min_common_support_fraction=True), "min_common_support_fraction"),
        (design(max_abs_standardized_mean_difference=0.0), "max_abs_standardized"),
        (design(max_abs_standardized_mean_difference=True), "max_abs_standardized"),
        (design(min_matched_units_per_arm=0), "min_matched_units"),
        (design(min_control_effective_sample_size=0.0), "effective_sample_size"),
        (design(min_control_effective_sample_size=True), "effective_sample_size"),
        (design(tie_break_seed=-1), "tie_break_seed"),
        (design(with_replacement=1), "with_replacement"),
    ):
        with pytest.raises(ValueError, match=message):
            match_promotion_controls(units(), invalid_design)


def test_invalid_matching_observations_are_rejected() -> None:
    with pytest.raises(ValueError, match="at least one"):
        match_promotion_controls((), design())
    with pytest.raises(ValueError, match="non-blank and unique"):
        match_promotion_controls(
            (PromotionMatchingUnit("", True, 0.5, (1.0, 1.0)), *units()[1:]),
            design(),
        )
    with pytest.raises(ValueError, match="treated must be boolean"):
        match_promotion_controls(
            (PromotionMatchingUnit("bad", 1, 0.5, (1.0, 1.0)), *units()[1:]),
            design(),
        )
    with pytest.raises(ValueError, match="propensity scores"):
        match_promotion_controls(
            (PromotionMatchingUnit("bad", True, 1.2, (1.0, 1.0)), *units()[1:]),
            design(),
        )
    with pytest.raises(ValueError, match="propensity scores"):
        match_promotion_controls(
            (
                PromotionMatchingUnit("bad", True, float("nan"), (1.0, 1.0)),
                *units()[1:],
            ),
            design(),
        )
    with pytest.raises(ValueError, match="propensity scores"):
        match_promotion_controls(
            (PromotionMatchingUnit("bad", True, True, (1.0, 1.0)), *units()[1:]),
            design(),
        )
    with pytest.raises(ValueError, match="finite and complete"):
        match_promotion_controls(
            (
                PromotionMatchingUnit("bad", True, 0.5, (float("nan"), 1.0)),
                *units()[1:],
            ),
            design(),
        )
    with pytest.raises(ValueError, match="finite and complete"):
        match_promotion_controls(
            (PromotionMatchingUnit("bad", True, 0.5, (True, 1.0)), *units()[1:]),
            design(),
        )
    with pytest.raises(ValueError, match="at least two independent"):
        match_promotion_controls(
            tuple(
                PromotionMatchingUnit(
                    f"treated-{index}", True, 0.5, (float(index), float(index))
                )
                for index in range(4)
            ),
            design(),
        )


def test_constant_covariate_mismatch_is_reported_as_undefined_balance() -> None:
    observations = (
        PromotionMatchingUnit("treated-a", True, 0.5, (2.0, 2.0)),
        PromotionMatchingUnit("treated-b", True, 0.5, (2.0, 2.0)),
        PromotionMatchingUnit("control-a", False, 0.5, (1.0, 1.0)),
        PromotionMatchingUnit("control-b", False, 0.5, (1.0, 1.0)),
    )

    result = match_promotion_controls(
        observations,
        design(min_common_support_fraction=0.5),
    )

    assert result.status == "not_matched"
    assert result.standardized_mean_differences_after == (
        ("baseline_demand", None),
        ("baseline_price", None),
    )
    assert "post_match_covariate_imbalance_exceeds_threshold" in result.diagnostics
