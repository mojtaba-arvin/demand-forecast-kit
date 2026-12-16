from __future__ import annotations

import pytest

from demand_forecast_kit.promotion_portfolio import (
    PromotionPortfolioDesign,
    PromotionPortfolioObservation,
    estimate_promotion_portfolio_effects,
)


def design(**overrides: object) -> PromotionPortfolioDesign:
    values: dict[str, object] = {
        "experiment_id": "promo-category-001",
        "category_id": "category-17",
        "promoted_sku_id": "sku-17",
        "outcome_unit": "units",
        "pre_periods": (0, 1),
        "post_periods": (2, 3),
        "min_units_per_arm": 10,
        "bootstrap_samples": 300,
        "analysis_seed": 23,
    }
    values.update(overrides)
    return PromotionPortfolioDesign(**values)  # type: ignore[arg-type]


def panel(
    *,
    promoted_sku_lift: float = 5.0,
    category_net_lift: float = 0.0,
    control_spillover: bool = False,
    stockout: bool = False,
) -> tuple[PromotionPortfolioObservation, ...]:
    rows = []
    for unit in range(40):
        treated = unit < 20
        for period in range(4):
            post = period >= 2
            rows.append(
                PromotionPortfolioObservation(
                    unit_id=f"unit-{unit}",
                    period=period,
                    treated=treated,
                    promoted_sku_units=(
                        10.0 + (promoted_sku_lift if treated and post else 0.0)
                    ),
                    category_net_units=(
                        100.0 + (category_net_lift if treated and post else 0.0)
                    ),
                    available=not stockout,
                    stockout_censored=stockout,
                    spillover_exposed=control_spillover and not treated,
                )
            )
    return tuple(rows)


def test_reports_promoted_sku_gross_lift_and_category_net_lift_separately() -> None:
    result = estimate_promotion_portfolio_effects(panel(), design())

    assert result.status == "computed_under_declared_diagnostics"
    assert result.promoted_sku_gross_lift == pytest.approx(5.0)
    assert result.category_net_lift == pytest.approx(0.0)
    assert result.category_minus_promoted_sku_lift == pytest.approx(-5.0)
    assert result.promoted_sku_confidence_interval is not None
    assert result.category_net_confidence_interval is not None
    assert result.causal_claim_authorized is False


def test_category_net_effect_can_be_negative_despite_promoted_sku_gross_lift() -> None:
    result = estimate_promotion_portfolio_effects(
        panel(promoted_sku_lift=6.0, category_net_lift=-2.0),
        design(),
    )

    assert result.promoted_sku_gross_lift == pytest.approx(6.0)
    assert result.category_net_lift == pytest.approx(-2.0)


def test_cross_unit_spillover_fails_closed_without_estimates() -> None:
    result = estimate_promotion_portfolio_effects(
        panel(control_spillover=True),
        design(),
    )

    assert result.status == "not_identified"
    assert result.promoted_sku_gross_lift is None
    assert result.category_net_lift is None
    assert "control_units_exposed_to_cross_unit_spillover" in result.diagnostics


def test_stockout_censoring_fails_closed_and_reports_availability() -> None:
    result = estimate_promotion_portfolio_effects(panel(stockout=True), design())

    assert result.status == "not_identified"
    assert result.promoted_sku_gross_lift is None
    assert result.treatment_availability_fraction == 0.0
    assert result.control_availability_fraction == 0.0
    assert result.treatment_stockout_censoring_fraction == 1.0
    assert "stockout_censored_outcomes_require_separate_bounds" in result.diagnostics


def test_bootstrap_is_deterministic_for_both_estimands() -> None:
    first = estimate_promotion_portfolio_effects(panel(), design())
    second = estimate_promotion_portfolio_effects(panel(), design())

    assert first.promoted_sku_confidence_interval == second.promoted_sku_confidence_interval
    assert first.category_net_confidence_interval == second.category_net_confidence_interval


def test_incomplete_panel_and_duplicate_unit_period_are_rejected() -> None:
    rows = list(panel())
    with pytest.raises(ValueError, match="complete balanced panel"):
        estimate_promotion_portfolio_effects(rows[:-1], design())

    with pytest.raises(ValueError, match="exactly one"):
        estimate_promotion_portfolio_effects((*panel(), panel()[0]), design())
