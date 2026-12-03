from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from demand_forecast_kit.inventory import InventoryScenario
from demand_forecast_kit.policy_optimization import optimize_replenishment_policy
from demand_forecast_kit.policy_registry import ReplenishmentPolicyRegistry


def _scenario(index: int) -> tuple[datetime, InventoryScenario]:
    day = datetime(2026, 1, 1, tzinfo=UTC) + timedelta(days=index)
    return (
        day,
        InventoryScenario(
            scenario_id=f"origin-{index:03d}",
            lead_time_demand_quantiles={0.1: 5.0, 0.5: 10.0, 0.9: 18.0},
            realized_lead_time_demand=float(8 + (index % 9)),
            inventory_position=4.0,
        ),
    )


def _registry(tmp_path: object) -> ReplenishmentPolicyRegistry:
    registry = ReplenishmentPolicyRegistry(tmp_path / "policies.sqlite")
    registry.register_policy(
        "tenant-a",
        "service-level",
        "v1",
        {
            "policy_type": "newsvendor",
            "underage_cost": 9.0,
            "overage_cost": 1.0,
            "pack_size": 2,
        },
    )
    registry.activate("tenant-a", "service-level", "v1", expected_active_version=None)
    return registry


def test_optimizer_registers_deterministic_candidate_without_activation(tmp_path) -> None:
    registry = _registry(tmp_path)
    scenarios = [_scenario(index) for index in range(60)]
    kwargs = {
        "registry": registry,
        "tenant_id": "tenant-a",
        "policy_id": "service-level",
        "dated_scenarios": scenarios,
        "underage_costs": [2.0, 5.0, 9.0, 15.0],
        "overage_costs": [1.0, 2.0],
        "pack_sizes": [1, 2, 4],
        "holding_cost_per_unit": 1.0,
        "shortage_cost_per_unit": 5.0,
        "seed": 42,
        "max_candidates": 8,
        "bootstrap_samples": 200,
        "source_kind": "simulated",
        "source_assumptions": ["Lead-time delay is simulator-defined"],
    }

    first = optimize_replenishment_policy(**kwargs)
    second = optimize_replenishment_policy(**kwargs)

    assert first["candidate_policy_version"] == second["candidate_policy_version"]
    assert first["dataset_fingerprint"] == second["dataset_fingerprint"]
    assert first["candidate_count"] == 8
    assert first["candidate_count_outside_quantile_support"] == 3
    assert first["holdout_scenario_count"] == 12
    assert 0.0 <= first["holdout_candidate_fill_rate"] <= 1.0
    assert 0.0 <= first["holdout_baseline_fill_rate"] <= 1.0
    assert 0.0 <= first["holdout_candidate_cycle_service_level"] <= 1.0
    assert 0.0 <= first["holdout_baseline_cycle_service_level"] <= 1.0
    assert first["activation_performed"] is False
    assert first["empirical_improvement_claim_allowed"] is False
    assert first["activated"] is False
    assert registry.get_active("tenant-a", "service-level").policy_version == "v1"
    assert (
        registry.get_policy(
            "tenant-a", "service-level", first["candidate_policy_version"]
        ).definition_sha256
        == first["candidate_definition_sha256"]
    )


def test_optimizer_is_tenant_scoped_and_requires_active_baseline(tmp_path) -> None:
    registry = _registry(tmp_path)
    with pytest.raises(ValueError, match="active baseline"):
        optimize_replenishment_policy(
            registry,
            tenant_id="tenant-b",
            policy_id="service-level",
            dated_scenarios=[_scenario(index) for index in range(60)],
            underage_costs=[5.0],
            overage_costs=[1.0],
            pack_sizes=[1],
            holding_cost_per_unit=1.0,
            shortage_cost_per_unit=5.0,
            seed=1,
            source_kind="observed",
            source_assumptions=["Source events are owner-verified"],
            evidence_reference="test://tenant-b",
        )


def test_optimizer_rejects_naive_timestamps_and_empty_assumptions(tmp_path) -> None:
    registry = _registry(tmp_path)
    scenarios = [_scenario(index) for index in range(60)]
    naive = list(scenarios)
    naive[0] = (datetime(2026, 1, 1), scenarios[0][1])
    kwargs = {
        "registry": registry,
        "tenant_id": "tenant-a",
        "policy_id": "service-level",
        "dated_scenarios": naive,
        "underage_costs": [5.0],
        "overage_costs": [1.0],
        "pack_sizes": [1],
        "holding_cost_per_unit": 1.0,
        "shortage_cost_per_unit": 5.0,
        "seed": 1,
        "source_kind": "observed",
        "source_assumptions": ["Owner-verified observed inventory records"],
        "evidence_reference": "test://dataset",
    }
    with pytest.raises(ValueError, match="timezone-aware"):
        optimize_replenishment_policy(**kwargs)
    kwargs["dated_scenarios"] = scenarios
    kwargs["source_assumptions"] = []
    with pytest.raises(ValueError, match="source_assumptions"):
        optimize_replenishment_policy(**kwargs)


def test_observed_scenarios_require_traceable_evidence_reference(tmp_path) -> None:
    registry = _registry(tmp_path)
    with pytest.raises(ValueError, match="evidence_reference"):
        optimize_replenishment_policy(
            registry,
            tenant_id="tenant-a",
            policy_id="service-level",
            dated_scenarios=[_scenario(index) for index in range(60)],
            underage_costs=[5.0],
            overage_costs=[1.0],
            pack_sizes=[1],
            holding_cost_per_unit=1.0,
            shortage_cost_per_unit=5.0,
            seed=1,
            source_kind="observed",
            source_assumptions=["Owner-verified observed inventory records"],
        )


