# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Compare quantile-based reorder points with Stockpyl's (r,Q) optimizer."""

from __future__ import annotations

import argparse
import json
from importlib.metadata import version
from math import isfinite
from pathlib import Path
from statistics import NormalDist
from typing import Any

from demand_forecast_kit.replenishment import reorder_point, safety_stock

SCENARIOS: tuple[dict[str, Any], ...] = (
    {
        "scenario": "stable-short-lead-time",
        "demand_mean_per_day": 10.0,
        "demand_sd_per_day": 2.0,
        "lead_time_days": 3.0,
        "order_quantity": 20.0,
        "service_level": 0.9,
    },
    {
        "scenario": "variable-demand-long-lead-time",
        "demand_mean_per_day": 10.0,
        "demand_sd_per_day": 5.0,
        "lead_time_days": 5.0,
        "order_quantity": 50.0,
        "service_level": 0.9,
    },
    {
        "scenario": "intermittent-high-relative-variance",
        "demand_mean_per_day": 2.0,
        "demand_sd_per_day": 3.0,
        "lead_time_days": 7.0,
        "order_quantity": 10.0,
        "service_level": 0.9,
    },
)

HOLDING_COST = 0.225
STOCKOUT_COST = 7.5
FIXED_ORDER_COST = 8.0


def _normal_lead_time_quantiles(mean: float, sd: float, levels: tuple[float, ...]) -> dict[float, float]:
    distribution = NormalDist(mu=mean, sigma=sd)
    return {
        level: max(0.0, distribution.inv_cdf(level))
        for level in levels
    }


def run_comparison() -> dict[str, Any]:
    """Run a reproducible single-echelon comparison under aligned assumptions."""
    try:
        from stockpyl.rq import r_q_cost, r_q_optimal_r_for_q
    except ImportError as exc:
        raise RuntimeError('Install the optional "inventory-research" extra to run Stockpyl.') from exc

    rows: list[dict[str, Any]] = []
    for scenario in SCENARIOS:
        mean = float(scenario["demand_mean_per_day"])
        sd = float(scenario["demand_sd_per_day"])
        lead_time = float(scenario["lead_time_days"])
        order_quantity = float(scenario["order_quantity"])
        service_level = float(scenario["service_level"])
        lead_time_mean = mean * lead_time
        lead_time_sd = sd * lead_time**0.5
        quantiles = _normal_lead_time_quantiles(
            lead_time_mean, lead_time_sd, (0.1, 0.5, 0.9, 0.99)
        )
        current_reorder_point = reorder_point(quantiles, service_level=service_level)
        current_safety_stock = safety_stock(
            reorder_point_value=current_reorder_point,
            expected_lead_time_demand=lead_time_mean,
        )
        stockpyl_reorder_point = float(
            r_q_optimal_r_for_q(
                order_quantity,
                HOLDING_COST,
                STOCKOUT_COST,
                mean,
                sd,
                lead_time,
            )
        )
        current_policy_cost = float(
            r_q_cost(
                current_reorder_point,
                order_quantity,
                HOLDING_COST,
                STOCKOUT_COST,
                FIXED_ORDER_COST,
                mean,
                sd,
                lead_time,
            )
        )
        stockpyl_policy_cost = float(
            r_q_cost(
                stockpyl_reorder_point,
                order_quantity,
                HOLDING_COST,
                STOCKOUT_COST,
                FIXED_ORDER_COST,
                mean,
                sd,
                lead_time,
            )
        )
        values = (
            current_reorder_point,
            current_safety_stock,
            stockpyl_reorder_point,
            current_policy_cost,
            stockpyl_policy_cost,
        )
        if any(not isfinite(value) for value in values):
            raise RuntimeError(f"non-finite comparison result for {scenario['scenario']}")
        rows.append(
            {
                **scenario,
                "lead_time_demand_mean": lead_time_mean,
                "lead_time_demand_sd": lead_time_sd,
                "current_quantile_reorder_point": current_reorder_point,
                "current_safety_stock": current_safety_stock,
                "stockpyl_cost_optimal_reorder_point": stockpyl_reorder_point,
                "stockpyl_implied_safety_stock": max(
                    0.0, stockpyl_reorder_point - lead_time_mean
                ),
                "current_policy_cost_per_day": current_policy_cost,
                "stockpyl_policy_cost_per_day": stockpyl_policy_cost,
                "cost_difference_per_day": current_policy_cost - stockpyl_policy_cost,
                "reorder_point_difference": current_reorder_point - stockpyl_reorder_point,
            }
        )

    return {
        "schema_version": 1,
        "benchmark": "single-echelon-quantile-vs-stockpyl-rq",
        "provenance": {
            "reference_package": "stockpyl",
            "reference_version": version("stockpyl"),
            "reference_license": "MIT",
            "data_kind": "deterministic synthetic normal-demand scenarios",
        },
        "assumptions": {
            "demand_distribution": "normal per-period demand",
            "lead_time_demand": "normal with mean=lambda*L and sd=sigma*sqrt(L)",
            "holding_cost_per_unit_per_day": HOLDING_COST,
            "stockout_cost_per_unit_per_day": STOCKOUT_COST,
            "fixed_order_cost": FIXED_ORDER_COST,
            "stockpyl_policy": "(r,Q), with Q held fixed per scenario and r optimized",
            "current_policy": "quantile-based reorder point at declared service level",
        },
        "results": rows,
        "limitations": [
            "The two policies optimize different objectives: a target quantile versus expected cost under a fixed Q and fixed ordering cost.",
            "The normal demand model is synthetic and may assign negative support before the demand quantiles are clipped at zero.",
            "No empirical demand or supplier lead-time evidence is used.",
            "No multi-echelon or correlated-demand optimization is compared in this first harness.",
            "Cost values are only comparable within each declared synthetic scenario and cost unit.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("artifacts/stockpyl-safety-stock-comparison.json"),
    )
    args = parser.parse_args()
    payload = run_comparison()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(payload["results"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
