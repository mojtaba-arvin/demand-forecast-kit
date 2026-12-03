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
    supplier_constraint_source_kind: str | None = None,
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
    baseline_pack_size = baseline.get("supplier_pack_size", baseline["pack_size"])
    baseline_review_period = baseline.get("review_period_days", 0)
    baseline_safety_multiplier = float(baseline.get("safety_stock_multiplier", 1.0))
    baseline_supplier_moq = baseline.get("supplier_moq")
    baseline_supplier_reference = baseline.get("supplier_constraint_reference")
    explicit_supplier_pack = supplier_pack_sizes is not None or "supplier_pack_size" in baseline
    supplier_reference = supplier_constraint_reference or baseline_supplier_reference
    if supplier_reference is not None and (
        not isinstance(supplier_reference, str) or not supplier_reference.strip()
    ):
        raise ValueError("supplier_constraint_reference must be a non-blank string")

    holding = float(holding_cost_per_unit)
    shortage = float(shortage_cost_per_unit)
    if not isfinite(holding) or holding < 0 or not isfinite(shortage) or shortage < 0:
        raise ValueError("realized holding and shortage costs must be finite and non-negative")
    if type(baseline_pack_size) is not int or baseline_pack_size < 1:
        raise ValueError("active baseline supplier pack size is invalid")
    if type(baseline_review_period) is not int or not 0 <= baseline_review_period <= 365:
        raise ValueError("active baseline review_period_days is invalid")
    if baseline_supplier_moq is not None and (
        type(baseline_supplier_moq) is not int or baseline_supplier_moq < 1
    ):
        raise ValueError("active baseline supplier_moq is invalid")
    if (
        not isfinite(baseline_safety_multiplier)
        or not 0 <= baseline_safety_multiplier <= 10
    ):
        raise ValueError("active baseline safety_stock_multiplier is invalid")

    pack_values = (
        supplier_pack_sizes
        if supplier_pack_sizes is not None
        else pack_sizes
        if pack_sizes is not None
        else (baseline_pack_size,)
    )
    review_values = (
        review_period_days_values
        if review_period_days_values is not None
        else (baseline_review_period,)
    )
    safety_values = (
        safety_stock_multipliers
        if safety_stock_multipliers is not None
        else (baseline_safety_multiplier,)
    )
    moq_values = supplier_moqs if supplier_moqs is not None else (baseline_supplier_moq,)
    if not pack_values or not review_values or not safety_values or not moq_values:
        raise ValueError("candidate search dimensions must not be empty")
    normalized_packs: list[int] = []
    for pack_size in pack_values:
        if type(pack_size) is not int or pack_size < 1:
            raise ValueError("supplier pack sizes must contain positive integers")
        normalized_packs.append(pack_size)
    normalized_reviews: list[int] = []
    for review_days in review_values:
        if type(review_days) is not int or not 0 <= review_days <= 365:
            raise ValueError("review_period_days values must be integers between 0 and 365")
        normalized_reviews.append(review_days)
    normalized_safety: list[float] = []
    for multiplier in safety_values:
        if (
            isinstance(multiplier, bool)
            or not isinstance(multiplier, (int, float))
            or not isfinite(float(multiplier))
            or not 0 <= float(multiplier) <= 10
        ):
            raise ValueError("safety_stock_multipliers must be finite and between 0 and 10")
        normalized_safety.append(float(multiplier))
    normalized_moqs: list[int | None] = []
    for moq in moq_values:
        if moq is not None and (type(moq) is not int or moq < 1):
            raise ValueError("supplier_moqs must contain positive integers or None")
        normalized_moqs.append(moq)
    has_explicit_supplier_constraints = any(
        moq is not None for moq in normalized_moqs
    ) or (explicit_supplier_pack and any(pack > 1 for pack in normalized_packs))
    normalized_supplier_source = supplier_constraint_source_kind or (
        "assumed" if source_kind == "simulated" else "observed"
    )
    if normalized_supplier_source not in {"observed", "assumed"}:
        raise ValueError("supplier_constraint_source_kind must be observed or assumed")
    if has_explicit_supplier_constraints and (
        supplier_reference is None or not supplier_reference.strip()
    ):
        raise ValueError("supplier constraints require an explicit supplier_constraint_reference")
    if (
        has_explicit_supplier_constraints
        and normalized_supplier_source == "assumed"
        and not str(supplier_reference).startswith("assumption:")
    ):
        raise ValueError(
            "assumed supplier constraints require an assumption: supplier_constraint_reference"
        )

    raw_candidate_grid_size = (
        len(underage_costs)
        * len(overage_costs)
        * len(normalized_packs)
        * len(normalized_reviews)
        * len(normalized_safety)
        * len(normalized_moqs)
    )
    if raw_candidate_grid_size > 100_000:
        raise ValueError("candidate search space exceeds the hard limit of 100000 combinations")

    candidate_grid: list[tuple[float, float, int, int, float, int | None]] = []
    for underage, overage, pack_size, review_days, safety_multiplier, moq in itertools.product(
        underage_costs,
        overage_costs,
        normalized_packs,
        normalized_reviews,
        normalized_safety,
        normalized_moqs,
    ):
        normalized_underage = _validate_number(underage, "underage_cost")
        normalized_overage = _validate_number(overage, "overage_cost")
        candidate_grid.append(
            (
                normalized_underage,
                normalized_overage,
                pack_size,
                review_days,
                safety_multiplier,
                moq,
            )
        )
    if not candidate_grid:
        raise ValueError("candidate search space must not be empty")
    candidate_grid = sorted(
        set(candidate_grid),
        key=lambda item: (*item[:5], -1 if item[5] is None else item[5]),
    )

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

    def supports_review_period(scenario: InventoryScenario, review_days: int) -> bool:
        if scenario.lead_time_days is None and scenario.protection_period_days is None:
            return review_days == 0
        return (
            type(scenario.lead_time_days) is int
            and scenario.lead_time_days >= 1
            and type(scenario.protection_period_days) is int
            and scenario.protection_period_days == scenario.lead_time_days + review_days
        )

    def supports_safety_multiplier(
        scenario: InventoryScenario, service_level: float, multiplier: float
    ) -> bool:
        if multiplier == 1.0:
            return True
        levels = scenario.lead_time_demand_quantiles
        return service_level >= 0.5 and bool(levels) and min(levels) <= 0.5 <= max(levels)

    baseline_service_level = baseline_underage / (baseline_underage + baseline_overage)
    if not all(
        supports_service_level(scenario, baseline_service_level)
        and supports_review_period(scenario, baseline_review_period)
        and supports_safety_multiplier(
            scenario, baseline_service_level, baseline_safety_multiplier
        )
        for scenario in evaluation_scenarios
    ):
        raise ValueError(
            "active baseline service level or protection period is unsupported by scenarios"
        )

    candidate_count_before_filter = len(candidate_grid)
    review_feasible_grid = [
        candidate
        for candidate in candidate_grid
        if all(
            supports_review_period(scenario, candidate[3])
            and supports_safety_multiplier(
                scenario,
                candidate[0] / (candidate[0] + candidate[1]),
                candidate[4],
            )
            for scenario in evaluation_scenarios
        )
    ]
    candidate_count_infeasible_constraints = (
        candidate_count_before_filter - len(review_feasible_grid)
    )
    candidate_grid = [
        candidate
        for candidate in review_feasible_grid
        if all(
            supports_service_level(scenario, candidate[0] / (candidate[0] + candidate[1]))
            for scenario in evaluation_scenarios
        )
    ]
    candidate_count_outside_quantile_support = len(review_feasible_grid) - len(candidate_grid)
    if not candidate_grid:
        raise ValueError("no candidate satisfies the protection-period and quantile constraints")
    if len(candidate_grid) > max_candidates:
        candidate_grid = random.Random(seed).sample(candidate_grid, max_candidates)

    scored: list[tuple[float, tuple[float, float, int, int, float, int | None]]] = []
    for candidate in candidate_grid:
        costs = _policy_costs(
            calibration,
            underage_cost=candidate[0],
            overage_cost=candidate[1],
            holding_cost_per_unit=holding,
            shortage_cost_per_unit=shortage,
            pack_size=candidate[2],
            supplier_moq=candidate[5],
            safety_stock_multiplier=candidate[4],
            review_period_days=candidate[3],
        )
        scored.append((fmean(costs), candidate))
    selected_score, selected = min(
        scored,
        key=lambda item: (
            item[0],
            *item[1][:5],
            -1 if item[1][5] is None else item[1][5],
        ),
    )

    baseline_holdout = _policy_costs(
        holdout,
        underage_cost=baseline_underage,
        overage_cost=baseline_overage,
        holding_cost_per_unit=holding,
        shortage_cost_per_unit=shortage,
        pack_size=baseline_pack_size,
        supplier_moq=baseline_supplier_moq,
        safety_stock_multiplier=baseline_safety_multiplier,
        review_period_days=baseline_review_period,
    )
    candidate_holdout = _policy_costs(
        holdout,
        underage_cost=selected[0],
        overage_cost=selected[1],
        holding_cost_per_unit=holding,
        shortage_cost_per_unit=shortage,
        pack_size=selected[2],
        supplier_moq=selected[5],
        safety_stock_multiplier=selected[4],
        review_period_days=selected[3],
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
        supplier_moq=baseline_supplier_moq,
        safety_stock_multiplier=baseline_safety_multiplier,
        review_period_days=baseline_review_period,
    )
    candidate_metrics = evaluate_inventory_policy(
        holdout,
        underage_cost=selected[0],
        overage_cost=selected[1],
        holding_cost_per_unit=holding,
        shortage_cost_per_unit=shortage,
        pack_size=selected[2],
        supplier_moq=selected[5],
        safety_stock_multiplier=selected[4],
        review_period_days=selected[3],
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
            "protection_period_days": scenario.protection_period_days,
        }
        for timestamp, scenario in ordered
    ]
    dataset_bytes = json.dumps(
        serialized_scenarios, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    dataset_fingerprint = hashlib.sha256(dataset_bytes).hexdigest()
    report = {
        "schema_version": 2,
        "optimizer": "bounded-periodic-review-newsvendor-grid-v2",
        "seed": seed,
        "tenant_id": tenant_id,
        "policy_id": policy_id,
        "baseline_policy_version": active.policy_version,
        "candidate_parameters": {
            "underage_cost": selected[0],
            "overage_cost": selected[1],
            "pack_size": selected[2],
            "supplier_pack_size": selected[2] if explicit_supplier_pack else None,
            "supplier_moq": selected[5],
            "review_period_days": selected[3],
            "safety_stock_multiplier": selected[4],
            "supplier_constraint_reference": supplier_reference,
            "supplier_constraint_source_kind": normalized_supplier_source,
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
        "candidate_grid_size_before_deduplication": raw_candidate_grid_size,
        "candidate_count_before_quantile_filter": candidate_count_before_filter,
        "candidate_count_infeasible_constraints": candidate_count_infeasible_constraints,
        "candidate_count_outside_quantile_support": candidate_count_outside_quantile_support,
        "dataset_fingerprint": dataset_fingerprint,
        "source_kind": source_kind,
        "evidence_reference": evidence_reference,
        "supplier_constraint_reference": supplier_reference,
        "supplier_constraint_source_kind": normalized_supplier_source,
        "source_assumptions": list(assumptions),
        "empirical_improvement_claim_allowed": (
            source_kind == "observed"
            and bool(evidence_reference)
            and (not has_explicit_supplier_constraints or normalized_supplier_source == "observed")
            and confidence_interval[1] < 0
        ),
        "activation_performed": False,
    }
    definition: dict[str, Any] = {
        "schema_version": 2,
        "policy_type": "newsvendor",
        "underage_cost": selected[0],
        "overage_cost": selected[1],
        "pack_size": selected[2],
        "review_period_days": selected[3],
        "safety_stock_multiplier": selected[4],
        "description": "Evidence-gated candidate; requires explicit operator approval",
        "metadata": {
            "optimizer": report["optimizer"],
            "seed": seed,
            "dataset_fingerprint": dataset_fingerprint,
            "source_kind": source_kind,
            "evidence_reference": evidence_reference,
            "supplier_constraint_reference": supplier_reference,
            "supplier_constraint_source_kind": normalized_supplier_source,
            "holdout_cost_delta_candidate_minus_baseline": report[
                "holdout_cost_delta_candidate_minus_baseline"
            ],
            "holdout_cost_delta_bootstrap_95_percent_ci": confidence_interval,
            "activation_performed": False,
            "evaluation": report,
        },
    }
    if explicit_supplier_pack:
        definition["supplier_pack_size"] = selected[2]
    if selected[5] is not None:
        definition["supplier_moq"] = selected[5]
    if supplier_reference is not None:
        definition["supplier_constraint_reference"] = supplier_reference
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
