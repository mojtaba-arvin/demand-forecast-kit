# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
import pytest

from demand_forecast_kit.inventory import InventoryScenario, evaluate_inventory_policy


def _scenario(
    scenario_id: str,
    *,
    actual: float,
    inventory: float = 0.0,
) -> InventoryScenario:
    return InventoryScenario(
        scenario_id=scenario_id,
        lead_time_demand_quantiles={0.1: 5.0, 0.5: 10.0, 0.9: 15.0},
        realized_lead_time_demand=actual,
        inventory_position=inventory,
    )


def test_evaluation_reports_cost_service_and_fill_rate() -> None:
    report = evaluate_inventory_policy(
        [_scenario("short", actual=20), _scenario("balanced", actual=10)],
        underage_cost=9,
        overage_cost=1,
        holding_cost_per_unit=2,
        shortage_cost_per_unit=5,
    )
    assert report.scenario_count == 2
    assert report.total_ordered_units == 30
    assert report.total_shortage_units == 5
    assert report.total_ending_inventory == 5
    assert report.total_holding_cost == 10
    assert report.total_shortage_cost == 25
    assert report.total_cost == 35
    assert report.fill_rate == pytest.approx(25 / 30)
    assert report.cycle_service_level == pytest.approx(0.5)
    assert report.average_cost_per_scenario == pytest.approx(17.5)


def test_inventory_position_includes_existing_supply_before_order() -> None:
    report = evaluate_inventory_policy(
        [_scenario("covered", actual=12, inventory=12)],
        underage_cost=9,
        overage_cost=1,
        holding_cost_per_unit=1,
        shortage_cost_per_unit=4,
    )
    assert report.scenarios[0].recommendation.quantity == 3
    assert report.scenarios[0].available_supply == 15
    assert report.scenarios[0].ending_inventory == 3
    assert report.total_ordered_units == 3


def test_no_demand_has_defined_perfect_fill_rate() -> None:
    report = evaluate_inventory_policy(
        [_scenario("zero", actual=0)],
        underage_cost=1,
        overage_cost=1,
        holding_cost_per_unit=0,
        shortage_cost_per_unit=3,
    )
    assert report.fill_rate == 1.0
    assert report.cycle_service_level == 1.0


def test_duplicate_scenario_ids_are_rejected() -> None:
    scenario = _scenario("same", actual=2)
    with pytest.raises(ValueError, match="duplicate"):
        evaluate_inventory_policy(
            [scenario, scenario],
            underage_cost=1,
            overage_cost=1,
            holding_cost_per_unit=0,
            shortage_cost_per_unit=1,
        )


@pytest.mark.parametrize("actual", [-1.0, float("inf"), float("nan")])
def test_invalid_realized_demand_is_rejected(actual: float) -> None:
    with pytest.raises(ValueError, match="realized lead-time demand"):
        evaluate_inventory_policy(
            [_scenario("bad", actual=actual)],
            underage_cost=1,
            overage_cost=1,
            holding_cost_per_unit=0,
            shortage_cost_per_unit=1,
        )


@pytest.mark.parametrize("cost", [-1.0, float("inf"), float("nan")])
def test_invalid_realized_cost_is_rejected(cost: float) -> None:
    with pytest.raises(ValueError, match="finite and non-negative"):
        evaluate_inventory_policy(
            [_scenario("bad-cost", actual=1)],
            underage_cost=1,
            overage_cost=1,
            holding_cost_per_unit=cost,
            shortage_cost_per_unit=1,
        )


def test_empty_scenarios_are_rejected() -> None:
    with pytest.raises(ValueError, match="at least one"):
        evaluate_inventory_policy(
            [],
            underage_cost=1,
            overage_cost=1,
            holding_cost_per_unit=0,
            shortage_cost_per_unit=1,
        )


