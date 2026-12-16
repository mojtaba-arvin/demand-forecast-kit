from __future__ import annotations

import pytest

from demand_forecast_kit.promotion_pull_forward import (
    PromotionPullForwardDesign,
    PromotionPullForwardObservation,
    estimate_promotion_pull_forward,
)


def design(**overrides: object) -> PromotionPullForwardDesign:
    values: dict[str, object] = {
        "experiment_id": "promotion-pull-forward-001",
        "outcome_name": "net_units",
        "outcome_unit": "units",
        "replenishment_cycle_rationale": (
            "Two weekly replenishment cycles cover the declared campaign and washout horizon."
        ),
        "pre_periods": (0, 1),
        "campaign_periods": (2, 3),
        "washout_periods": (4, 5),
        "min_units_per_arm": 10,
        "min_washout_periods": 2,
        "bootstrap_samples": 300,
        "analysis_seed": 29,
    }
    values.update(overrides)
    return PromotionPullForwardDesign(**values)  # type: ignore[arg-type]


def panel(
    *,
    campaign_lift: float = 5.0,
    washout_change: float = -5.0,
    stockout: bool = False,
    spillover: bool = False,
    concurrent: bool = False,
) -> tuple[PromotionPullForwardObservation, ...]:
    rows = []
    for unit in range(40):
        treated = unit < 20
        for period in range(6):
            campaign = period in (2, 3)
            washout = period in (4, 5)
            effect = (
                campaign_lift
                if treated and campaign
                else washout_change
                if treated and washout
                else 0.0
            )
            rows.append(
                PromotionPullForwardObservation(
                    unit_id=f"unit-{unit}",
                    period=period,
                    treated=treated,
                    outcome=100.0 + effect,
                    available=not stockout,
                    stockout_censored=stockout,
                    spillover_exposed=spillover and not treated,
                    concurrent_campaign=concurrent,
                )
            )
    return tuple(rows)


def test_pull_forward_reversal_offsets_immediate_campaign_lift() -> None:
    result = estimate_promotion_pull_forward(panel(), design())

    assert result.status == "computed_under_declared_diagnostics"
    assert result.campaign_window_effect == pytest.approx(5.0)
    assert result.washout_reversal_effect == pytest.approx(-5.0)
    assert result.cumulative_net_effect == pytest.approx(0.0)
    assert result.campaign_confidence_interval is not None
    assert result.washout_confidence_interval is not None
    assert result.cumulative_confidence_interval is not None
    assert result.causal_claim_authorized is False


def test_persistent_demand_remains_positive_over_full_horizon() -> None:
    result = estimate_promotion_pull_forward(
        panel(campaign_lift=5.0, washout_change=5.0),
        design(),
    )

    assert result.campaign_window_effect == pytest.approx(5.0)
    assert result.washout_reversal_effect == pytest.approx(5.0)
    assert result.cumulative_net_effect == pytest.approx(20.0)


def test_insufficient_washout_history_returns_incomplete_horizon_without_estimates() -> None:
    result = estimate_promotion_pull_forward(
        tuple(row for row in panel() if row.period < 5),
        design(washout_periods=(4,), min_washout_periods=2),
    )

    assert result.status == "incomplete_horizon"
    assert result.campaign_window_effect is None
    assert result.washout_reversal_effect is None
    assert result.cumulative_net_effect is None
    assert "insufficient_predeclared_washout_history" in result.diagnostics


def test_spillover_stockout_and_concurrent_campaign_fail_closed() -> None:
    for observations, diagnostic in (
        (panel(spillover=True), "control_units_exposed_to_cross_unit_spillover"),
        (panel(stockout=True), "stockout_censored_outcomes_require_separate_bounds"),
        (panel(concurrent=True), "concurrent_campaign_contamination"),
    ):
        result = estimate_promotion_pull_forward(observations, design())
        assert result.status == "not_identified"
        assert result.campaign_window_effect is None
        assert diagnostic in result.diagnostics


def test_availability_and_stockout_rates_are_reported() -> None:
    result = estimate_promotion_pull_forward(panel(stockout=True), design())

    assert result.treatment_availability_fraction == 0.0
    assert result.control_availability_fraction == 0.0
    assert result.treatment_stockout_censoring_fraction == 1.0
    assert result.control_stockout_censoring_fraction == 1.0


def test_cluster_bootstrap_is_deterministic() -> None:
    first = estimate_promotion_pull_forward(panel(), design())
    second = estimate_promotion_pull_forward(panel(), design())

    assert first.campaign_confidence_interval == second.campaign_confidence_interval
    assert first.washout_confidence_interval == second.washout_confidence_interval
    assert first.cumulative_confidence_interval == second.cumulative_confidence_interval


