# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Compare service-quantile reorder points with Stockpyl's cost-optimal (r,Q) policy."""

from __future__ import annotations

import argparse
import json
import sys
from importlib import import_module
from importlib.metadata import version
from math import exp, isfinite, pi, sqrt
from pathlib import Path
from statistics import NormalDist
from time import perf_counter
from typing import Any

from demand_forecast_kit.replenishment import reorder_point, safety_stock

DEMAND_PROFILES: tuple[tuple[str, float, float], ...] = (
    ("stable", 10.0, 2.0),
    ("variable", 10.0, 5.0),
    ("high-volume", 30.0, 6.0),
)
LEAD_TIMES: tuple[float, ...] = (1.0, 3.0, 7.0)
SERVICE_LEVELS: tuple[float, ...] = (0.8, 0.9, 0.95)
ORDER_QUANTITIES: tuple[float, ...] = (20.0, 50.0)
HOLDING_COST = 0.225
FIXED_ORDER_COST = 8.0
QUANTILE_GRID: tuple[float, ...] = (0.1, 0.5, 0.9, 0.99)


def _process_peak_rss_mb() -> float | None:
    try:
        resource = import_module("resource")
    except ImportError:  # pragma: no cover - unavailable on some platforms
        return None
    peak = float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    return peak / (1024.0 * 1024.0 if sys.platform == "darwin" else 1024.0)


def _normal_service_metrics(
    *,
    reorder_point_value: float,
    order_quantity: float,
    demand_mean: float,
    demand_sd: float,
    lead_time: float,
) -> dict[str, float]:
    mean_lead_time_demand = demand_mean * lead_time
    sd_lead_time_demand = demand_sd * sqrt(lead_time)
    distribution = NormalDist(
        mu=mean_lead_time_demand,
        sigma=sd_lead_time_demand,
    )
    z_score = (reorder_point_value - mean_lead_time_demand) / sd_lead_time_demand
    density = exp(-0.5 * z_score**2) / sqrt(2.0 * pi)
    cycle_service_level = distribution.cdf(reorder_point_value)
    expected_shortage = (
        sd_lead_time_demand * density
        + (mean_lead_time_demand - reorder_point_value)
        * (1.0 - cycle_service_level)
    )
    expected_end_inventory = (
        sd_lead_time_demand * density
        + (reorder_point_value - mean_lead_time_demand) * cycle_service_level
    )
    return {
        "cycle_service_level": cycle_service_level,
        "shortage_probability": 1.0 - cycle_service_level,
        "expected_shortage_units_per_protection_period": max(0.0, expected_shortage),
        "expected_end_inventory_units": max(0.0, expected_end_inventory),
        "fill_rate_proxy": max(
            0.0,
            min(1.0, 1.0 - max(0.0, expected_shortage) / order_quantity),
        ),
        "average_on_hand_proxy": max(
            0.0,
            reorder_point_value - mean_lead_time_demand + order_quantity / 2.0,
        ),
        "average_pipeline_inventory": mean_lead_time_demand,
    }


def _evaluate_case(
    *,
    profile_name: str,
    demand_mean: float,
    demand_sd: float,
    lead_time: float,
    service_level: float,
    order_quantity: float,
) -> dict[str, Any]:
    from stockpyl.rq import r_q_cost, r_q_optimal_r_for_q

    started = perf_counter()
    mean_lead_time_demand = demand_mean * lead_time
    sd_lead_time_demand = demand_sd * sqrt(lead_time)
    distribution = NormalDist(
        mu=mean_lead_time_demand,
        sigma=sd_lead_time_demand,
    )
    quantiles = {
        level: distribution.inv_cdf(level)
        for level in QUANTILE_GRID
    }
    current_reorder_point = reorder_point(
        quantiles,
        service_level=service_level,
    )
    current_safety_stock = safety_stock(
        reorder_point_value=current_reorder_point,
        expected_lead_time_demand=mean_lead_time_demand,
    )
    exact_quantile = distribution.inv_cdf(service_level)
    stockout_cost = HOLDING_COST * service_level / (1.0 - service_level)
    stockpyl_reorder_point = float(
        r_q_optimal_r_for_q(
            order_quantity,
            HOLDING_COST,
            stockout_cost,
            demand_mean,
            demand_sd,
            lead_time,
        )
    )
    current_policy_cost = float(
        r_q_cost(
            current_reorder_point,
            order_quantity,
            HOLDING_COST,
            stockout_cost,
            FIXED_ORDER_COST,
            demand_mean,
            demand_sd,
            lead_time,
        )
    )
    stockpyl_policy_cost = float(
        r_q_cost(
            stockpyl_reorder_point,
            order_quantity,
            HOLDING_COST,
            stockout_cost,
            FIXED_ORDER_COST,
            demand_mean,
            demand_sd,
            lead_time,
        )
    )
    current_metrics = _normal_service_metrics(
        reorder_point_value=current_reorder_point,
        order_quantity=order_quantity,
        demand_mean=demand_mean,
        demand_sd=demand_sd,
        lead_time=lead_time,
    )
    stockpyl_metrics = _normal_service_metrics(
        reorder_point_value=stockpyl_reorder_point,
        order_quantity=order_quantity,
        demand_mean=demand_mean,
        demand_sd=demand_sd,
        lead_time=lead_time,
    )
    values = (
        current_reorder_point,
        current_safety_stock,
        stockpyl_reorder_point,
        current_policy_cost,
        stockpyl_policy_cost,
        *current_metrics.values(),
        *stockpyl_metrics.values(),
    )
    if any(not isfinite(value) for value in values):
        raise RuntimeError(
            f"non-finite comparison result for {profile_name}/{lead_time}/{service_level}"
        )
    return {
        "demand_profile": profile_name,
        "demand_mean_per_period": demand_mean,
        "demand_sd_per_period": demand_sd,
        "demand_coefficient_of_variation": demand_sd / demand_mean,
        "lead_time_periods": lead_time,
        "order_quantity": order_quantity,
        "service_level_target": service_level,
        "holding_cost_per_unit_per_period": HOLDING_COST,
        "stockout_cost_per_unit_per_period": stockout_cost,
        "fixed_order_cost": FIXED_ORDER_COST,
        "lead_time_demand_mean": mean_lead_time_demand,
        "lead_time_demand_sd": sd_lead_time_demand,
        "current_quantile_reorder_point": current_reorder_point,
        "current_safety_stock": current_safety_stock,
        "stockpyl_cost_optimal_reorder_point": stockpyl_reorder_point,
        "stockpyl_implied_safety_stock": max(
            0.0, stockpyl_reorder_point - mean_lead_time_demand
        ),
        "normal_quantile_interpolation_error": (
            current_reorder_point - exact_quantile
        ),
        "current_policy_expected_cost_per_period": current_policy_cost,
        "stockpyl_policy_expected_cost_per_period": stockpyl_policy_cost,
        "expected_cost_difference_per_period": (
            current_policy_cost - stockpyl_policy_cost
        ),
        "current_policy_service_metrics": current_metrics,
        "stockpyl_policy_service_metrics": stockpyl_metrics,
        "runtime_seconds": perf_counter() - started,
    }


