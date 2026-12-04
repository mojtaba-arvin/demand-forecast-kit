from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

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


def test_optimizer_searches_review_cadence_safety_stock_and_contract_terms(tmp_path) -> None:
    registry = _registry(tmp_path)
    scenarios = []
    for index in range(60):
        timestamp = datetime(2026, 1, 1, tzinfo=UTC) + timedelta(days=index)
        scenarios.append(
            (
                timestamp,
                InventoryScenario(
                    scenario_id=f"periodic-{index:03d}",
                    lead_time_demand_quantiles={0.1: 5.0, 0.5: 10.0, 0.9: 18.0},
                    realized_lead_time_demand=float(8 + index % 9),
                    inventory_position=4.0,
                    lead_time_days=2,
                    protection_period_demand_quantiles={4: {0.1: 8.0, 0.5: 16.0, 0.9: 28.0}},
                    realized_protection_period_demand={4: float(14 + index % 13)},
                    supplier_id="supplier-a",
                ),
            )
        )
    supplier_terms = {
        "supplier-a": {
            "minimum_order_quantity": 12,
            "pack_size": 4,
            "evidence_reference": "contract://supplier-a/terms-v1",
            "source_kind": "contract",
        }
    }

    report = optimize_replenishment_policy(
        registry,
        tenant_id="tenant-a",
        policy_id="service-level",
        dated_scenarios=scenarios,
        underage_costs=[9.0],
        overage_costs=[1.0],
        pack_sizes=[2],
        holding_cost_per_unit=1.0,
        shortage_cost_per_unit=5.0,
        seed=7,
        max_candidates=10,
        bootstrap_samples=100,
        source_kind="simulated",
        source_assumptions=["Demand and protection-period scenarios are simulated"],
        review_period_days_options=[0, 2],
        safety_stock_multipliers=[0.0, 1.0],
        supplier_constraints=supplier_terms,
    )

    candidate = registry.get_policy("tenant-a", "service-level", report["candidate_policy_version"])
    assert candidate.definition["review_period_days"] in {0, 2}
    assert candidate.definition["safety_stock_multiplier"] in {0.0, 1.0}
    assert candidate.definition["supplier_constraints"] == supplier_terms
    assert report["activation_performed"] is False
    assert registry.get_active("tenant-a", "service-level").policy_version == "v1"


def test_optimizer_rejects_periodic_review_without_horizon_specific_actuals(tmp_path) -> None:
    registry = _registry(tmp_path)
    scenarios = [_scenario(index) for index in range(60)]
    with pytest.raises(ValueError, match="require positive lead_time_days"):
        optimize_replenishment_policy(
            registry,
            tenant_id="tenant-a",
            policy_id="service-level",
            dated_scenarios=scenarios,
            underage_costs=[9.0],
            overage_costs=[1.0],
            pack_sizes=[1],
            holding_cost_per_unit=1.0,
            shortage_cost_per_unit=5.0,
            seed=1,
            source_kind="simulated",
            source_assumptions=["Test scenario"],
            review_period_days_options=[2],
        )


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"tenant_id": ""}, "must not be blank"),
        ({"seed": -1}, "seed"),
        ({"max_candidates": 0}, "max_candidates"),
        ({"bootstrap_samples": 99}, "bootstrap_samples"),
        ({"source_kind": "unknown"}, "source_kind"),
        ({"source_kind": "observed"}, "evidence_reference"),
        ({"source_assumptions": []}, "source_assumptions"),
        ({"dated_scenarios": [_scenario(index) for index in range(49)]}, "at least 50"),
        ({"holding_cost_per_unit": -1.0}, "finite and non-negative"),
        ({"pack_sizes": [0]}, "pack_sizes"),
        ({"review_period_days_options": [366]}, "review_period_days_options"),
        ({"safety_stock_multipliers": [11.0]}, "must not exceed 10"),
        ({"underage_costs": []}, "search space must not be empty"),
        ({"underage_costs": [99.0]}, "no candidate target service levels"),
    ],
)
def test_optimizer_rejects_invalid_bounded_search_inputs(
    tmp_path, overrides: dict[str, object], message: str
) -> None:
    registry = _registry(tmp_path)
    kwargs: dict[str, Any] = {
        "tenant_id": "tenant-a",
        "policy_id": "service-level",
        "dated_scenarios": [_scenario(index) for index in range(60)],
        "underage_costs": [9.0],
        "overage_costs": [1.0],
        "pack_sizes": [1],
        "holding_cost_per_unit": 1.0,
        "shortage_cost_per_unit": 5.0,
        "seed": 1,
        "source_kind": "simulated",
        "source_assumptions": ["Deterministic test fixture"],
    }
    kwargs.update(overrides)
    with pytest.raises(ValueError, match=message):
        optimize_replenishment_policy(registry, **kwargs)


def test_optimizer_rejects_duplicate_timestamps_and_scenario_ids(tmp_path) -> None:
    registry = _registry(tmp_path)
    scenarios = [_scenario(index) for index in range(60)]
    duplicate_time = list(scenarios)
    duplicate_time[1] = (duplicate_time[0][0], duplicate_time[1][1])
    duplicate_id = list(scenarios)
    duplicate_id[1] = (
        duplicate_id[1][0],
        InventoryScenario(
            scenario_id=duplicate_id[0][1].scenario_id,
            lead_time_demand_quantiles=duplicate_id[1][1].lead_time_demand_quantiles,
            realized_lead_time_demand=duplicate_id[1][1].realized_lead_time_demand,
            inventory_position=duplicate_id[1][1].inventory_position,
        ),
    )
    base: dict[str, object] = {
        "tenant_id": "tenant-a",
        "policy_id": "service-level",
        "underage_costs": [9.0],
        "overage_costs": [1.0],
        "pack_sizes": [1],
        "holding_cost_per_unit": 1.0,
        "shortage_cost_per_unit": 5.0,
        "seed": 1,
        "source_kind": "simulated",
        "source_assumptions": ["Deterministic test fixture"],
    }
    with pytest.raises(ValueError, match="timestamps must be unique"):
        optimize_replenishment_policy(registry, dated_scenarios=duplicate_time, **base)
    with pytest.raises(ValueError, match="scenario identifiers must be unique"):
        optimize_replenishment_policy(registry, dated_scenarios=duplicate_id, **base)
