# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Evaluate replenishment decisions against realized lead-time demand."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from math import fsum, isfinite, lcm

from demand_forecast_kit.decisions import OrderRecommendation, newsvendor_order


@dataclass(frozen=True, slots=True)
class InventoryScenario:
    """One independent replenishment opportunity at a forecast origin.

    Quantiles must describe cumulative demand over the complete replenishment
    lead time. They must not be assembled by summing marginal daily quantiles.
    """

    scenario_id: str
    lead_time_demand_quantiles: Mapping[float, float]
    realized_lead_time_demand: float
    inventory_position: float
    lead_time_days: int | None = None
    protection_period_demand_quantiles: Mapping[int, Mapping[float, float]] | None = None
    realized_protection_period_demand: Mapping[int, float] | None = None
    supplier_id: str | None = None
    max_order_quantity: int | None = None
    capacity_source_kind: str | None = None
    capacity_evidence_reference: str | None = None


@dataclass(frozen=True, slots=True)
class ScenarioDecision:
    """Order and realized outcome for one scenario."""

    scenario_id: str
    recommendation: OrderRecommendation
    realized_demand: float
    available_supply: float
    fulfilled_demand: float
    ending_inventory: float
    shortage_units: float
    holding_cost: float
    shortage_cost: float
    total_cost: float
    cycle_service: bool
    capacity_limited: bool = False
    capacity_limit_units: int | None = None


@dataclass(frozen=True, slots=True)
class InventoryEvaluationReport:
    """Aggregate, auditable inventory-policy outcomes."""

    scenarios: tuple[ScenarioDecision, ...]
    scenario_count: int
    total_demand: float
    total_fulfilled_demand: float
    total_ordered_units: int
    total_shortage_units: float
    total_ending_inventory: float
    total_holding_cost: float
    total_shortage_cost: float
    total_cost: float
    fill_rate: float
    cycle_service_level: float
    average_cost_per_scenario: float
    capacity_limited_scenario_count: int = 0


