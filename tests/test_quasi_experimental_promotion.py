from __future__ import annotations

import pytest

from demand_forecast_kit.quasi_experimental_promotion import (
    DifferenceInDifferencesDesign,
    PromotionPanelObservation,
    estimate_difference_in_differences,
)


def design(
    *,
    max_pretrend_slope_difference: float = 0.5,
    max_placebo_effect: float = 1.0,
    min_units_per_arm: int = 10,
    pre_periods: tuple[int, ...] = (0, 1, 2, 3),
    post_periods: tuple[int, ...] = (4, 5),
) -> DifferenceInDifferencesDesign:
    return DifferenceInDifferencesDesign(
        experiment_id="did-promotion-001",
        pre_periods=pre_periods,
        post_periods=post_periods,
        max_pretrend_slope_difference=max_pretrend_slope_difference,
        max_placebo_effect=max_placebo_effect,
        min_units_per_arm=min_units_per_arm,
        bootstrap_samples=300,
        analysis_seed=19,
    )


def panel(
    *,
    treated_trend_delta: float = 0.0,
    effect: float = 5.0,
    treatment_level_shift: float = 0.0,
    treated_pre_placebo_shift: float = 0.0,
) -> tuple[PromotionPanelObservation, ...]:
    rows = []
    for unit in range(60):
        treated = unit < 30
        unit_offset = float(unit % 7) / 10.0
        for period in range(6):
            trend = 2.0 * period
            pretrend = treated_trend_delta * period if treated else 0.0
            level_shift = treatment_level_shift if treated else 0.0
            placebo_shift = (
                treated_pre_placebo_shift if treated and period in (2, 3) else 0.0
            )
            treatment_effect = effect if treated and period >= 4 else 0.0
            rows.append(
                PromotionPanelObservation(
                    unit_id=f"unit-{unit}",
                    period=period,
                    treated=treated,
                    outcome=(
                        100.0
                        + unit_offset
                        + trend
                        + pretrend
                        + level_shift
                        + placebo_shift
                        + treatment_effect
                    ),
                )
            )
    return tuple(rows)


def test_did_recovers_known_effect_and_cluster_bootstrap_is_reproducible() -> None:
    result = estimate_difference_in_differences(panel(), design())
    repeated = estimate_difference_in_differences(panel(), design())

    assert result.status == "identified_under_declared_diagnostics"
    assert result.causal_estimate == pytest.approx(5.0)
    assert result.confidence_interval == repeated.confidence_interval
    assert result.confidence_interval is not None
    assert result.confidence_interval[0] <= 5.0 <= result.confidence_interval[1]
    assert result.treatment_units == 30
    assert result.control_units == 30
    assert result.pretrend_slope_difference == pytest.approx(0.0)
    assert result.placebo_effect == pytest.approx(0.0)


def test_material_pretrend_violation_returns_not_identified_without_estimate() -> None:
    result = estimate_difference_in_differences(
        panel(treated_trend_delta=2.0),
        design(max_pretrend_slope_difference=0.25, max_placebo_effect=0.5),
    )

    assert result.status == "not_identified"
    assert result.causal_estimate is None
    assert result.confidence_interval is None
    assert "pretrend_slope_difference_exceeds_predeclared_tolerance" in result.diagnostics


def test_insufficient_arm_size_returns_not_identified() -> None:
    observations = tuple(row for row in panel() if int(row.unit_id.split("-")[1]) < 15)
    result = estimate_difference_in_differences(observations, design(min_units_per_arm=10))

    assert result.status == "not_identified"
    assert result.causal_estimate is None
    assert "insufficient_independent_units_per_arm" in result.diagnostics


def test_disjoint_pre_treatment_support_returns_not_identified() -> None:
    result = estimate_difference_in_differences(
        panel(treatment_level_shift=100.0),
        design(min_common_support_fraction=0.5),
    )

    assert result.status == "not_identified"
    assert result.causal_estimate is None
    assert result.confidence_interval is None
    assert "common_support_below_predeclared_fraction" in result.diagnostics
    assert result.common_support_treatment_fraction == 0.0
    assert result.common_support_control_fraction == 0.0


def test_pre_treatment_placebo_failure_returns_not_identified() -> None:
    result = estimate_difference_in_differences(
        panel(treated_pre_placebo_shift=2.0),
        design(max_pretrend_slope_difference=10.0, max_placebo_effect=0.1),
    )

    assert result.status == "not_identified"
    assert result.causal_estimate is None
    assert result.confidence_interval is None
    assert "pre_treatment_placebo_exceeds_predeclared_tolerance" in result.diagnostics


def test_incomplete_panel_and_duplicate_unit_period_are_rejected() -> None:
    rows = list(panel())
    with pytest.raises(ValueError, match="complete balanced panel"):
        estimate_difference_in_differences(rows[:-1], design())

    with pytest.raises(ValueError, match="exactly one"):
        estimate_difference_in_differences((*panel(), panel()[0]), design())


def test_insufficient_preperiod_history_is_rejected() -> None:
    with pytest.raises(ValueError, match="four pre-treatment"):
        estimate_difference_in_differences(
            panel(),
            design(pre_periods=(0, 1, 2), post_periods=(3, 4, 5)),
        )
