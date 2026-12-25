"""Reproducible, advisory comparison of replenishment policies and scenarios."""

from __future__ import annotations

import hashlib
import json
import random
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from math import fsum, isfinite
from typing import Any

from demand_forecast_kit.inventory import (
    InventoryEvaluationReport,
    InventoryScenario,
    evaluate_inventory_policy,
)


@dataclass(frozen=True, slots=True)
class InventoryPolicy:
    """Decision and realized-cost parameters for one replenishment policy."""

    underage_cost: float
    overage_cost: float
    holding_cost_per_unit: float
    shortage_cost_per_unit: float
    pack_size: int = 1
    review_period_days: int = 0
    safety_stock_multiplier: float = 1.0
    supplier_constraints: Mapping[str, Mapping[str, object]] | None = None


@dataclass(frozen=True, slots=True)
class MetricInterval:
    """Deterministic percentile interval from scenario bootstrap resampling."""

    lower: float
    upper: float


@dataclass(frozen=True, slots=True)
class PolicyScenarioEvaluation:
    """One policy's realized outcomes and bootstrap uncertainty intervals."""

    report: InventoryEvaluationReport
    average_cost_interval: MetricInterval
    fill_rate_interval: MetricInterval
    cycle_service_level_interval: MetricInterval


@dataclass(frozen=True, slots=True)
class ReplenishmentScenarioComparison:
    """Versioned, deterministic, advisory comparison result."""

    schema_version: str
    comparison_id: str
    input_fingerprint: str
    output_fingerprint: str
    seed: int
    bootstrap_samples: int
    source_kind: str
    source_assumptions: tuple[str, ...]
    evidence_reference: str | None
    scenario_count: int
    lead_time_days_distribution: Mapping[int, float]
    scenario_manifest: tuple[Mapping[str, Any], ...]
    policy_definitions: Mapping[str, Mapping[str, Any]]
    ranking: tuple[str, ...]
    policies: Mapping[str, PolicyScenarioEvaluation]