def test_periodic_review_uses_protection_period_and_supplier_constraints() -> None:
    scenario = InventoryScenario(
        scenario_id="periodic-1",
        lead_time_demand_quantiles={0.1: 2.0, 0.5: 4.0, 0.9: 8.0},
        realized_lead_time_demand=7.0,
        inventory_position=0.0,
        lead_time_days=2,
        protection_period_demand_quantiles={4: {0.1: 4.0, 0.5: 10.0, 0.9: 20.0}},
        realized_protection_period_demand={4: 18.0},
        supplier_id="supplier-a",
    )
    report = evaluate_inventory_policy(
        [scenario],
        underage_cost=9.0,
        overage_cost=1.0,
        holding_cost_per_unit=1.0,
        shortage_cost_per_unit=5.0,
        pack_size=6,
        review_period_days=2,
        safety_stock_multiplier=0.5,
        supplier_constraints={
            "supplier-a": {
                "minimum_order_quantity": 17,
                "pack_size": 4,
                "evidence_reference": "contract://supplier-a/terms-v1",
            }
        },
    )

    assert report.scenarios[0].recommendation.target_stock_level == pytest.approx(15.0)
    assert report.scenarios[0].recommendation.quantity == 24
    assert report.scenarios[0].realized_demand == 18.0


def test_periodic_review_rejects_missing_protection_period_data() -> None:
    with pytest.raises(ValueError, match="lacks observed/forecast protection-period data"):
        evaluate_inventory_policy(
            [
                InventoryScenario(
                    scenario_id="missing-period",
                    lead_time_demand_quantiles={0.1: 5.0, 0.5: 10.0, 0.9: 15.0},
                    realized_lead_time_demand=8.0,
                    inventory_position=0.0,
                    lead_time_days=2,
                )
            ],
            underage_cost=9.0,
            overage_cost=1.0,
            holding_cost_per_unit=1.0,
            shortage_cost_per_unit=5.0,
            review_period_days=3,
        )


def test_supplier_constraints_reject_missing_supplier_identity_or_terms() -> None:
    with pytest.raises(ValueError, match="supplier_id"):
        evaluate_inventory_policy(
            [_scenario("missing-supplier", actual=8)],
            underage_cost=9.0,
            overage_cost=1.0,
            holding_cost_per_unit=1.0,
            shortage_cost_per_unit=5.0,
            supplier_constraints={
                "supplier-a": {
                    "minimum_order_quantity": 10,
                    "pack_size": 2,
                    "evidence_reference": "contract://supplier-a/v1",
                }
            },
        )


def test_periodic_review_rejects_invalid_lead_time_and_realized_horizon_demand() -> None:
    base = InventoryScenario(
        scenario_id="invalid-period",
        lead_time_demand_quantiles={0.1: 2.0, 0.5: 4.0, 0.9: 8.0},
        realized_lead_time_demand=4.0,
        inventory_position=0.0,
        lead_time_days=0,
        protection_period_demand_quantiles={2: {0.1: 2.0, 0.5: 4.0, 0.9: 8.0}},
        realized_protection_period_demand={2: 4.0},
    )
    with pytest.raises(ValueError, match="positive scenario lead_time_days"):
        evaluate_inventory_policy(
            [base],
            underage_cost=1.0,
            overage_cost=1.0,
            holding_cost_per_unit=1.0,
            shortage_cost_per_unit=1.0,
            review_period_days=2,
        )

    invalid_actual = InventoryScenario(
        scenario_id="invalid-period-actual",
        lead_time_demand_quantiles=base.lead_time_demand_quantiles,
        realized_lead_time_demand=base.realized_lead_time_demand,
        inventory_position=base.inventory_position,
        lead_time_days=1,
        protection_period_demand_quantiles={3: {0.1: 2.0, 0.5: 4.0, 0.9: 8.0}},
        realized_protection_period_demand={3: float("nan")},
    )
    with pytest.raises(ValueError, match="realized protection-period demand"):
        evaluate_inventory_policy(
            [invalid_actual],
            underage_cost=1.0,
            overage_cost=1.0,
            holding_cost_per_unit=1.0,
            shortage_cost_per_unit=1.0,
            review_period_days=2,
        )


@pytest.mark.parametrize(
    ("scenario_id", "inventory_position", "message"),
    [
        ("", 0.0, "scenario_id"),
        ("infinite-position", float("inf"), "inventory_position"),
    ],
)
def test_inventory_scenarios_reject_blank_ids_and_non_finite_positions(
    scenario_id: str, inventory_position: float, message: str
) -> None:
    scenario = InventoryScenario(
        scenario_id=scenario_id,
        lead_time_demand_quantiles={0.1: 2.0, 0.5: 4.0, 0.9: 8.0},
        realized_lead_time_demand=4.0,
        inventory_position=inventory_position,
    )
    with pytest.raises(ValueError, match=message):
        evaluate_inventory_policy(
            [scenario],
            underage_cost=1.0,
            overage_cost=1.0,
            holding_cost_per_unit=1.0,
            shortage_cost_per_unit=1.0,
        )


