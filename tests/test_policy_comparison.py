from __future__ import annotations

import pytest

from demand_forecast_kit.inventory import InventoryScenario
from demand_forecast_kit.policy_comparison import InventoryPolicy, compare_inventory_policies


def test_policies_are_compared_on_identical_scenarios() -> None:
    scenarios = [
        InventoryScenario(
            scenario_id="sku-1-origin-1",
            lead_time_demand_quantiles={0.1: 2, 0.5: 5, 0.9: 10},
            realized_lead_time_demand=8,
            inventory_position=2,
        )
    ]
    reports = compare_inventory_policies(
        scenarios,
        {
            "baseline": InventoryPolicy(1, 1, 0.5, 5),
            "high-service": InventoryPolicy(9, 1, 2, 10),
        },
    )

    assert reports["baseline"].scenario_count == reports["high-service"].scenario_count == 1
    assert reports["high-service"].total_cost < reports["baseline"].total_cost
    assert reports["baseline"].scenarios[0].scenario_id == "sku-1-origin-1"


def test_policy_comparison_requires_two_named_policies() -> None:
    with pytest.raises(ValueError, match="at least two"):
        compare_inventory_policies(
            [],
            {"baseline": InventoryPolicy(1, 1, 1, 1)},
        )
    with pytest.raises(ValueError, match="must not be blank"):
        compare_inventory_policies(
            [],
            {" ": InventoryPolicy(1, 1, 1, 1), "candidate": InventoryPolicy(1, 1, 1, 1)},
        )



def _dated_scenarios(count: int = 30) -> list[InventoryScenario]:
    return [
        InventoryScenario(
            scenario_id=f"sku-1-origin-{index:03d}",
            lead_time_demand_quantiles={
                0.1: 2.0 * (1 + index % 4),
                0.5: 5.0 * (1 + index % 4),
                0.9: 10.0 * (1 + index % 4),
            },
            realized_lead_time_demand=float(4 + index % 8),
            inventory_position=2.0,
            lead_time_days=1 + index % 4,
        )
        for index in range(count)
    ]


def _scenario_policies() -> dict[str, InventoryPolicy]:
    return {
        "baseline": InventoryPolicy(1.0, 1.0, 0.5, 5.0, pack_size=1),
        "high-service": InventoryPolicy(9.0, 1.0, 2.0, 10.0, pack_size=2),
    }


def test_scenario_comparison_is_versioned_reproducible_and_reports_uncertainty() -> None:
    from demand_forecast_kit.policy_comparison import compare_replenishment_scenarios

    scenarios = _dated_scenarios()
    kwargs = {
        "scenarios": scenarios,
        "policies": _scenario_policies(),
        "source_kind": "simulated",
        "source_assumptions": ["Lead-time demand is generated from a fixed-seed fixture"],
        "seed": 41,
        "bootstrap_samples": 200,
    }

    first = compare_replenishment_scenarios(**kwargs)
    second = compare_replenishment_scenarios(**kwargs)

    assert first.schema_version == "1.0"
    assert first.comparison_id == first.input_fingerprint[:20]
    assert first.input_fingerprint == second.input_fingerprint
    assert first.output_fingerprint == second.output_fingerprint
    assert first.ranking == second.ranking
    assert first.scenario_count == len(scenarios)
    assert set(first.lead_time_days_distribution) == {1, 2, 3, 4}
    assert sum(first.lead_time_days_distribution.values()) == pytest.approx(1.0)
    assert tuple(item["scenario_id"] for item in first.scenario_manifest) == tuple(
        item.scenario_id for item in sorted(scenarios, key=lambda item: item.scenario_id)
    )
    assert first.policy_definitions["high-service"]["pack_size"] == 2
    assert first.source_kind == "simulated"
    assert first.policies["baseline"].report.scenario_count == len(scenarios)
    assert (
        first.policies["baseline"].average_cost_interval
        == second.policies["baseline"].average_cost_interval
    )
    for evaluation in first.policies.values():
        assert evaluation.average_cost_interval.lower <= evaluation.average_cost_interval.upper
        assert evaluation.fill_rate_interval.lower <= evaluation.fill_rate_interval.upper
        assert (
            evaluation.cycle_service_level_interval.lower
            <= evaluation.cycle_service_level_interval.upper
        )
        assert 0.0 <= evaluation.report.fill_rate <= 1.0
        assert 0.0 <= evaluation.report.cycle_service_level <= 1.0


