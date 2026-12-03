"""Leakage-aware, bounded replenishment policy candidate search."""

from __future__ import annotations

import hashlib
import itertools
import json
import random
from collections.abc import Sequence
from datetime import datetime
from math import isfinite
from statistics import fmean
from typing import Any

from demand_forecast_kit.inventory import InventoryScenario, evaluate_inventory_policy
from demand_forecast_kit.policy_registry import ReplenishmentPolicyRegistry


def _validate_number(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite positive number")
    normalized = float(value)
    if not isfinite(normalized) or normalized <= 0:
        raise ValueError(f"{name} must be a finite positive number")
    return normalized


def _percentile(values: Sequence[float], quantile: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * quantile
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * fraction


def _policy_costs(
    scenarios: Sequence[InventoryScenario],
    *,
    underage_cost: float,
    overage_cost: float,
    holding_cost_per_unit: float,
    shortage_cost_per_unit: float,
    pack_size: int,
    supplier_moq: int | None,
    safety_stock_multiplier: float,
    review_period_days: int,
) -> tuple[float, ...]:
    return tuple(
        evaluate_inventory_policy(
            [scenario],
            underage_cost=underage_cost,
            overage_cost=overage_cost,
            holding_cost_per_unit=holding_cost_per_unit,
            shortage_cost_per_unit=shortage_cost_per_unit,
            pack_size=pack_size,
            supplier_moq=supplier_moq,
            safety_stock_multiplier=safety_stock_multiplier,
            review_period_days=review_period_days,
        ).average_cost_per_scenario
        for scenario in scenarios
    )


def optimize_replenishment_policy(
    registry: ReplenishmentPolicyRegistry,
    *,
    tenant_id: str,
    policy_id: str,
    dated_scenarios: Sequence[tuple[datetime, InventoryScenario]],
    underage_costs: Sequence[float],
    overage_costs: Sequence[float],
    pack_sizes: Sequence[int] | None = None,
    holding_cost_per_unit: float,
    shortage_cost_per_unit: float,
    seed: int,
    max_candidates: int = 100,
    bootstrap_samples: int = 1000,
    source_kind: str,
    source_assumptions: Sequence[str],
    evidence_reference: str | None = None,
    review_period_days_values: Sequence[int] | None = None,
    safety_stock_multipliers: Sequence[float] | None = None,
    supplier_moqs: Sequence[int | None] | None = None,
    supplier_pack_sizes: Sequence[int] | None = None,
    supplier_constraint_reference: str | None = None,
) -> dict[str, Any]:
    """Tune a bounded newsvendor grid on calibration data and score untouched holdout.

    Candidate definitions are registered immutably for the supplied tenant. The
    active policy pointer is never modified by this function.
    """
    if not tenant_id.strip() or not policy_id.strip():
        raise ValueError("tenant_id and policy_id must not be blank")
    if type(seed) is not int or seed < 0:
        raise ValueError("seed must be a non-negative integer")
    if type(max_candidates) is not int or not 1 <= max_candidates <= 1000:
        raise ValueError("max_candidates must be between 1 and 1000")
    if type(bootstrap_samples) is not int or not 100 <= bootstrap_samples <= 20_000:
        raise ValueError("bootstrap_samples must be between 100 and 20000")
    if source_kind not in {"observed", "simulated"}:
        raise ValueError("source_kind must be observed or simulated")
    if source_kind == "observed" and (evidence_reference is None or not evidence_reference.strip()):
        raise ValueError("observed evidence requires a non-blank evidence_reference")
    assumptions = tuple(item.strip() for item in source_assumptions if item.strip())
    if not assumptions:
        raise ValueError("source_assumptions must explain the data-generating assumptions")
    if len(dated_scenarios) < 50:
        raise ValueError("at least 50 dated scenarios are required for chronological holdout")
    if any(item[0].tzinfo is None for item in dated_scenarios):
        raise ValueError("scenario timestamps must be timezone-aware")

    ordered = sorted(dated_scenarios, key=lambda item: item[0])
    if any(left[0] == right[0] for left, right in zip(ordered, ordered[1:], strict=False)):
        raise ValueError("scenario timestamps must be unique")
    scenarios = tuple(item[1] for item in ordered)
    if len({item.scenario_id for item in scenarios}) != len(scenarios):
        raise ValueError("scenario identifiers must be unique")

    active = registry.get_active(tenant_id, policy_id)
    if active is None:
        raise ValueError("an explicitly active baseline policy is required")
    baseline = active.definition
    baseline_underage = _validate_number(baseline["underage_cost"], "baseline underage_cost")
    baseline_overage = _validate_number(baseline["overage_cost"], "baseline overage_cost")
    baseline_pack_size = baseline["pack_size"]

    holding = float(holding_cost_per_unit)
    shortage = float(shortage_cost_per_unit)
    if not isfinite(holding) or holding < 0 or not isfinite(shortage) or shortage < 0:
        raise ValueError("realized holding and shortage costs must be finite and non-negative")
    if type(baseline_pack_size) is not int or baseline_pack_size < 1:
        raise ValueError("active baseline pack_size is invalid")

    candidate_grid: list[tuple[float, float, int]] = []
    for underage, overage, pack_size in itertools.product(
        underage_costs, overage_costs, pack_sizes
    ):
        normalized_underage = _validate_number(underage, "underage_cost")
        normalized_overage = _validate_number(overage, "overage_cost")
        if type(pack_size) is not int or pack_size < 1:
            raise ValueError("pack_sizes must contain positive integers")
        candidate_grid.append((normalized_underage, normalized_overage, pack_size))
    if not candidate_grid:
        raise ValueError("candidate search space must not be empty")
    candidate_grid = sorted(set(candidate_grid))

    count = len(scenarios)
    calibration_start = int(count * 0.60)
    holdout_start = int(count * 0.80)
    calibration = scenarios[calibration_start:holdout_start]
    holdout = scenarios[holdout_start:]
    if len(calibration) < 10 or len(holdout) < 10:
        raise ValueError("chronological calibration and holdout windows must each contain >= 10")

    evaluation_scenarios = (*calibration, *holdout)

    def supports_service_level(scenario: InventoryScenario, service_level: float) -> bool:
        levels = scenario.lead_time_demand_quantiles
        return bool(levels) and min(levels) <= service_level <= max(levels)

    baseline_service_level = baseline_underage / (baseline_underage + baseline_overage)
    if not all(
        supports_service_level(scenario, baseline_service_level)
        for scenario in evaluation_scenarios
    ):
        raise ValueError(
            "active baseline target service level is not bracketed by scenario quantiles"
        )

    candidate_count_before_filter = len(candidate_grid)
    candidate_grid = [
        candidate
        for candidate in candidate_grid
        if all(
            supports_service_level(scenario, candidate[0] / (candidate[0] + candidate[1]))
            for scenario in evaluation_scenarios
        )
    ]
    candidate_count_outside_quantile_support = candidate_count_before_filter - len(candidate_grid)
    if not candidate_grid:
        raise ValueError("no candidate target service levels are bracketed by scenario quantiles")
    if len(candidate_grid) > max_candidates:
        candidate_grid = random.Random(seed).sample(candidate_grid, max_candidates)

    scored: list[tuple[float, tuple[float, float, int]]] = []
    for candidate in candidate_grid:
        costs = _policy_costs(
            calibration,
            underage_cost=candidate[0],
            overage_cost=candidate[1],
            holding_cost_per_unit=holding,
            shortage_cost_per_unit=shortage,
            pack_size=candidate[2],
        )
        scored.append((fmean(costs), candidate))
    selected_score, selected = min(scored, key=lambda item: (item[0], item[1]))

    baseline_holdout = _policy_costs(
        holdout,
        underage_cost=baseline_underage,
        overage_cost=baseline_overage,
        holding_cost_per_unit=holding,
        shortage_cost_per_unit=shortage,
        pack_size=baseline_pack_size,
    )
    candidate_holdout = _policy_costs(
        holdout,
        underage_cost=selected[0],
        overage_cost=selected[1],
        holding_cost_per_unit=holding,
        shortage_cost_per_unit=shortage,
        pack_size=selected[2],
    )
    paired_deltas = [
        candidate_cost - baseline_cost
        for candidate_cost, baseline_cost in zip(candidate_holdout, baseline_holdout, strict=True)
    ]

    baseline_metrics = evaluate_inventory_policy(
        holdout,
        underage_cost=baseline_underage,
        overage_cost=baseline_overage,
        holding_cost_per_unit=holding,
        shortage_cost_per_unit=shortage,
        pack_size=baseline_pack_size,
    )
    candidate_metrics = evaluate_inventory_policy(
        holdout,
        underage_cost=selected[0],
        overage_cost=selected[1],
        holding_cost_per_unit=holding,
        shortage_cost_per_unit=shortage,
        pack_size=selected[2],
    )
    rng = random.Random(seed)
    bootstrap_means = [
        fmean(rng.choices(paired_deltas, k=len(paired_deltas))) for _ in range(bootstrap_samples)
    ]
    confidence_interval = [
        _percentile(bootstrap_means, 0.025),
        _percentile(bootstrap_means, 0.975),
    ]

    serialized_scenarios = [
        {
            "timestamp": timestamp.isoformat(),
            "scenario_id": scenario.scenario_id,
            "quantiles": {
                str(level): value
                for level, value in sorted(scenario.lead_time_demand_quantiles.items())
            },
            "realized_demand": scenario.realized_lead_time_demand,
            "inventory_position": scenario.inventory_position,
        }
        for timestamp, scenario in ordered
    ]
    dataset_bytes = json.dumps(
        serialized_scenarios, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    dataset_fingerprint = hashlib.sha256(dataset_bytes).hexdigest()
    report = {
        "schema_version": 1,
        "optimizer": "bounded-newsvendor-grid-v1",
        "seed": seed,
        "tenant_id": tenant_id,
        "policy_id": policy_id,
        "baseline_policy_version": active.policy_version,
        "candidate_parameters": {
            "underage_cost": selected[0],
            "overage_cost": selected[1],
            "pack_size": selected[2],
        },
        "calibration_average_cost": selected_score,
        "holdout_baseline_average_cost": fmean(baseline_holdout),
        "holdout_candidate_average_cost": fmean(candidate_holdout),
        "holdout_baseline_fill_rate": baseline_metrics.fill_rate,
        "holdout_candidate_fill_rate": candidate_metrics.fill_rate,
        "holdout_baseline_cycle_service_level": baseline_metrics.cycle_service_level,
        "holdout_candidate_cycle_service_level": candidate_metrics.cycle_service_level,
        "holdout_cost_delta_candidate_minus_baseline": fmean(paired_deltas),
        "holdout_cost_delta_bootstrap_95_percent_ci": confidence_interval,
        "holdout_candidate_lower_cost_supported": confidence_interval[1] < 0,
        "training_range": [
            ordered[0][0].isoformat(),
            ordered[calibration_start - 1][0].isoformat(),
        ],
        "calibration_range": [
            ordered[calibration_start][0].isoformat(),
            ordered[holdout_start - 1][0].isoformat(),
        ],
        "holdout_range": [ordered[holdout_start][0].isoformat(), ordered[-1][0].isoformat()],
        "scenario_count": count,
        "calibration_scenario_count": len(calibration),
        "holdout_scenario_count": len(holdout),
        "candidate_count": len(candidate_grid),
        "candidate_count_before_quantile_filter": candidate_count_before_filter,
        "candidate_count_outside_quantile_support": candidate_count_outside_quantile_support,
        "dataset_fingerprint": dataset_fingerprint,
        "source_kind": source_kind,
        "evidence_reference": evidence_reference,
        "source_assumptions": list(assumptions),
        "empirical_improvement_claim_allowed": (
            source_kind == "observed" and bool(evidence_reference) and confidence_interval[1] < 0
        ),
        "activation_performed": False,
    }
    definition = {
        "policy_type": "newsvendor",
        "underage_cost": selected[0],
        "overage_cost": selected[1],
        "pack_size": selected[2],
        "description": "Evidence-gated candidate; requires explicit operator approval",
        "metadata": {
            "optimizer": report["optimizer"],
            "seed": seed,
            "dataset_fingerprint": dataset_fingerprint,
            "source_kind": source_kind,
            "evidence_reference": evidence_reference,
            "holdout_cost_delta_candidate_minus_baseline": report[
                "holdout_cost_delta_candidate_minus_baseline"
            ],
            "holdout_cost_delta_bootstrap_95_percent_ci": confidence_interval,
            "activation_performed": False,
            "evaluation": report,
        },
    }
    version_digest = hashlib.sha256(
        json.dumps(definition, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()
    candidate = registry.register_policy(
        tenant_id, policy_id, f"candidate-{version_digest[:16]}", definition
    )
    report["candidate_policy_version"] = candidate.policy_version
    report["candidate_definition_sha256"] = candidate.definition_sha256
    report["activated"] = False
    return report