def _canonical_json(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _quantile_payload(values: Mapping[float, float]) -> list[list[float]]:
    return [[float(level), float(value)] for level, value in sorted(values.items())]


def _scenario_payload(scenario: InventoryScenario) -> dict[str, Any]:
    protection_quantiles = scenario.protection_period_demand_quantiles
    realized_protection = scenario.realized_protection_period_demand
    return {
        "scenario_id": scenario.scenario_id,
        "lead_time_demand_quantiles": _quantile_payload(
            scenario.lead_time_demand_quantiles
        ),
        "realized_lead_time_demand": float(scenario.realized_lead_time_demand),
        "inventory_position": float(scenario.inventory_position),
        "lead_time_days": scenario.lead_time_days,
        "protection_period_demand_quantiles": (
            {
                str(horizon): _quantile_payload(quantiles)
                for horizon, quantiles in sorted(protection_quantiles.items())
            }
            if protection_quantiles is not None
            else None
        ),
        "realized_protection_period_demand": (
            {str(horizon): float(value) for horizon, value in sorted(realized_protection.items())}
            if realized_protection is not None
            else None
        ),
        "supplier_id": scenario.supplier_id,
        "max_order_quantity": scenario.max_order_quantity,
        "capacity_source_kind": scenario.capacity_source_kind,
        "capacity_evidence_reference": scenario.capacity_evidence_reference,
    }


def _policy_payload(policy: InventoryPolicy) -> dict[str, Any]:
    constraints = policy.supplier_constraints
    return {
        "underage_cost": float(policy.underage_cost),
        "overage_cost": float(policy.overage_cost),
        "holding_cost_per_unit": float(policy.holding_cost_per_unit),
        "shortage_cost_per_unit": float(policy.shortage_cost_per_unit),
        "pack_size": policy.pack_size,
        "review_period_days": policy.review_period_days,
        "safety_stock_multiplier": float(policy.safety_stock_multiplier),
        "supplier_constraints": (
            {
                supplier: dict(sorted(terms.items()))
                for supplier, terms in sorted(constraints.items())
            }
            if constraints is not None
            else None
        ),
    }


def _percentile(values: Sequence[float], quantile: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * quantile
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * fraction


def _bootstrap_intervals(
    report: InventoryEvaluationReport, *, seed: int, samples: int
) -> tuple[MetricInterval, MetricInterval, MetricInterval]:
    outcomes = report.scenarios
    count = len(outcomes)
    rng = random.Random(seed)
    mean_costs: list[float] = []
    fill_rates: list[float] = []
    service_levels: list[float] = []
    for _ in range(samples):
        selected = [outcomes[rng.randrange(count)] for _ in range(count)]
        demand = fsum(item.realized_demand for item in selected)
        fulfilled = fsum(item.fulfilled_demand for item in selected)
        mean_costs.append(fsum(item.total_cost for item in selected) / count)
        fill_rates.append(1.0 if demand == 0.0 else fulfilled / demand)
        service_levels.append(sum(item.cycle_service for item in selected) / count)

    def interval(values: Sequence[float]) -> MetricInterval:
        return MetricInterval(
            lower=_percentile(values, 0.025),
            upper=_percentile(values, 0.975),
        )

    return interval(mean_costs), interval(fill_rates), interval(service_levels)


def compare_inventory_policies(
    scenarios: Sequence[InventoryScenario],
    policies: Mapping[str, InventoryPolicy],
) -> dict[str, InventoryEvaluationReport]:
    """Evaluate two or more named policies against exactly the same scenarios."""
    if len(policies) < 2:
        raise ValueError("at least two named inventory policies are required")
    if any(not name.strip() for name in policies):
        raise ValueError("policy names must not be blank")
    return {
        name: evaluate_inventory_policy(
            scenarios,
            underage_cost=policy.underage_cost,
            overage_cost=policy.overage_cost,
            holding_cost_per_unit=policy.holding_cost_per_unit,
            shortage_cost_per_unit=policy.shortage_cost_per_unit,
            pack_size=policy.pack_size,
            review_period_days=policy.review_period_days,
            safety_stock_multiplier=policy.safety_stock_multiplier,
            supplier_constraints=policy.supplier_constraints,
        )
        for name, policy in policies.items()
    }


def compare_replenishment_scenarios(
    scenarios: Sequence[InventoryScenario],
    policies: Mapping[str, InventoryPolicy],
    *,
    source_kind: str,
    source_assumptions: Sequence[str],
    seed: int,
    bootstrap_samples: int = 1000,
    evidence_reference: str | None = None,
) -> ReplenishmentScenarioComparison:
    """Compare policies on a common lead-time scenario set with reproducible uncertainty.

    The result is advisory only. It does not register, activate, or modify any
    policy. Observed inputs require a traceable evidence reference; simulated
    inputs remain explicitly labelled as simulation.
    """
    if source_kind not in {"observed", "simulated"}:
        raise ValueError("source_kind must be observed or simulated")
    if source_kind == "observed" and (
        not isinstance(evidence_reference, str) or not evidence_reference.strip()
    ):
        raise ValueError("observed scenarios require a non-blank evidence_reference")
    if evidence_reference is not None and not evidence_reference.strip():
        raise ValueError("evidence_reference must not be blank when supplied")
    assumptions = tuple(item.strip() for item in source_assumptions if item.strip())
    if not assumptions:
        raise ValueError("source_assumptions must explain scenario inputs and assumptions")
    if type(seed) is not int or seed < 0:
        raise ValueError("seed must be a non-negative integer")
    if type(bootstrap_samples) is not int or not 100 <= bootstrap_samples <= 20_000:
        raise ValueError("bootstrap_samples must be between 100 and 20000")
    if not scenarios:
        raise ValueError("at least one lead-time scenario is required")
    if len(policies) < 2:
        raise ValueError("at least two named inventory policies are required")
    if any(not name.strip() for name in policies):
        raise ValueError("policy names must not be blank")
    if any(
        type(scenario.lead_time_days) is not int or scenario.lead_time_days < 1
        for scenario in scenarios
    ):
        raise ValueError("every scenario must declare a positive lead_time_days")
    for scenario in scenarios:
        try:
            realized_demand = float(scenario.realized_lead_time_demand)
        except (TypeError, ValueError) as error:
            raise ValueError(
                "realized lead-time demand must be finite and non-negative"
            ) from error
        if (
            isinstance(scenario.realized_lead_time_demand, bool)
            or not isfinite(realized_demand)
            or realized_demand < 0
        ):
            raise ValueError("realized lead-time demand must be finite and non-negative")

    ordered_scenarios = tuple(sorted(scenarios, key=lambda item: item.scenario_id))
    if len({item.scenario_id for item in ordered_scenarios}) != len(ordered_scenarios):
        raise ValueError("scenario identifiers must be unique")

    lead_time_counts: dict[int, int] = {}
    for scenario in ordered_scenarios:
        assert scenario.lead_time_days is not None
        lead_time_counts[scenario.lead_time_days] = (
            lead_time_counts.get(scenario.lead_time_days, 0) + 1
        )
    lead_time_distribution = {
        days: count / len(ordered_scenarios)
        for days, count in sorted(lead_time_counts.items())
    }

    input_payload = {
        "schema_version": "1.0",
        "source_kind": source_kind,
        "source_assumptions": assumptions,
        "evidence_reference": evidence_reference,
        "seed": seed,
        "bootstrap_samples": bootstrap_samples,
        "scenarios": [_scenario_payload(item) for item in ordered_scenarios],
        "policies": {
            name: _policy_payload(policies[name]) for name in sorted(policies)
        },
    }
    input_fingerprint = hashlib.sha256(_canonical_json(input_payload).encode()).hexdigest()
    reports = compare_inventory_policies(ordered_scenarios, policies)

    evaluations: dict[str, PolicyScenarioEvaluation] = {}
    for name in sorted(reports):
        report = reports[name]
        policy_seed = int(hashlib.sha256(name.encode()).hexdigest()[:8], 16) ^ seed
        cost_interval, fill_interval, service_interval = _bootstrap_intervals(
            report, seed=policy_seed, samples=bootstrap_samples
        )
        evaluations[name] = PolicyScenarioEvaluation(
            report=report,
            average_cost_interval=cost_interval,
            fill_rate_interval=fill_interval,
            cycle_service_level_interval=service_interval,
        )

    ranking = tuple(
        sorted(
            evaluations,
            key=lambda name: (evaluations[name].report.average_cost_per_scenario, name),
        )
    )
    output_payload = {
        "input_fingerprint": input_fingerprint,
        "ranking": ranking,
        "lead_time_days_distribution": lead_time_distribution,
        "policies": {
            name: {
                "report": asdict(evaluation.report),
                "average_cost_interval": asdict(evaluation.average_cost_interval),
                "fill_rate_interval": asdict(evaluation.fill_rate_interval),
                "cycle_service_level_interval": asdict(
                    evaluation.cycle_service_level_interval
                ),
            }
            for name, evaluation in sorted(evaluations.items())
        },
    }
    output_fingerprint = hashlib.sha256(_canonical_json(output_payload).encode()).hexdigest()
    return ReplenishmentScenarioComparison(
        schema_version="1.0",
        comparison_id=input_fingerprint[:20],
        input_fingerprint=input_fingerprint,
        output_fingerprint=output_fingerprint,
        seed=seed,
        bootstrap_samples=bootstrap_samples,
        source_kind=source_kind,
        source_assumptions=assumptions,
        evidence_reference=evidence_reference,
        scenario_count=len(ordered_scenarios),
        lead_time_days_distribution=lead_time_distribution,
        scenario_manifest=tuple(_scenario_payload(item) for item in ordered_scenarios),
        policy_definitions={
            name: _policy_payload(policies[name]) for name in sorted(policies)
        },
        ranking=ranking,
        policies=evaluations,
    )