def test_scenario_comparison_requires_evidence_for_observed_inputs() -> None:
    from demand_forecast_kit.policy_comparison import compare_replenishment_scenarios

    with pytest.raises(ValueError, match="evidence_reference"):
        compare_replenishment_scenarios(
            _dated_scenarios(),
            _scenario_policies(),
            source_kind="observed",
            source_assumptions=["Owner-verified inventory and demand observations"],
            seed=1,
            bootstrap_samples=100,
        )


def test_scenario_comparison_rejects_missing_lead_time_and_invalid_bootstrap() -> None:
    from demand_forecast_kit.policy_comparison import compare_replenishment_scenarios

    scenarios = _dated_scenarios()
    scenarios[0] = InventoryScenario(
        scenario_id="missing-lead-time",
        lead_time_demand_quantiles={0.1: 2.0, 0.5: 5.0, 0.9: 10.0},
        realized_lead_time_demand=4.0,
        inventory_position=2.0,
    )
    with pytest.raises(ValueError, match="positive lead_time_days"):
        compare_replenishment_scenarios(
            scenarios,
            _scenario_policies(),
            source_kind="simulated",
            source_assumptions=["Synthetic"],
            seed=1,
            bootstrap_samples=100,
        )
    with pytest.raises(ValueError, match="bootstrap_samples"):
        compare_replenishment_scenarios(
            _dated_scenarios(),
            _scenario_policies(),
            source_kind="simulated",
            source_assumptions=["Synthetic"],
            seed=1,
            bootstrap_samples=99,
        )


def test_scenario_comparison_supports_review_cadence_and_supplier_terms() -> None:
    from demand_forecast_kit.policy_comparison import compare_replenishment_scenarios

    scenario = InventoryScenario(
        scenario_id="periodic-supplier-a",
        lead_time_demand_quantiles={0.1: 2.0, 0.5: 4.0, 0.9: 8.0},
        realized_lead_time_demand=7.0,
        inventory_position=0.0,
        lead_time_days=2,
        protection_period_demand_quantiles={4: {0.1: 4.0, 0.5: 10.0, 0.9: 20.0}},
        realized_protection_period_demand={4: 18.0},
        supplier_id="supplier-a",
        max_order_quantity=24,
        capacity_source_kind="observed",
        capacity_evidence_reference="contract://supplier-a/capacity-v1",
    )
    supplier_terms = {
        "supplier-a": {
            "minimum_order_quantity": 17,
            "pack_size": 4,
            "evidence_reference": "contract://supplier-a/terms-v1",
            "source_kind": "contract",
        }
    }
    policies = {
        "periodic": InventoryPolicy(
            9.0,
            1.0,
            1.0,
            5.0,
            pack_size=6,
            review_period_days=2,
            safety_stock_multiplier=0.5,
            supplier_constraints=supplier_terms,
        ),
        "continuous": InventoryPolicy(
            9.0,
            1.0,
            1.0,
            5.0,
            pack_size=6,
            supplier_constraints=supplier_terms,
        ),
    }

    result = compare_replenishment_scenarios(
        [scenario],
        policies,
        source_kind="simulated",
        source_assumptions=["Demand is simulated; supplier terms and capacity are observed"],
        seed=7,
        bootstrap_samples=100,
    )

    periodic = result.policies["periodic"].report
    assert periodic.scenarios[0].realized_demand == 18.0
    assert periodic.total_ordered_units == 24
    assert periodic.capacity_limited_scenario_count == 0


def test_scenario_comparison_changes_fingerprint_when_inputs_change() -> None:
    from demand_forecast_kit.policy_comparison import compare_replenishment_scenarios

    common = {
        "scenarios": _dated_scenarios(),
        "policies": _scenario_policies(),
        "source_kind": "simulated",
        "source_assumptions": ["Synthetic fixed-seed fixture"],
        "seed": 5,
        "bootstrap_samples": 100,
    }
    baseline = compare_replenishment_scenarios(**common)
    changed = compare_replenishment_scenarios(
        **{**common, "source_assumptions": ["Different simulation assumption"]}
    )
    assert baseline.input_fingerprint != changed.input_fingerprint
    assert baseline.comparison_id != changed.comparison_id
