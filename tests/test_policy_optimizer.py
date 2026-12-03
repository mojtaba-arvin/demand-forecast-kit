from __future__ import annotations

import pytest

from demand_forecast_kit.inventory import InventoryScenario
from demand_forecast_kit.policy_optimizer import PolicySearchSpace, optimize_replenishment_policy
from demand_forecast_kit.policy_registry import ReplenishmentPolicyRegistry


def _scenario(index: int, demand: float) -> InventoryScenario:
    return InventoryScenario(
        scenario_id=f"scenario-{index}",
        lead_time_demand_quantiles={0.5: 4.0, 0.9: 8.0, 0.95: 10.0, 0.98: 12.0},
        realized_lead_time_demand=demand,
        inventory_position=2.0,
    )


def _registry(tmp_path) -> ReplenishmentPolicyRegistry:
    registry = ReplenishmentPolicyRegistry(tmp_path / "policy.sqlite")
    registry.register_policy(
        "tenant-a", "replenishment", "baseline",
        {"policy_type": "newsvendor", "underage_cost": 9.0,
         "overage_cost": 1.0, "pack_size": 1},
    )
    registry.activate("tenant-a", "replenishment", "baseline",
                      expected_active_version=None)
    return registry


def test_optimizer_uses_calibration_selects_once_and_never_activates(tmp_path) -> None:
    registry = _registry(tmp_path)
    calibration = tuple(_scenario(i, 7.0 + (i % 3)) for i in range(20))
    holdout = tuple(_scenario(i + 100, 8.0 + (i % 4)) for i in range(20))
    result = optimize_replenishment_policy(
        registry, tenant_id="tenant-a", policy_id="replenishment",
        policy_version="candidate-1", calibration_scenarios=calibration,
        holdout_scenarios=holdout,
        search_space=PolicySearchSpace(service_targets=(0.8, 0.9, 0.95),
                                       pack_sizes=(1, 6), bootstrap_samples=200),
        evidence_source="simulated",
        source_assumptions=("fixed supplier lead time", "deterministic demand scenarios"),
    )

    assert result.report["candidate_count"] == 6
    assert result.report["holdout_used_for_selection"] is False
    assert result.report["promotion"]["automatic"] is False
    assert result.report["promotion"]["activated"] is False
    assert result.report["empirical_improvement_claim_allowed"] is False
    assert result.report_sha256 == result.candidate.definition["metadata"]["optimizer_report_sha256"]
    assert result.candidate.definition["metadata"]["optimizer_report"] == result.report
    assert registry.get_active("tenant-a", "replenishment").policy_version == "baseline"
    assert registry.get_policy("tenant-a", "replenishment", "candidate-1") == result.candidate
    assert result.report["holdout"]["uncertainty"]["bootstrap_samples"] == 200


def test_optimizer_requires_tenant_baseline_and_disjoint_holdout(tmp_path) -> None:
    registry = _registry(tmp_path)
    with pytest.raises(ValueError, match="explicitly activated baseline"):
        optimize_replenishment_policy(
            registry, tenant_id="tenant-b", policy_id="replenishment",
            policy_version="candidate", calibration_scenarios=(_scenario(1, 3),),
            holdout_scenarios=(_scenario(2, 4),),
        )
    with pytest.raises(ValueError, match="unique across calibration and holdout"):
        optimize_replenishment_policy(
            registry, tenant_id="tenant-a", policy_id="replenishment",
            policy_version="candidate", calibration_scenarios=(_scenario(1, 3),),
            holdout_scenarios=(_scenario(1, 4),),
        )


@pytest.mark.parametrize("kwargs", [
    {"service_targets": (0.9, 0.8)},
    {"service_targets": (1.0,)},
    {"pack_sizes": (1, True)},
    {"bootstrap_samples": 10},
])
def test_optimizer_rejects_unsupported_search_space(kwargs) -> None:
    with pytest.raises(ValueError):
        PolicySearchSpace(**kwargs)


def test_optimizer_rejects_unlabelled_evidence_source(tmp_path) -> None:
    registry = _registry(tmp_path)
    with pytest.raises(ValueError, match="evidence_source"):
        optimize_replenishment_policy(
            registry, tenant_id="tenant-a", policy_id="replenishment",
            policy_version="candidate", calibration_scenarios=(_scenario(1, 3),),
            holdout_scenarios=(_scenario(2, 4),), evidence_source="guess",
        )


def test_observed_evidence_requires_a_traceable_reference(tmp_path) -> None:
    registry = _registry(tmp_path)
    with pytest.raises(ValueError, match="evidence_reference"):
        optimize_replenishment_policy(
            registry, tenant_id="tenant-a", policy_id="replenishment",
            policy_version="observed-candidate", calibration_scenarios=(_scenario(1, 3),),
            holdout_scenarios=(_scenario(2, 4),), evidence_source="observed",
        )