def evaluate_inventory_policy(
    scenarios: Sequence[InventoryScenario],
    *,
    underage_cost: float,
    overage_cost: float,
    holding_cost_per_unit: float,
    shortage_cost_per_unit: float,
    pack_size: int = 1,
    review_period_days: int = 0,
    safety_stock_multiplier: float = 1.0,
    supplier_constraints: Mapping[str, Mapping[str, object]] | None = None,
) -> InventoryEvaluationReport:
    """Evaluate a newsvendor replenishment policy on realized lead-time outcomes.

    Inventory position is treated as the available supply for the complete
    lead-time window (on-hand + confirmed inbound - backorders). The evaluator
    assumes no intra-window replenishment or salvage value. It reports
    cycle-service and unit fill-rate separately; neither is a substitute for
    the other. Scenario costs use explicit realized holding/shortage rates,
    while underage/overage costs determine the policy's target quantile.
    """
    if not scenarios:
        raise ValueError("at least one inventory scenario is required")
    if type(review_period_days) is not int or not 0 <= review_period_days <= 365:
        raise ValueError("review_period_days must be an integer between 0 and 365")
    if (
        isinstance(safety_stock_multiplier, bool)
        or not isfinite(float(safety_stock_multiplier))
        or safety_stock_multiplier < 0
    ):
        raise ValueError("safety_stock_multiplier must be finite and non-negative")
    constraints = supplier_constraints or {}
    for name, value in (
        ("holding_cost_per_unit", holding_cost_per_unit),
        ("shortage_cost_per_unit", shortage_cost_per_unit),
    ):
        if not isfinite(value) or value < 0.0:
            raise ValueError(f"{name} must be finite and non-negative")

    seen_ids: set[str] = set()
    outcomes: list[ScenarioDecision] = []
    for scenario in scenarios:
        if not scenario.scenario_id.strip():
            raise ValueError("scenario_id must not be blank")
        if scenario.scenario_id in seen_ids:
            raise ValueError(f"duplicate scenario_id: {scenario.scenario_id}")
        seen_ids.add(scenario.scenario_id)
        quantiles = scenario.lead_time_demand_quantiles
        realized_demand = scenario.realized_lead_time_demand
        if review_period_days:
            if type(scenario.lead_time_days) is not int or scenario.lead_time_days < 1:
                raise ValueError("periodic review requires a positive scenario lead_time_days")
            horizon = scenario.lead_time_days + review_period_days
            if (
                scenario.protection_period_demand_quantiles is None
                or scenario.realized_protection_period_demand is None
                or horizon not in scenario.protection_period_demand_quantiles
                or horizon not in scenario.realized_protection_period_demand
            ):
                raise ValueError(
                    f"scenario {scenario.scenario_id} lacks observed/forecast "
                    f"protection-period data for {horizon} days"
                )
            quantiles = scenario.protection_period_demand_quantiles[horizon]
            realized_demand = float(scenario.realized_protection_period_demand[horizon])
        if not isfinite(realized_demand) or realized_demand < 0.0:
            demand_label = (
                "realized lead-time demand"
                if review_period_days == 0
                else "realized protection-period demand"
            )
            raise ValueError(f"{demand_label} must be finite and non-negative")
        if not isfinite(scenario.inventory_position):
            raise ValueError("inventory_position must be finite")
        minimum_order_quantity = 0
        supplier_pack_size = 1
        if scenario.supplier_id and not constraints:
            raise ValueError(f"supplier terms are required for supplier {scenario.supplier_id!r}")
        if constraints:
            if not scenario.supplier_id:
                raise ValueError("supplier constraints require supplier_id on every scenario")
            constraint = constraints.get(scenario.supplier_id)
            if constraint is None:
                raise ValueError(
                    f"missing supplier constraints for supplier {scenario.supplier_id!r}"
                )
            minimum_order_quantity = constraint.get("minimum_order_quantity")
            supplier_pack_size = constraint.get("pack_size")
            evidence_reference = constraint.get("evidence_reference")
            if (
                type(minimum_order_quantity) is not int
                or minimum_order_quantity < 0
                or type(supplier_pack_size) is not int
                or supplier_pack_size < 1
                or not isinstance(evidence_reference, str)
                or not evidence_reference.strip()
            ):
                raise ValueError("supplier constraints are incomplete or invalid")

        recommendation = newsvendor_order(
            quantiles,
            underage_cost=underage_cost,
            overage_cost=overage_cost,
            inventory_position=scenario.inventory_position,
            pack_size=pack_size,
            safety_stock_multiplier=safety_stock_multiplier,
            minimum_order_quantity=minimum_order_quantity,
            supplier_pack_size=supplier_pack_size,
        )
        capacity_limited = False
        capacity_limit_units = scenario.max_order_quantity
        if capacity_limit_units is None:
            if (
                scenario.capacity_source_kind is not None
                or scenario.capacity_evidence_reference is not None
            ):
                raise ValueError("capacity metadata requires max_order_quantity")
        else:
            if type(capacity_limit_units) is not int or capacity_limit_units < 0:
                raise ValueError("max_order_quantity must be a non-negative integer")
            if scenario.capacity_source_kind not in {"observed", "simulated"}:
                raise ValueError("capacity_source_kind must be observed or simulated")
            if scenario.capacity_evidence_reference is not None and (
                not isinstance(scenario.capacity_evidence_reference, str)
                or not scenario.capacity_evidence_reference.strip()
            ):
                raise ValueError("capacity_evidence_reference must be a non-blank string")
            if scenario.capacity_source_kind == "observed" and (
                not isinstance(scenario.capacity_evidence_reference, str)
                or not scenario.capacity_evidence_reference.strip()
            ):
                raise ValueError("observed capacity requires capacity_evidence_reference")
            effective_pack_size = lcm(pack_size, supplier_pack_size)
            feasible_capacity = (
                capacity_limit_units // effective_pack_size
            ) * effective_pack_size
            if recommendation.quantity > 0 and feasible_capacity < minimum_order_quantity:
                raise ValueError(
                    f"scenario {scenario.scenario_id} capacity cannot satisfy "
                    "supplier minimum order"
                )
            if recommendation.quantity > feasible_capacity:
                recommendation = replace(recommendation, quantity=feasible_capacity)
                capacity_limited = True
        available_supply = scenario.inventory_position + recommendation.quantity
        fulfilled = min(realized_demand, max(0.0, available_supply))
        shortage = max(0.0, realized_demand - available_supply)
        ending_inventory = max(0.0, available_supply - realized_demand)
        holding_cost = ending_inventory * holding_cost_per_unit
        shortage_cost = shortage * shortage_cost_per_unit
        outcomes.append(
            ScenarioDecision(
                scenario_id=scenario.scenario_id,
                recommendation=recommendation,
                realized_demand=realized_demand,
                available_supply=available_supply,
                fulfilled_demand=fulfilled,
                ending_inventory=ending_inventory,
                shortage_units=shortage,
                holding_cost=holding_cost,
                shortage_cost=shortage_cost,
                total_cost=holding_cost + shortage_cost,
                cycle_service=shortage == 0.0,
                capacity_limited=capacity_limited,
                capacity_limit_units=capacity_limit_units,
            )
        )

    total_demand = fsum(item.realized_demand for item in outcomes)
    total_fulfilled = fsum(item.fulfilled_demand for item in outcomes)
    total_shortage = fsum(item.shortage_units for item in outcomes)
    total_ending = fsum(item.ending_inventory for item in outcomes)
    total_holding = fsum(item.holding_cost for item in outcomes)
    total_shortage_cost = fsum(item.shortage_cost for item in outcomes)
    count = len(outcomes)
    return InventoryEvaluationReport(
        scenarios=tuple(outcomes),
        scenario_count=count,
        total_demand=total_demand,
        total_fulfilled_demand=total_fulfilled,
        total_ordered_units=sum(item.recommendation.quantity for item in outcomes),
        total_shortage_units=total_shortage,
        total_ending_inventory=total_ending,
        total_holding_cost=total_holding,
        total_shortage_cost=total_shortage_cost,
        total_cost=total_holding + total_shortage_cost,
        fill_rate=1.0 if total_demand == 0.0 else total_fulfilled / total_demand,
        cycle_service_level=sum(item.cycle_service for item in outcomes) / count,
        average_cost_per_scenario=(total_holding + total_shortage_cost) / count,
        capacity_limited_scenario_count=sum(item.capacity_limited for item in outcomes),
    )