def run_comparison() -> dict[str, Any]:
    """Run a deterministic parameter grid under aligned normal-demand assumptions."""
    from stockpyl.rq import r_q_cost, r_q_optimal_r_for_q  # noqa: F401

    started = perf_counter()
    rows: list[dict[str, Any]] = []
    for profile_name, demand_mean, demand_sd in DEMAND_PROFILES:
        for lead_time in LEAD_TIMES:
            for service_level in SERVICE_LEVELS:
                for order_quantity in ORDER_QUANTITIES:
                    rows.append(
                        _evaluate_case(
                            profile_name=profile_name,
                            demand_mean=demand_mean,
                            demand_sd=demand_sd,
                            lead_time=lead_time,
                            service_level=service_level,
                            order_quantity=order_quantity,
                        )
                    )

    return {
        "schema_version": 1,
        "benchmark": "single-echelon-quantile-vs-stockpyl-rq",
        "provenance": {
            "reference_package": "stockpyl",
            "reference_version": version("stockpyl"),
            "reference_license": "MIT",
            "data_kind": "deterministic synthetic normal-demand parameter grid",
        },
        "assumptions": {
            "demand_distribution": "normal per-period demand",
            "lead_time_demand": "normal with mean=lambda*L and sd=sigma*sqrt(L)",
            "current_policy": "cumulative lead-time quantile at declared service level",
            "stockpyl_policy": "cost-optimal reorder point r for fixed order quantity Q",
            "cost_function": "both reorder points evaluated by Stockpyl r_q_cost",
            "service_target_cost_mapping": (
                "stockout_cost / (stockout_cost + holding_cost) equals the "
                "declared service target before fixed-Q optimization"
            ),
            "stockout_semantics": (
                "Stockpyl's expected stockout-cost model; no lost-sales execution "
                "or WMS backorder simulation is performed."
            ),
            "quantile_interpolation_grid": list(QUANTILE_GRID),
            "demand_profiles": [
                {"name": name, "mean": mean, "sd": sd}
                for name, mean, sd in DEMAND_PROFILES
            ],
            "lead_times": list(LEAD_TIMES),
            "service_levels": list(SERVICE_LEVELS),
            "order_quantities": list(ORDER_QUANTITIES),
            "case_count": len(rows),
        },
        "results": rows,
        "runtime_seconds": perf_counter() - started,
        "process_peak_rss_mb": _process_peak_rss_mb(),
        "memory_measurement_scope": (
            "Process-wide high-water mark; not isolated per policy or library."
        ),
        "limitations": [
            "The quantile policy targets a declared service level; the Stockpyl (r,Q) "
            "policy minimizes expected cost for fixed Q. Their reorder points need not match.",
            "The service metrics are analytic normal-loss proxies, not observed service "
            "or simulated lost-sales results.",
            "The average on-hand and fill-rate fields are approximations under the "
            "stated continuous-review normal-demand assumptions.",
            "Demand is normal and lead time is fixed; intermittent, seasonal, correlated, "
            "and stochastic-lead-time demand require separate models.",
            "No multi-echelon SSM/GSM comparison is claimed because the local product "
            "has no directly comparable network policy contract.",
            "Synthetic results do not establish real inventory savings, physical receipts, "
            "or supplier lead-time truth.",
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
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
        + "\n",
        encoding="utf-8",
    )
    errors = [abs(row["normal_quantile_interpolation_error"]) for row in payload["results"]]
    cost_deltas = [row["expected_cost_difference_per_period"] for row in payload["results"]]
    print(
        json.dumps(
            {
                "case_count": len(payload["results"]),
                "max_quantile_interpolation_error": max(errors),
                "max_stockpyl_cost_regret": max(cost_deltas),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
