"""Leakage-aware, bounded replenishment policy candidate search."""

from __future__ import annotations

import hashlib
import itertools
import json
import random
from collections.abc import Mapping, Sequence
from datetime import datetime
from math import isfinite
from statistics import fmean
from typing import Any, cast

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
    review_period_days: int = 0,
    safety_stock_multiplier: float = 1.0,
    supplier_constraints: Mapping[str, Mapping[str, object]] | None = None,
) -> tuple[float, ...]:
    return tuple(
        evaluate_inventory_policy(
            [scenario],
            underage_cost=underage_cost,
            overage_cost=overage_cost,
            holding_cost_per_unit=holding_cost_per_unit,
            shortage_cost_per_unit=shortage_cost_per_unit,
            pack_size=pack_size,
            review_period_days=review_period_days,
            safety_stock_multiplier=safety_stock_multiplier,
            supplier_constraints=supplier_constraints,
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
    pack_sizes: Sequence[int],
    holding_cost_per_unit: float,
    shortage_cost_per_unit: float,
    seed: int,
    max_candidates: int = 100,
    bootstrap_samples: int = 1000,
    source_kind: str,
    source_assumptions: Sequence[str],
    evidence_reference: str | None = None,
    review_period_days_options: Sequence[int] = (0,),
    safety_stock_multipliers: Sequence[float] = (1.0,),
    supplier_constraints: Mapping[str, Mapping[str, object]] | None = None,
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
    baseline_review_period_days = int(baseline.get("review_period_days", 0))
    baseline_safety_stock_multiplier = float(baseline.get("safety_stock_multiplier", 1.0))
    active_supplier_constraints = cast(
        Mapping[str, Mapping[str, object]], baseline.get("supplier_constraints") or {}
    )
    if (
        active_supplier_constraints
        and supplier_constraints
        and dict(active_supplier_constraints) != dict(supplier_constraints)
    ):
        raise ValueError(
            "optimizer cannot change supplier terms; baseline and candidate must use "
            "identical terms"
        )
    effective_supplier_constraints: Mapping[str, Mapping[str, object]] = (
        active_supplier_constraints or supplier_constraints or {}
    )
    baseline_supplier_constraints = effective_supplier_constraints

    holding = float(holding_cost_per_unit)
    shortage = float(shortage_cost_per_unit)
    if not isfinite(holding) or holding < 0 or not isfinite(shortage) or shortage < 0:
        raise ValueError("realized holding and shortage costs must be finite and non-negative")
    if type(baseline_pack_size) is not int or baseline_pack_size < 1:
        raise ValueError("active baseline pack_size is invalid")

    candidate_grid: list[tuple[float, float, int, int, float]] = []
    for underage, overage, pack_size, review_period_days, safety_multiplier in itertools.product(
        underage_costs,
        overage_costs,
        pack_sizes,
        review_period_days_options,
        safety_stock_multipliers,
    ):
        normalized_underage = _validate_number(underage, "underage_cost")
        normalized_overage = _validate_number(overage, "overage_cost")
        if type(pack_size) is not int or pack_size < 1:
            raise ValueError("pack_sizes must contain positive integers")
        if type(review_period_days) is not int or not 0 <= review_period_days <= 365:
            raise ValueError("review_period_days_options must contain integers between 0 and 365")
        if (
            isinstance(safety_multiplier, bool)
            or not isfinite(float(safety_multiplier))
            or float(safety_multiplier) < 0
        ):
            raise ValueError("safety_stock_multiplier must be finite and non-negative")
        normalized_safety_multiplier = float(safety_multiplier)
        if normalized_safety_multiplier > 10:
            raise ValueError("safety_stock_multipliers must not exceed 10")
        candidate_grid.append(
            (
                normalized_underage,
                normalized_overage,
                pack_size,
                review_period_days,
                normalized_safety_multiplier,
            )
        )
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

    def scenario_quantiles(
        scenario: InventoryScenario, review_period_days: int
    ) -> Mapping[float, float]:
        if review_period_days == 0:
            return scenario.lead_time_demand_quantiles
        if type(scenario.lead_time_days) is not int or scenario.lead_time_days < 1:
            raise ValueError("periodic review candidates require positive lead_time_days")
        horizon = scenario.lead_time_days + review_period_days
        if scenario.protection_period_demand_quantiles is None:
            raise ValueError("periodic review candidates require protection-period quantiles")
        quantiles = scenario.protection_period_demand_quantiles.get(horizon)
        if quantiles is None:
            raise ValueError(
                f"scenario {scenario.scenario_id} lacks quantiles for "
                f"{horizon}-day protection period"
            )
        if (
            scenario.realized_protection_period_demand is None
            or horizon not in scenario.realized_protection_period_demand
        ):
            raise ValueError(
                f"scenario {scenario.scenario_id} lacks realized demand for "
                f"{horizon}-day protection period"
            )
        return quantiles

    def supports_service_level(
        scenario: InventoryScenario, service_level: float, review_period_days: int
    ) -> bool:
        levels = scenario_quantiles(scenario, review_period_days)
        return bool(levels) and min(levels) <= service_level <= max(levels)

    baseline_service_level = baseline_underage / (baseline_underage + baseline_overage)
    if not all(
        supports_service_level(scenario, baseline_service_level, baseline_review_period_days)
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
            supports_service_level(
                scenario,
                candidate[0] / (candidate[0] + candidate[1]),
                candidate[3],
            )
            for scenario in evaluation_scenarios
        )
    ]
    candidate_count_outside_quantile_support = candidate_count_before_filter - len(candidate_grid)
    if not candidate_grid:
        raise ValueError("no candidate target service levels are bracketed by scenario quantiles")
    if len(candidate_grid) > max_candidates:
        candidate_grid = random.Random(seed).sample(candidate_grid, max_candidates)

    scored: list[tuple[float, tuple[float, float, int, int, float]]] = []
    for candidate in candidate_grid:
        costs = _policy_costs(
            calibration,
            underage_cost=candidate[0],
            overage_cost=candidate[1],
            holding_cost_per_unit=holding,
            shortage_cost_per_unit=shortage,
            pack_size=candidate[2],
            review_period_days=candidate[3],
            safety_stock_multiplier=candidate[4],
            supplier_constraints=effective_supplier_constraints,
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
        review_period_days=baseline_review_period_days,
        safety_stock_multiplier=baseline_safety_stock_multiplier,
        supplier_constraints=baseline_supplier_constraints,
    )
    candidate_holdout = _policy_costs(
        holdout,
        underage_cost=selected[0],
        overage_cost=selected[1],
        holding_cost_per_unit=holding,
        shortage_cost_per_unit=shortage,
        pack_size=selected[2],
        review_period_days=selected[3],
        safety_stock_multiplier=selected[4],
        supplier_constraints=effective_supplier_constraints,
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
        review_period_days=baseline_review_period_days,
        safety_stock_multiplier=baseline_safety_stock_multiplier,
        supplier_constraints=baseline_supplier_constraints,
    )
    candidate_metrics = evaluate_inventory_policy(
        holdout,
        underage_cost=selected[0],
        overage_cost=selected[1],
        holding_cost_per_unit=holding,
        shortage_cost_per_unit=shortage,
        pack_size=selected[2],
        review_period_days=selected[3],
        safety_stock_multiplier=selected[4],
        supplier_constraints=effective_supplier_constraints,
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
            "lead_time_days": scenario.lead_time_days,
            "protection_period_demand_quantiles": scenario.protection_period_demand_quantiles,
            "realized_protection_period_demand": scenario.realized_protection_period_demand,
            "supplier_id": scenario.supplier_id,
        }
        for timestamp, scenario in ordered
    ]
    dataset_bytes = json.dumps(
        serialized_scenarios, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    dataset_fingerprint = hashlib.sha256(dataset_bytes).hexdigest()
    report = {
        "schema_version": 1,
        "optimizer": "bounded-periodic-review-grid-v2",
        "seed": seed,
        "tenant_id": tenant_id,
        "policy_id": policy_id,
        "baseline_policy_version": active.policy_version,
        "candidate_parameters": {
            "underage_cost": selected[0],
            "overage_cost": selected[1],
            "pack_size": selected[2],
            "review_period_days": selected[3],
            "safety_stock_multiplier": selected[4],
            "supplier_constraints": effective_supplier_constraints,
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
        "review_period_days": selected[3],
        "safety_stock_multiplier": selected[4],
        "supplier_constraints": effective_supplier_constraints,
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
