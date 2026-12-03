"""Inventory replenishment decisions from demand quantile curves."""

from __future__ import annotations

from bisect import bisect_left
from collections.abc import Mapping
from dataclasses import dataclass
from math import ceil, isfinite


@dataclass(frozen=True, slots=True)
class OrderRecommendation:
    """Newsvendor order decision, base-stock target, and selected service level."""

    quantity: int
    target_stock_level: float
    inventory_position: float
    target_service_level: float
    unrounded_quantity: float
    safety_stock_multiplier: float = 1.0
    supplier_moq: int | None = None
    pack_size: int = 1


def newsvendor_order(
    lead_time_demand_quantiles: Mapping[float, float],
    *,
    underage_cost: float,
    overage_cost: float,
    inventory_position: float,
    pack_size: int = 1,
    supplier_moq: int | None = None,
    safety_stock_multiplier: float = 1.0,
) -> OrderRecommendation:
    """Return a constrained supplier order using a newsvendor critical fractile.

    The input must describe cumulative demand over the complete protection period
    (lead time plus review period when periodic review is enabled). Summing
    per-step marginal quantiles is not a statistically valid substitute.

    Inventory position is on-hand stock plus confirmed/on-order stock minus
    backorders. The safety-stock multiplier scales the target-quantile premium above the
    median: Q50 + multiplier * (Qtarget - Q50). A positive raw order is raised
    to supplier MOQ when present, then rounded up to the supplier pack multiple.
    """
    if (
        not isfinite(underage_cost)
        or not isfinite(overage_cost)
        or underage_cost <= 0.0
        or overage_cost <= 0.0
    ):
        raise ValueError("underage_cost and overage_cost must be finite and positive")
    if not isfinite(inventory_position):
        raise ValueError("inventory_position must be finite")
    if type(pack_size) is not int or pack_size < 1:
        raise ValueError("pack_size must be a positive integer")
    if supplier_moq is not None and (type(supplier_moq) is not int or supplier_moq < 1):
        raise ValueError("supplier_moq must be a positive integer when provided")
    if (
        isinstance(safety_stock_multiplier, bool)
        or not isinstance(safety_stock_multiplier, (int, float))
        or not isfinite(float(safety_stock_multiplier))
        or safety_stock_multiplier < 0
        or safety_stock_multiplier > 10
    ):
        raise ValueError("safety_stock_multiplier must be finite and between 0 and 10")
    if not lead_time_demand_quantiles:
        raise ValueError("at least one lead-time demand quantile is required")

    normalized: dict[float, float] = {}
    for raw_level, raw_value in lead_time_demand_quantiles.items():
        level = float(raw_level)
        value = float(raw_value)
        if not isfinite(level) or not 0.0 < level < 1.0:
            raise ValueError("quantile levels must be finite and strictly between 0 and 1")
        if level in normalized:
            raise ValueError("quantile levels must be unique")
        if not isfinite(value) or value < 0.0:
            raise ValueError("demand quantiles must be finite and non-negative")
        normalized[level] = value

    levels = tuple(sorted(normalized))
    values = tuple(normalized[level] for level in levels)
    if any(left > right for left, right in zip(values, values[1:], strict=False)):
        raise ValueError("demand values must be non-decreasing across quantile levels")

    target_service_level = underage_cost / (underage_cost + overage_cost)
    if target_service_level < levels[0] or target_service_level > levels[-1]:
        raise ValueError("quantile curve must bracket the target service level")

    def interpolate(level: float) -> float:
        upper = bisect_left(levels, level)
        if upper >= len(levels):
            raise ValueError("quantile curve must bracket the requested service level")
        if levels[upper] == level:
            return values[upper]
        lower = upper - 1
        weight = (level - levels[lower]) / (levels[upper] - levels[lower])
        return values[lower] + weight * (values[upper] - values[lower])

    target_stock_level = interpolate(target_service_level)
    safety_stock_multiplier = float(safety_stock_multiplier)
    if safety_stock_multiplier != 1.0:
        if target_service_level < 0.5 or levels[0] > 0.5 or levels[-1] < 0.5:
            raise ValueError(
                "safety_stock_multiplier requires a target service level >= 0.5 "
                "and a quantile curve bracketing 0.5"
            )
        median_demand = interpolate(0.5)
        target_stock_level = median_demand + safety_stock_multiplier * (
            target_stock_level - median_demand
        )

    unrounded_quantity = max(0.0, target_stock_level - inventory_position)
    if unrounded_quantity:
        minimum_quantity = max(unrounded_quantity, float(supplier_moq or 0))
        rounded_quantity = ceil(minimum_quantity / pack_size) * pack_size
    else:
        rounded_quantity = 0
    return OrderRecommendation(
        quantity=rounded_quantity,
        target_stock_level=target_stock_level,
        inventory_position=inventory_position,
        target_service_level=target_service_level,
        unrounded_quantity=unrounded_quantity,
        safety_stock_multiplier=safety_stock_multiplier,
        supplier_moq=supplier_moq,
        pack_size=pack_size,
    )
