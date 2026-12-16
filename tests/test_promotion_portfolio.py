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
        "category_member_sku_ids": ("sku-17", "sku-18"),
        "outcome_unit": "units",
        "currency": "USD",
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
                    promoted_sku_units=(10.0 + (promoted_sku_lift if treated and post else 0.0)),
                    category_net_units=(100.0 + (category_net_lift if treated and post else 0.0)),
                    available=not stockout,
                    stockout_censored=stockout,
                    spillover_exposed=control_spillover and not treated,
                    promoted_sku_revenue=100.0
                    + (promoted_sku_lift * 10 if treated and post else 0.0),
                    category_net_revenue=1000.0
                    + (category_net_lift * 10 if treated and post else 0.0),
                    promoted_sku_contribution_margin=20.0
                    + (promoted_sku_lift * 2 if treated and post else 0.0),
                    category_net_contribution_margin=200.0
                    + (category_net_lift * 2 if treated and post else 0.0),
                    category_member_sku_ids=("sku-17", "sku-18"),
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
    assert result.promoted_sku_gross_revenue_lift == pytest.approx(50.0)
    assert result.category_net_revenue_lift == pytest.approx(0.0)
    assert result.promoted_sku_contribution_margin_lift == pytest.approx(10.0)
    assert result.category_net_contribution_margin_lift == pytest.approx(0.0)
    assert result.currency == "USD"
    assert result.category_member_sku_ids == ("sku-17", "sku-18")
    assert result.promoted_sku_revenue_confidence_interval is not None
    assert result.category_net_contribution_margin_confidence_interval is not None
    assert result.causal_claim_authorized is False


def test_category_net_effect_can_be_negative_despite_promoted_sku_gross_lift() -> None:
    result = estimate_promotion_portfolio_effects(
        panel(promoted_sku_lift=6.0, category_net_lift=-2.0),
        design(),
    )

    assert result.promoted_sku_gross_lift == pytest.approx(6.0)
    assert result.category_net_lift == pytest.approx(-2.0)
    assert result.promoted_sku_gross_revenue_lift == pytest.approx(60.0)
    assert result.category_net_revenue_lift == pytest.approx(-20.0)
    assert result.promoted_sku_contribution_margin_lift == pytest.approx(12.0)
    assert result.category_net_contribution_margin_lift == pytest.approx(-4.0)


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
    assert (
        first.promoted_sku_revenue_confidence_interval
        == second.promoted_sku_revenue_confidence_interval
    )
    assert (
        first.category_net_revenue_confidence_interval
        == second.category_net_revenue_confidence_interval
    )
    assert (
        first.promoted_sku_contribution_margin_confidence_interval
        == second.promoted_sku_contribution_margin_confidence_interval
    )
    assert (
        first.category_net_contribution_margin_confidence_interval
        == second.category_net_contribution_margin_confidence_interval
    )


def test_incomplete_panel_and_duplicate_unit_period_are_rejected() -> None:
    rows = list(panel())
    with pytest.raises(ValueError, match="complete balanced panel"):
        estimate_promotion_portfolio_effects(rows[:-1], design())

    with pytest.raises(ValueError, match="exactly one"):
        estimate_promotion_portfolio_effects((*panel(), panel()[0]), design())


def test_invalid_portfolio_design_contracts_are_rejected() -> None:
    for invalid_design, message in (
        (design(experiment_id=" "), "experiment_id"),
        (design(category_id=" "), "category_id"),
        (design(promoted_sku_id=" "), "promoted_sku_id"),
        (design(category_member_sku_ids=()), "category_member_sku_ids"),
        (design(category_member_sku_ids=("sku-18",)), "include the promoted SKU"),
        (design(category_member_sku_ids=("sku-17", "sku-17")), "unique"),
        (design(currency=" "), "currency"),
        (design(outcome_unit=" "), "outcome_unit"),
        (design(pre_periods=(0,)), "two pre-treatment"),
        (design(post_periods=(2,)), "two post-treatment"),
        (design(pre_periods=(1, 0)), "pre_periods must be sorted"),
        (design(post_periods=(3, 2)), "post_periods must be sorted"),
        (design(pre_periods=(0, 1, 3, 4), post_periods=(2, 5)), "must precede"),
        (design(pre_periods=(0, 1), post_periods=(1, 2)), "disjoint"),
        (design(min_units_per_arm=1), "integer >= 2"),
        (design(bootstrap_samples=99), "integer >= 100"),
        (design(confidence_level=1.0), "confidence_level"),
        (design(analysis_seed=-1), "analysis_seed"),
    ):
        with pytest.raises(ValueError, match=message):
            estimate_promotion_portfolio_effects(panel(), invalid_design)