def test_optimizer_models_periodic_review_and_supplier_constraints(tmp_path) -> None:
    registry = ReplenishmentPolicyRegistry(tmp_path / "periodic-policies.sqlite")
    baseline = {
        "schema_version": 2,
        "policy_type": "newsvendor",
        "underage_cost": 9.0,
        "overage_cost": 1.0,
        "pack_size": 6,
        "supplier_pack_size": 6,
        "supplier_moq": 12,
        "supplier_constraint_reference": "vendor-contract:v1",
        "review_period_days": 7,
        "safety_stock_multiplier": 1.0,
    }
    registry.register_policy("tenant-a", "periodic", "v1", baseline)
    registry.activate("tenant-a", "periodic", "v1", expected_active_version=None)
    scenarios = [
        (
            datetime(2026, 1, 1, tzinfo=UTC) + timedelta(days=index),
            InventoryScenario(
                scenario_id=f"periodic-{index:03d}",
                lead_time_demand_quantiles={0.1: 10.0, 0.5: 20.0, 0.9: 40.0},
                realized_lead_time_demand=float(15 + index % 10),
                inventory_position=8.0,
                lead_time_days=3,
                protection_period_days=10,
            ),
        )
        for index in range(60)
    ]
    report = optimize_replenishment_policy(
        registry,
        tenant_id="tenant-a",
        policy_id="periodic",
        dated_scenarios=scenarios,
        underage_costs=[9.0],
        overage_costs=[1.0],
        pack_sizes=None,
        supplier_pack_sizes=[6],
        supplier_moqs=[12, 18],
        supplier_constraint_reference="assumption:vendor-contract:v1",
        review_period_days_values=[7],
        safety_stock_multipliers=[0.5, 1.0],
        holding_cost_per_unit=1.0,
        shortage_cost_per_unit=5.0,
        seed=7,
        max_candidates=10,
        bootstrap_samples=200,
        source_kind="simulated",
        source_assumptions=["Demand quantiles cover lead time plus the seven-day review period", "Supplier MOQ and pack size are simulated assumptions"],
    )
    assert report["schema_version"] == 2
    assert report["candidate_parameters"]["review_period_days"] == 7
    assert report["candidate_parameters"]["supplier_pack_size"] == 6
    assert report["candidate_parameters"]["supplier_moq"] in {12, 18}
    assert report["supplier_constraint_source_kind"] == "assumed"
    assert report["empirical_improvement_claim_allowed"] is False
    assert report["candidate_count"] == 4
    assert report["candidate_count_infeasible_constraints"] == 0
    candidate = registry.get_policy("tenant-a", "periodic", report["candidate_policy_version"])
    assert candidate.definition["supplier_pack_size"] == 6
    assert candidate.definition["supplier_constraint_reference"] == "assumption:vendor-contract:v1"
    assert candidate.definition["review_period_days"] == 7


def test_optimizer_rejects_infeasible_review_period_search_and_missing_supplier_evidence(
    tmp_path,
) -> None:
    registry = _registry(tmp_path)
    scenarios = [_scenario(index) for index in range(60)]
    with pytest.raises(ValueError, match="protection-period"):
        optimize_replenishment_policy(
            registry,
            tenant_id="tenant-a",
            policy_id="service-level",
            dated_scenarios=scenarios,
            underage_costs=[9.0],
            overage_costs=[1.0],
            pack_sizes=[1],
            review_period_days_values=[7],
            holding_cost_per_unit=1.0,
            shortage_cost_per_unit=5.0,
            seed=1,
            source_kind="simulated",
            source_assumptions=["Review-period demand is not supplied"],
        )
    with pytest.raises(ValueError, match="supplier_constraint_reference"):
        optimize_replenishment_policy(
            registry,
            tenant_id="tenant-a",
            policy_id="service-level",
            dated_scenarios=scenarios,
            underage_costs=[9.0],
            overage_costs=[1.0],
            pack_sizes=None,
            supplier_pack_sizes=[6],
            holding_cost_per_unit=1.0,
            shortage_cost_per_unit=5.0,
            seed=1,
            source_kind="simulated",
            source_assumptions=["Supplier pack evidence omitted"],
        )


def test_optimizer_rejects_unbounded_raw_candidate_cartesian_product(tmp_path) -> None:
    registry = _registry(tmp_path)
    scenarios = [_scenario(index) for index in range(60)]
    with pytest.raises(ValueError, match="hard limit of 100000"):
        optimize_replenishment_policy(
            registry,
            tenant_id="tenant-a",
            policy_id="service-level",
            dated_scenarios=scenarios,
            underage_costs=list(range(1, 11)),
            overage_costs=list(range(1, 11)),
            pack_sizes=list(range(1, 11)),
            review_period_days_values=list(range(1, 11)),
            safety_stock_multipliers=[float(value) for value in range(1, 11)],
            supplier_moqs=list(range(1, 11)),
            supplier_constraint_reference="supplier-contract:v1",
            supplier_constraint_source_kind="observed",
            holding_cost_per_unit=1.0,
            shortage_cost_per_unit=5.0,
            seed=1,
            source_kind="simulated",
            source_assumptions=["Bounded grid guard test"],
        )
