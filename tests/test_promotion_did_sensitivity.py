from __future__ import annotations

import pytest

from demand_forecast_kit.promotion_did_sensitivity import (
    PromotionDiDSensitivityDesign,
    PromotionDiDSensitivitySpecification,
    evaluate_promotion_did_sensitivity,
)
from demand_forecast_kit.quasi_experimental_promotion import PromotionPanelObservation


def panel(
    treatment_effects: dict[str, float] | None = None,
) -> tuple[PromotionPanelObservation, ...]:
    effects = treatment_effects or {}
    rows = []
    for index in range(20):
        for treated in (True, False):
            unit_id = f"{'treated' if treated else 'control'}-{index}"
            baseline = 10.0 + index * 0.1
            for period in range(8):
                effect = effects.get(unit_id, 2.0) if treated and period >= 6 else 0.0
                rows.append(
                    PromotionPanelObservation(
                        unit_id=unit_id,
                        period=period,
                        treated=treated,
                        outcome=baseline + 0.1 * period + effect,
                    )
                )
    return tuple(rows)


def specification(
    specification_id: str,
    *,
    treated: tuple[str, ...] = tuple(f"treated-{index}" for index in range(20)),
    controls: tuple[str, ...] = tuple(f"control-{index}" for index in range(20)),
    pre_periods: tuple[int, ...] = (0, 1, 2, 3),
    post_periods: tuple[int, ...] = (6, 7),
    cohort_selection_basis: str = "pre_treatment",
) -> PromotionDiDSensitivitySpecification:
    return PromotionDiDSensitivitySpecification(
        specification_id=specification_id,
        cohort_definition=f"frozen-cohort-{specification_id}",
        treated_unit_ids=treated,
        control_unit_ids=controls,
        pre_periods=pre_periods,
        post_periods=post_periods,
        cohort_selection_basis=cohort_selection_basis,
    )


def design(
    specifications: tuple[PromotionDiDSensitivitySpecification, ...] | None = None,
    **overrides: object,
) -> PromotionDiDSensitivityDesign:
    values: dict[str, object] = {
        "experiment_id": "promotion-did-sensitivity-001",
        "outcome_name": "net_units",
        "outcome_unit": "units",
        "primary_specification_id": "primary",
        "specifications": specifications
        or (
            specification("primary"),
            specification("longer-pre", pre_periods=(0, 1, 2, 3, 4)),
            specification(
                "narrow-cohort",
                treated=tuple(f"treated-{index}" for index in range(15)),
                controls=tuple(f"control-{index}" for index in range(15)),
            ),
        ),
        "max_absolute_effect_deviation": 0.1,
        "min_valid_specification_fraction": 1.0,
        "max_pretrend_slope_difference": 0.01,
        "max_placebo_effect": 0.1,
        "min_units_per_arm": 10,
        "bootstrap_samples": 200,
        "analysis_seed": 11,
        "min_common_support_fraction": 0.8,
    }
    values.update(overrides)
    return PromotionDiDSensitivityDesign(**values)  # type: ignore[arg-type]


def test_stable_effect_across_declared_windows_and_cohorts_passes() -> None:
    result = evaluate_promotion_did_sensitivity(panel(), design())

    assert result.status == "stable_under_declared_sensitivity"
    assert result.stable_effect is True
    assert result.primary_estimate == pytest.approx(2.0)
    assert result.valid_specifications == 3
    assert result.attempted_specifications == 3
    assert result.valid_specification_fraction == pytest.approx(1.0)
    assert {item.specification_id for item in result.specifications} == {
        "primary",
        "longer-pre",
        "narrow-cohort",
    }
    assert all(item.estimate == pytest.approx(2.0) for item in result.specifications)
    assert all(item.confidence_interval is not None for item in result.specifications)


def test_sign_reversal_across_predeclared_cohorts_fails_stability() -> None:
    effects = {
        **{f"treated-{index}": 2.0 for index in range(10)},
        **{f"treated-{index}": -2.0 for index in range(10, 20)},
    }
    specs = (
        specification("primary"),
        specification(
            "positive-cohort",
            treated=tuple(f"treated-{index}" for index in range(10)),
            controls=tuple(f"control-{index}" for index in range(10)),
        ),
        specification(
            "negative-cohort",
            treated=tuple(f"treated-{index}" for index in range(10, 20)),
            controls=tuple(f"control-{index}" for index in range(10, 20)),
        ),
    )

    result = evaluate_promotion_did_sensitivity(panel(effects), design(specs))

    assert result.status == "unstable_under_declared_sensitivity"
    assert result.stable_effect is False
    assert "effect_direction_reverses_across_specifications" in result.diagnostics
    assert result.primary_estimate == pytest.approx(0.0)