def test_supplier_constraints_reject_missing_terms_unknown_supplier_and_incomplete_terms() -> None:
    scenario = InventoryScenario(
        scenario_id="supplier-a",
        lead_time_demand_quantiles={0.1: 2.0, 0.5: 4.0, 0.9: 8.0},
        realized_lead_time_demand=4.0,
        inventory_position=0.0,
        supplier_id="supplier-a",
    )
    common = {
        "underage_cost": 1.0,
        "overage_cost": 1.0,
        "holding_cost_per_unit": 1.0,
        "shortage_cost_per_unit": 1.0,
    }
    with pytest.raises(ValueError, match="supplier terms are required"):
        evaluate_inventory_policy([scenario], **common)
    with pytest.raises(ValueError, match="missing supplier constraints"):
        evaluate_inventory_policy(
            [scenario],
            **common,
            supplier_constraints={
                "supplier-b": {
                    "minimum_order_quantity": 1,
                    "pack_size": 1,
                    "evidence_reference": "contract://supplier-b/v1",
                }
            },
        )
    with pytest.raises(ValueError, match="incomplete or invalid"):
        evaluate_inventory_policy(
            [scenario],
            **common,
            supplier_constraints={
                "supplier-a": {
                    "minimum_order_quantity": 1,
                    "pack_size": 1,
                    "evidence_reference": "",
                }
            },
        )



def test_order_capacity_limits_recommendation_and_reports_binding_constraint() -> None:
    scenario = InventoryScenario(
        scenario_id="capacity-limited",
        lead_time_demand_quantiles={0.1: 2.0, 0.5: 5.0, 0.9: 10.0},
        realized_lead_time_demand=8.0,
        inventory_position=0.0,
        max_order_quantity=4,
        capacity_source_kind="simulated",
    )
    report = evaluate_inventory_policy(
        [scenario],
        underage_cost=9.0,
        overage_cost=1.0,
        holding_cost_per_unit=1.0,
        shortage_cost_per_unit=5.0,
        pack_size=2,
    )

    decision = report.scenarios[0]
    assert decision.recommendation.quantity == 4
    assert decision.capacity_limited is True
    assert decision.capacity_limit_units == 4
    assert decision.shortage_units == 4.0
    assert report.capacity_limited_scenario_count == 1


def test_observed_capacity_requires_traceable_evidence() -> None:
    scenario = InventoryScenario(
        scenario_id="unproven-capacity",
        lead_time_demand_quantiles={0.1: 2.0, 0.5: 5.0, 0.9: 10.0},
        realized_lead_time_demand=8.0,
        inventory_position=0.0,
        max_order_quantity=4,
        capacity_source_kind="observed",
    )
    with pytest.raises(ValueError, match="capacity_evidence_reference"):
        evaluate_inventory_policy(
            [scenario],
            underage_cost=9.0,
            overage_cost=1.0,
            holding_cost_per_unit=1.0,
            shortage_cost_per_unit=5.0,
        )


def test_order_capacity_must_respect_supplier_minimum_and_pack_multiple() -> None:
    scenario = InventoryScenario(
        scenario_id="capacity-below-moq",
        lead_time_demand_quantiles={0.1: 2.0, 0.5: 5.0, 0.9: 10.0},
        realized_lead_time_demand=8.0,
        inventory_position=0.0,
        supplier_id="supplier-a",
        max_order_quantity=10,
        capacity_source_kind="observed",
        capacity_evidence_reference="capacity://supplier-a/v1",
    )
    with pytest.raises(ValueError, match="capacity cannot satisfy supplier minimum"):
        evaluate_inventory_policy(
            [scenario],
            underage_cost=9.0,
            overage_cost=1.0,
            holding_cost_per_unit=1.0,
            shortage_cost_per_unit=5.0,
            pack_size=6,
            supplier_constraints={
                "supplier-a": {
                    "minimum_order_quantity": 12,
                    "pack_size": 4,
                    "evidence_reference": "contract://supplier-a/terms-v1",
                }
            },
        )