def test_invalid_portfolio_observations_and_assignments_are_rejected() -> None:
    with pytest.raises(ValueError, match="at least one portfolio"):
        estimate_promotion_portfolio_effects((), design())

    invalid_rows = [
        (
            PromotionPortfolioObservation("", 0, True, 1.0, 1.0, True, False),
            "unit_id",
        ),
        (
            PromotionPortfolioObservation("unit-x", 99, True, 1.0, 1.0, True, False),
            "outside the declared",
        ),
        (
            PromotionPortfolioObservation("unit-x", 0.0, True, 1.0, 1.0, True, False),
            "outside the declared",
        ),
        (
            PromotionPortfolioObservation("unit-x", 0, 1, 1.0, 1.0, True, False),
            "treated must be boolean",
        ),
        (
            PromotionPortfolioObservation("unit-x", 0, True, 1.0, 1.0, 1, False),
            "availability and stockout",
        ),
        (
            PromotionPortfolioObservation("unit-x", 0, True, 1.0, 1.0, True, 0),
            "availability and stockout",
        ),
        (
            PromotionPortfolioObservation("unit-x", 0, True, 1.0, 1.0, True, False, 1),
            "spillover_exposed",
        ),
        (
            PromotionPortfolioObservation("unit-x", 0, True, float("nan"), 1.0, True, False),
            "finite and complete",
        ),
        (
            PromotionPortfolioObservation("unit-x", 0, True, True, 1.0, True, False),
            "finite and complete",
        ),
    ]
    for row, message in invalid_rows:
        with pytest.raises(ValueError, match=message):
            estimate_promotion_portfolio_effects((row,), design())

    changed = list(panel())
    last = changed[-1]
    changed[-1] = PromotionPortfolioObservation(
        last.unit_id,
        last.period,
        True,
        last.promoted_sku_units,
        last.category_net_units,
        last.available,
        last.stockout_censored,
        last.spillover_exposed,
        last.promoted_sku_revenue,
        last.category_net_revenue,
        last.promoted_sku_contribution_margin,
        last.category_net_contribution_margin,
        last.category_member_sku_ids,
    )
    with pytest.raises(ValueError, match="constant within each unit"):
        estimate_promotion_portfolio_effects(changed, design())


def test_category_membership_must_match_the_frozen_design() -> None:
    rows = list(panel())
    last = rows[-1]
    rows[-1] = PromotionPortfolioObservation(
        last.unit_id,
        last.period,
        last.treated,
        last.promoted_sku_units,
        last.category_net_units,
        last.available,
        last.stockout_censored,
        last.spillover_exposed,
        last.promoted_sku_revenue,
        last.category_net_revenue,
        last.promoted_sku_contribution_margin,
        last.category_net_contribution_margin,
        ("sku-17", "sku-19"),
    )
    with pytest.raises(ValueError, match="exactly match the frozen design"):
        estimate_promotion_portfolio_effects(rows, design())


def test_missing_revenue_or_margin_outcomes_fail_closed() -> None:
    rows = list(panel())
    last = rows[-1]
    rows[-1] = PromotionPortfolioObservation(
        last.unit_id,
        last.period,
        last.treated,
        last.promoted_sku_units,
        last.category_net_units,
        last.available,
        last.stockout_censored,
        last.spillover_exposed,
        None,
        last.category_net_revenue,
        last.promoted_sku_contribution_margin,
        last.category_net_contribution_margin,
        last.category_member_sku_ids,
    )
    result = estimate_promotion_portfolio_effects(rows, design())
    assert result.status == "not_identified"
    assert result.promoted_sku_gross_revenue_lift is None
    assert "revenue_or_contribution_margin_outcomes_missing" in result.diagnostics


def test_insufficient_independent_units_per_arm_are_rejected() -> None:
    treated_only = tuple(row for row in panel() if row.treated)
    with pytest.raises(ValueError, match="insufficient independent units"):
        estimate_promotion_portfolio_effects(treated_only, design())