def test_undersized_cohort_remains_visible_without_estimate() -> None:
    specs = (
        specification("primary"),
        specification(
            "undersized",
            treated=("treated-0", "treated-1", "treated-2"),
            controls=("control-0", "control-1", "control-2"),
        ),
    )

    result = evaluate_promotion_did_sensitivity(
        panel(),
        design(specs, min_valid_specification_fraction=0.75),
    )
    failed = next(
        item for item in result.specifications if item.specification_id == "undersized"
    )

    assert result.attempted_specifications == 2
    assert result.valid_specifications == 1
    assert failed.status == "not_identified"
    assert failed.estimate is None
    assert "insufficient_independent_units_per_arm" in failed.diagnostics


def test_invalid_window_is_retained_with_explicit_failure_status() -> None:
    specs = (
        specification("primary"),
        specification("invalid-window", pre_periods=(0, 1, 2)),
    )

    result = evaluate_promotion_did_sensitivity(
        panel(),
        design(specs, min_valid_specification_fraction=0.75),
    )
    failed = next(
        item
        for item in result.specifications
        if item.specification_id == "invalid-window"
    )

    assert failed.status == "not_identified"
    assert failed.estimate is None
    assert failed.diagnostics[0].startswith("invalid_specification_data:")
    assert result.attempted_specifications == 2


def test_missing_predeclared_cohort_unit_is_not_dropped() -> None:
    specs = (
        specification("primary"),
        specification(
            "missing-unit",
            treated=(
                tuple(f"treated-{index}" for index in range(19)) + ("treated-missing",)
            ),
        ),
    )

    result = evaluate_promotion_did_sensitivity(
        panel(),
        design(specs, min_valid_specification_fraction=0.75),
    )
    failed = next(
        item
        for item in result.specifications
        if item.specification_id == "missing-unit"
    )

    assert failed.status == "not_identified"
    assert failed.estimate is None
    assert failed.diagnostics == ("predeclared_cohort_unit_missing",)


def test_post_treatment_cohort_selection_is_rejected() -> None:
    specs = (
        specification("primary"),
        specification("invalid-selection", cohort_selection_basis="post_treatment"),
    )

    with pytest.raises(ValueError, match="pre-treatment information only"):
        evaluate_promotion_did_sensitivity(panel(), design(specs))


def test_cluster_bootstrap_is_deterministic_for_every_specification() -> None:
    first = evaluate_promotion_did_sensitivity(panel(), design())
    second = evaluate_promotion_did_sensitivity(panel(), design())

    assert first.primary_confidence_interval == second.primary_confidence_interval
    assert tuple(item.confidence_interval for item in first.specifications) == tuple(
        item.confidence_interval for item in second.specifications
    )


def test_stability_rule_must_be_predeclared_and_grid_must_include_primary() -> None:
    with pytest.raises(ValueError, match="frozen before outcome review"):
        evaluate_promotion_did_sensitivity(
            panel(),
            design(predeclared_before_outcome_review=False),
        )

    with pytest.raises(ValueError, match="primary_specification_id"):
        evaluate_promotion_did_sensitivity(
            panel(),
            design(
                (specification("other"), specification("alternative")),
                primary_specification_id="missing",
            ),
        )


def test_duplicate_specification_ids_are_rejected() -> None:
    with pytest.raises(ValueError, match="specification IDs must be unique"):
        evaluate_promotion_did_sensitivity(
            panel(),
            design((specification("primary"), specification("primary"))),
        )


def test_non_integer_window_period_is_retained_as_not_identified() -> None:
    specs = (
        specification("primary"),
        specification("float-window", post_periods=(6, 7.5)),  # type: ignore[arg-type]
    )

    result = evaluate_promotion_did_sensitivity(
        panel(),
        design(specs, min_valid_specification_fraction=0.75),
    )
    failed = next(
        item
        for item in result.specifications
        if item.specification_id == "float-window"
    )

    assert failed.status == "not_identified"
    assert failed.diagnostics == ("specification_periods_must_be_integers",)