def test_incomplete_panel_and_duplicate_unit_period_are_rejected() -> None:
    rows = list(panel())
    with pytest.raises(ValueError, match="complete balanced panel"):
        estimate_promotion_pull_forward(rows[:-1], design())

    with pytest.raises(ValueError, match="exactly one"):
        estimate_promotion_pull_forward((*panel(), panel()[0]), design())


def test_empty_washout_window_returns_incomplete_horizon() -> None:
    result = estimate_promotion_pull_forward(
        tuple(row for row in panel() if row.period < 4),
        design(washout_periods=(), min_washout_periods=2),
    )

    assert result.status == "incomplete_horizon"
    assert result.cumulative_net_effect is None


def test_invalid_pull_forward_design_contracts_are_rejected() -> None:
    for invalid_design, message in (
        (design(experiment_id=" "), "experiment_id"),
        (design(outcome_name=" "), "outcome_name"),
        (design(outcome_unit=" "), "outcome_unit"),
        (design(replenishment_cycle_rationale=" "), "replenishment_cycle_rationale"),
        (design(pre_periods=(0,)), "two pre-treatment"),
        (design(campaign_periods=()), "campaign period"),
        (design(pre_periods=(1, 0)), "pre_periods must be sorted"),
        (design(campaign_periods=(3, 2)), "campaign_periods must be sorted"),
        (design(washout_periods=(5, 4)), "washout_periods must be sorted"),
        (design(pre_periods=(0, 1, 2, 4), campaign_periods=(2, 3)), "disjoint"),
        (
            design(
                pre_periods=(0, 1, 4, 5),
                campaign_periods=(3, 6),
                washout_periods=(7, 8),
            ),
            "precede",
        ),
        (design(campaign_periods=(2, 3), washout_periods=(3, 4)), "disjoint"),
        (design(min_units_per_arm=1), "integer >= 2"),
        (design(min_washout_periods=0), "integer >= 1"),
        (design(bootstrap_samples=99), "integer >= 100"),
        (design(confidence_level=1.0), "confidence_level"),
        (design(analysis_seed=-1), "analysis_seed"),
    ):
        with pytest.raises(ValueError, match=message):
            estimate_promotion_pull_forward(panel(), invalid_design)


def test_invalid_pull_forward_observations_and_assignments_are_rejected() -> None:
    with pytest.raises(ValueError, match="at least one pull-forward"):
        estimate_promotion_pull_forward((), design())

    invalid_rows = [
        (
            PromotionPullForwardObservation("", 0, True, 1.0, True, False),
            "unit_id",
        ),
        (
            PromotionPullForwardObservation("unit-x", 99, True, 1.0, True, False),
            "outside the declared",
        ),
        (
            PromotionPullForwardObservation("unit-x", 0.0, True, 1.0, True, False),
            "outside the declared",
        ),
        (
            PromotionPullForwardObservation("unit-x", 0, 1, 1.0, True, False),
            "treated must be boolean",
        ),
        (
            PromotionPullForwardObservation("unit-x", 0, True, 1.0, 1, False),
            "flags must be boolean",
        ),
        (
            PromotionPullForwardObservation("unit-x", 0, True, 1.0, True, 0),
            "flags must be boolean",
        ),
        (
            PromotionPullForwardObservation("unit-x", 0, True, 1.0, True, False, 1),
            "flags must be boolean",
        ),
        (
            PromotionPullForwardObservation("unit-x", 0, True, 1.0, True, False, False, 1),
            "flags must be boolean",
        ),
        (
            PromotionPullForwardObservation("unit-x", 0, True, float("nan"), True, False),
            "finite and complete",
        ),
        (
            PromotionPullForwardObservation("unit-x", 0, True, True, True, False),
            "finite and complete",
        ),
    ]
    for row, message in invalid_rows:
        with pytest.raises(ValueError, match=message):
            estimate_promotion_pull_forward((row,), design())

    changed = list(panel())
    last = changed[-1]
    changed[-1] = PromotionPullForwardObservation(
        last.unit_id,
        last.period,
        True,
        last.outcome,
        last.available,
        last.stockout_censored,
        last.spillover_exposed,
        last.concurrent_campaign,
    )
    with pytest.raises(ValueError, match="constant within each unit"):
        estimate_promotion_pull_forward(changed, design())


def test_replenishment_cycle_rationale_is_retained_in_the_design_and_result() -> None:
    rationale = "Four-week replenishment cadence; the washout spans one full cycle."
    frozen_design = design(replenishment_cycle_rationale=rationale)
    assert frozen_design.replenishment_cycle_rationale == rationale
    result = estimate_promotion_pull_forward(panel(), frozen_design)
    assert result.replenishment_cycle_rationale == rationale


def test_insufficient_independent_units_per_arm_are_rejected() -> None:
    treated_only = tuple(row for row in panel() if row.treated)
    with pytest.raises(ValueError, match="insufficient independent units"):
        estimate_promotion_pull_forward(treated_only, design())
