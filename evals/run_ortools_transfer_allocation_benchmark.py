# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Benchmark OR-Tools transfer allocation against a deterministic greedy baseline."""

from __future__ import annotations

import argparse
import json
import sys
from importlib import import_module
from importlib.metadata import version
from pathlib import Path
from time import perf_counter
from typing import Any

from demand_forecast_kit.transfer_allocation import (
    TransferLane,
    WarehouseDemand,
    WarehouseInventory,
    allocate_greedy_interwarehouse_transfers,
    allocate_interwarehouse_transfers,
)

PLANNING_TIME = "2026-01-01T00:00:00Z"


def _inventory(warehouse: str, units: int) -> WarehouseInventory:
    return WarehouseInventory(
        warehouse_id=warehouse,
        sku_id="synthetic-sku",
        lot_id=f"lot-{warehouse}",
        as_of=PLANNING_TIME,
        available_units=units,
        protection_floor_units=0,
    )


def _lane(
    source: str, destination: str, unit_cost: int, capacity_units: int, transit_days: int
) -> TransferLane:
    return TransferLane(
        source_warehouse_id=source,
        destination_warehouse_id=destination,
        unit_cost=unit_cost,
        capacity_units=capacity_units,
        transit_days=transit_days,
        lane_id=f"{source}-{destination}-{unit_cost}-{transit_days}-ambient-EUR",
        currency="EUR",
    )


def _scenarios() -> tuple[dict[str, Any], ...]:
    return (
        {
            "name": "competing-destination-global-optimum",
            "inventory": (_inventory("A", 4), _inventory("C", 4)),
            "lanes": (
                _lane("A", "B", 1, 4, 1),
                _lane("A", "D", 2, 4, 1),
                _lane("C", "B", 3, 4, 2),
            ),
            "demands": (
                WarehouseDemand("B", "synthetic-sku", 4),
                WarehouseDemand("D", "synthetic-sku", 4),
            ),
        },
        {
            "name": "capacity-constrained-network",
            "inventory": (
                _inventory("A", 12),
                _inventory("C", 9),
                _inventory("E", 6),
            ),
            "lanes": (
                _lane("A", "B", 2, 5, 1),
                _lane("A", "D", 4, 4, 2),
                _lane("C", "B", 3, 6, 2),
                _lane("C", "D", 1, 3, 3),
                _lane("E", "D", 5, 6, 1),
            ),
            "demands": (
                WarehouseDemand("B", "synthetic-sku", 9, priority=1),
                WarehouseDemand("D", "synthetic-sku", 10),
            ),
        },
        {
            "name": "unreachable-demand",
            "inventory": (_inventory("A", 10),),
            "lanes": (),
            "demands": (WarehouseDemand("Z", "synthetic-sku", 7),),
        },
    )


def _peak_rss_mb() -> float | None:
    try:
        resource = import_module("resource")
    except ImportError:  # pragma: no cover - unavailable on some platforms
        return None
    peak = float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    return peak / (1024.0 * 1024.0 if sys.platform == "darwin" else 1024.0)


def run_benchmark(*, repeats: int = 25) -> dict[str, Any]:
    if type(repeats) is not int or repeats < 1:
        raise ValueError("repeats must be a positive integer")
    try:
        version("ortools")
    except Exception as exc:
        raise RuntimeError('Install the optional "allocation-research" extra.') from exc

    results: list[dict[str, Any]] = []
    for scenario in _scenarios():
        inventory = scenario["inventory"]
        lanes = scenario["lanes"]
        demands = scenario["demands"]
        optimal_plan = allocate_interwarehouse_transfers(
            inventory, lanes, demands, planning_timestamp=PLANNING_TIME, planning_horizon_days=7
        )
        greedy_plan = allocate_greedy_interwarehouse_transfers(
            inventory, lanes, demands, planning_timestamp=PLANNING_TIME, planning_horizon_days=7
        )
        if optimal_plan.total_cost > greedy_plan.total_cost:
            raise RuntimeError(f"min-cost flow exceeded greedy objective for {scenario['name']}")

        optimal_times: list[float] = []
        greedy_times: list[float] = []
        for _ in range(repeats):
            started = perf_counter()
            allocate_interwarehouse_transfers(
                inventory, lanes, demands, planning_timestamp=PLANNING_TIME, planning_horizon_days=7
            )
            optimal_times.append(perf_counter() - started)
            started = perf_counter()
            allocate_greedy_interwarehouse_transfers(
                inventory, lanes, demands, planning_timestamp=PLANNING_TIME, planning_horizon_days=7
            )
            greedy_times.append(perf_counter() - started)

        results.append(
            {
                "scenario": scenario["name"],
                "source_warehouse_count": len(inventory),
                "destination_count": len(demands),
                "lane_count": len(lanes),
                "currency": optimal_plan.currency,
                "planning_horizon_days": optimal_plan.planning_horizon_days,
                "total_supply_units": sum(row.transferable_units for row in inventory),
                "total_demand_units": sum(row.required_units for row in demands),
                "repeat_count": repeats,
                "ortools": {
                    "status": optimal_plan.status,
                    "objective_cost": optimal_plan.total_cost,
                    "transferred_units": optimal_plan.total_transferred_units,
                    "unmet_units": optimal_plan.total_unmet_units,
                    "mean_runtime_seconds": sum(optimal_times) / len(optimal_times),
                },
                "greedy": {
                    "status": greedy_plan.status,
                    "objective_cost": greedy_plan.total_cost,
                    "transferred_units": greedy_plan.total_transferred_units,
                    "unmet_units": greedy_plan.total_unmet_units,
                    "mean_runtime_seconds": sum(greedy_times) / len(greedy_times),
                },
                "greedy_objective_regret": (greedy_plan.total_cost - optimal_plan.total_cost),
            }
        )

    return {
        "schema_version": 1,
        "benchmark": "ortools-interwarehouse-vs-greedy",
        "provenance": {
            "ortools_version": version("ortools"),
            "data_kind": "deterministic synthetic single-SKU network fixtures",
            "planning_horizon_days": 7,
        },
        "objective": (
            "Minimize lane transfer cost first by assigning unmet-demand penalty "
            "greater than the maximum possible aggregate lane cost; higher demand "
            "priority multiplies its unmet penalty."
        ),
        "results": results,
        "process_peak_rss_mb": _peak_rss_mb(),
        "memory_measurement_scope": (
            "Process-wide high-water mark, not isolated by solver or algorithm."
        ),
        "limitations": [
            "Single SKU and one planning period only.",
            (
                "No fixed dispatch costs, vehicle routing, or multi-period shelf-life "
                "optimization beyond the declared minimum remaining shelf-life threshold."
            ),
            (
                "Synthetic objective and runtime results do not prove logistics savings "
                "or service improvement."
            ),
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=25)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("artifacts/ortools-transfer-allocation-benchmark.json"),
    )
    args = parser.parse_args()
    payload = run_benchmark(repeats=args.repeats)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(payload["results"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
