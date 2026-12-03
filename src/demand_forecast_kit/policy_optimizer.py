"""Bounded, leakage-safe replenishment policy search and evidence reports."""

from __future__ import annotations

import hashlib
import json
import random
from collections.abc import Sequence
from dataclasses import dataclass
from math import fsum, isfinite
from typing import Any

from demand_forecast_kit.inventory import InventoryScenario, evaluate_inventory_policy
from demand_forecast_kit.policy_registry import ReplenishmentPolicyRecord, ReplenishmentPolicyRegistry


@dataclass(frozen=True, slots=True)
class PolicySearchSpace:
    """Small explicit search space; no unbounded or inferred parameters."""

    service_targets: tuple[float, ...] = (0.90, 0.95, 0.98)
    pack_sizes: tuple[int, ...] = (1, 6, 12)
    holding_cost_per_unit: float = 1.0
    shortage_cost_per_unit: float = 9.0
    bootstrap_samples: int = 500
    seed: int = 17

    def __post_init__(self) -> None:
        if not self.service_targets or tuple(sorted(set(self.service_targets))) != self.service_targets:
            raise ValueError("service_targets must be non-empty, unique, and ascending")
        if any(not isfinite(x) or not 0.0 < x < 1.0 for x in self.service_targets):
            raise ValueError("service_targets must be finite values between zero and one")
        if not self.pack_sizes or any(type(x) is not int or x < 1 for x in self.pack_sizes):
            raise ValueError("pack_sizes must contain positive integers")
        for name, value in (("holding_cost_per_unit", self.holding_cost_per_unit),
                            ("shortage_cost_per_unit", self.shortage_cost_per_unit)):
            if not isfinite(value) or value < 0:
                raise ValueError(f"{name} must be finite and non-negative")
        if type(self.bootstrap_samples) is not int or self.bootstrap_samples < 100:
            raise ValueError("bootstrap_samples must be an integer >= 100")
        if type(self.seed) is not int:
            raise ValueError("seed must be an integer")


@dataclass(frozen=True, slots=True)
class PolicyOptimizationResult:
    """Selected immutable candidate and holdout-only comparison evidence."""

    candidate: ReplenishmentPolicyRecord
    baseline_policy_version: str
    report: dict[str, Any]
    report_sha256: str


def _evaluate(scenarios: Sequence[InventoryScenario], definition: dict[str, Any],
              space: PolicySearchSpace) -> Any:
    return evaluate_inventory_policy(
        scenarios,
        underage_cost=float(definition["underage_cost"]),
        overage_cost=float(definition["overage_cost"]),
        holding_cost_per_unit=space.holding_cost_per_unit,
        shortage_cost_per_unit=space.shortage_cost_per_unit,
        pack_size=int(definition.get("pack_size", 1)),
    )


def _paired_bootstrap(candidate: Sequence[float], baseline: Sequence[float],
                      *, samples: int, seed: int) -> dict[str, float]:
    if len(candidate) != len(baseline) or not candidate:
        raise ValueError("paired holdout cost samples must be non-empty and equal length")
    differences = [a - b for a, b in zip(candidate, baseline, strict=True)]
    rng = random.Random(seed)
    means = sorted(fsum(rng.choice(differences) for _ in differences) / len(differences)
                   for _ in range(samples))
    return {
        "mean_cost_delta_candidate_minus_baseline": fsum(differences) / len(differences),
        "bootstrap_95_percent_low": means[int(0.025 * (samples - 1))],
        "bootstrap_95_percent_high": means[int(0.975 * (samples - 1))],
        "bootstrap_samples": samples,
        "seed": seed,
    }


def optimize_replenishment_policy(
    registry: ReplenishmentPolicyRegistry,
    *,
    tenant_id: str,
    policy_id: str,
    policy_version: str,
    calibration_scenarios: Sequence[InventoryScenario],
    holdout_scenarios: Sequence[InventoryScenario],
    search_space: PolicySearchSpace = PolicySearchSpace(),
    evidence_source: str = "simulated",
    evidence_reference: str | None = None,
    source_assumptions: Sequence[str] = (),
) -> PolicyOptimizationResult:
    """Select on calibration only; touch holdout only after the winner is fixed.

    Callers must provide chronologically separated scenarios. The function never
    promotes a candidate. The registry's tenant-scoped immutable versions and
    explicit compare-and-swap activation remain the only promotion path.
    """
    if not tenant_id.strip() or not policy_id.strip() or not policy_version.strip():
        raise ValueError("tenant_id, policy_id, and policy_version must not be blank")
    if evidence_source not in {"observed", "simulated"}:
        raise ValueError("evidence_source must be 'observed' or 'simulated'")
    if evidence_source == "observed" and (evidence_reference is None or not evidence_reference.strip()):
        raise ValueError("observed evidence requires a non-blank evidence_reference")
    if not calibration_scenarios or not holdout_scenarios:
        raise ValueError("calibration and holdout scenarios are both required")
    all_ids = [x.scenario_id for x in (*calibration_scenarios, *holdout_scenarios)]
    if len(set(all_ids)) != len(all_ids):
        raise ValueError("scenario IDs must be unique across calibration and holdout")

    baseline = registry.get_active(tenant_id, policy_id)
    if baseline is None:
        raise ValueError("an explicitly activated baseline policy is required")
    baseline_definition = baseline.definition

    candidates: list[tuple[float, float, int, dict[str, Any]]] = []
    for target in search_space.service_targets:
        for pack_size in search_space.pack_sizes:
            definition = {
                "policy_type": "newsvendor",
                "underage_cost": float(target / (1.0 - target)),
                "overage_cost": 1.0,
                "pack_size": pack_size,
                "description": "bounded evidence-gated optimizer candidate",
                "metadata": {"target_service_level": target, "optimizer_seed": search_space.seed},
            }
            score = _evaluate(calibration_scenarios, definition, search_space).average_cost_per_scenario
            candidates.append((score, target, pack_size, definition))
    _, selected_target, selected_pack, selected_definition = min(
        candidates, key=lambda item: (item[0], item[1], item[2])
    )

    # Holdout is evaluated exactly once, after candidate selection is complete.
    baseline_holdout = _evaluate(holdout_scenarios, baseline_definition, search_space)
    candidate_holdout = _evaluate(holdout_scenarios, selected_definition, search_space)
    candidate_costs = [x.total_cost for x in candidate_holdout.scenarios]
    baseline_costs = [x.total_cost for x in baseline_holdout.scenarios]
    uncertainty = _paired_bootstrap(candidate_costs, baseline_costs,
                                    samples=search_space.bootstrap_samples,
                                    seed=search_space.seed)
    report: dict[str, Any] = {
        "schema_version": 1,
        "method": "bounded_grid_search_calibration_then_paired_holdout_bootstrap",
        "tenant_id": tenant_id,
        "policy_id": policy_id,
        "baseline_policy_version": baseline.policy_version,
        "calibration_scenario_ids": [x.scenario_id for x in calibration_scenarios],
        "holdout_scenario_ids": [x.scenario_id for x in holdout_scenarios],
        "holdout_used_for_selection": False,
        "candidate_count": len(candidates),
        "selected_parameters": {"target_service_level": selected_target, "pack_size": selected_pack},
        "calibration_best_average_cost": min(x[0] for x in candidates),
        "holdout": {
            "baseline_average_cost": baseline_holdout.average_cost_per_scenario,
            "candidate_average_cost": candidate_holdout.average_cost_per_scenario,
            "baseline_fill_rate": baseline_holdout.fill_rate,
            "candidate_fill_rate": candidate_holdout.fill_rate,
            "baseline_cycle_service_level": baseline_holdout.cycle_service_level,
            "candidate_cycle_service_level": candidate_holdout.cycle_service_level,
            "baseline_total_cost": baseline_holdout.total_cost,
            "candidate_total_cost": candidate_holdout.total_cost,
            "uncertainty": uncertainty,
        },
        "evidence_source": evidence_source,
        "evidence_reference": evidence_reference,
        "source_assumptions": list(source_assumptions),
        "empirical_improvement_claim_allowed": evidence_source == "observed" and bool(evidence_reference) and not source_assumptions,
        "promotion": {"automatic": False, "activated": False, "requires_explicit_approval": True},
        "search_space": {
            "service_targets": list(search_space.service_targets),
            "pack_sizes": list(search_space.pack_sizes),
            "holding_cost_per_unit": search_space.holding_cost_per_unit,
            "shortage_cost_per_unit": search_space.shortage_cost_per_unit,
            "seed": search_space.seed,
        },
    }
    encoded = json.dumps(report, sort_keys=True, separators=(",", ":"), allow_nan=False)
    digest = hashlib.sha256(encoded.encode()).hexdigest()
    selected_definition["metadata"] = {
        **selected_definition.get("metadata", {}),
        "optimizer_report_sha256": digest,
        "optimizer_report": report,
        "evidence_source": evidence_source,
        "evidence_reference": evidence_reference,
        "empirical_improvement_claim_allowed": report["empirical_improvement_claim_allowed"],
    }
    candidate = registry.register_policy(tenant_id, policy_id, policy_version, selected_definition)
    return PolicyOptimizationResult(candidate, baseline.policy_version, report, digest)
