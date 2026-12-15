from __future__ import annotations

import pytest

from demand_forecast_kit.transfer_allocation import (
    TransferLane,
    WarehouseDemand,
    WarehouseInventory,
    allocate_interwarehouse_transfers,
)


def inventory(warehouse: str, units: int, protection: int = 0) -> WarehouseInventory:
    return WarehouseInventory(
        warehouse_id=warehouse,
        sku_id="sku-1",
        lot_id=f"lot-{warehouse}",
        as_of="2026-01-01T00:00:00Z",
        available_units=units,
        protection_floor_units=protection,
    )


def test_min_cost_flow_respects_protection_capacity_and_reports_unmet_demand() -> None:
    pytest.importorskip("ortools")
    plan = allocate_interwarehouse_transfers(
        (inventory("A", 10, protection=2),),
        (TransferLane("A", "B", unit_cost=3, capacity_units=5, transit_days=2),),
        (WarehouseDemand("B", "sku-1", required_units=6),),
        planning_timestamp="2026-01-01T00:00:00Z",
    )

    assert plan.status == "optimal_with_unmet_demand"
    assert plan.total_transferred_units == 5
    assert plan.total_unmet_units == 1
    assert plan.unmet_by_warehouse == {"B": 1}
    assert plan.unused_surplus_by_warehouse == {"A": 3}
    assert sum(row.units for row in plan.allocations) == 5
    assert all(row.units > 0 for row in plan.allocations)
    assert plan.total_cost == 5 * 3 + 1 * 4


def test_min_cost_flow_chooses_cheapest_available_lane() -> None:
    pytest.importorskip("ortools")
    plan = allocate_interwarehouse_transfers(
        (inventory("A", 5), inventory("C", 5)),
        (
            TransferLane("A", "B", unit_cost=9, capacity_units=5, transit_days=1),
            TransferLane("C", "B", unit_cost=2, capacity_units=5, transit_days=3),
        ),
        (WarehouseDemand("B", "sku-1", required_units=4),),
        planning_timestamp="2026-01-01T00:00:00Z",
    )

    assert plan.status == "optimal"
    assert plan.total_transferred_units == 4
    assert plan.total_cost == 8
    assert {row.source_warehouse_id for row in plan.allocations} == {"C"}


def test_missing_lane_is_reported_as_unmet_not_a_fabricated_transfer() -> None:
    pytest.importorskip("ortools")
    plan = allocate_interwarehouse_transfers(
        (inventory("A", 5),),
        (),
        (WarehouseDemand("B", "sku-1", required_units=4),),
        planning_timestamp="2026-01-01T00:00:00Z",
    )

    assert plan.status == "optimal_with_unmet_demand"
    assert plan.allocations == ()
    assert plan.total_unmet_units == 4
    assert any("no eligible available lane" in item for item in plan.diagnostics)


def test_inventory_timestamp_must_match_planning_snapshot() -> None:
    with pytest.raises(ValueError, match="planning timestamp"):
        allocate_interwarehouse_transfers(
            (inventory("A", 5),),
            (),
            (WarehouseDemand("B", "sku-1", required_units=4),),
            planning_timestamp="2026-01-02T00:00:00Z",
        )


def test_mixed_sku_and_invalid_lane_contracts_are_rejected() -> None:
    with pytest.raises(ValueError, match="exactly one SKU"):
        allocate_interwarehouse_transfers(
            (inventory("A", 5),),
            (),
            (WarehouseDemand("B", "sku-2", required_units=4),),
            planning_timestamp="2026-01-01T00:00:00Z",
        )

    with pytest.raises(ValueError, match="unit_cost"):
        allocate_interwarehouse_transfers(
            (inventory("A", 5),),
            (TransferLane("A", "B", unit_cost=-1, capacity_units=4, transit_days=1),),
            (WarehouseDemand("B", "sku-1", required_units=4),),
            planning_timestamp="2026-01-01T00:00:00Z",
        )



def test_ortools_min_cost_flow_prefers_cheaper_real_supply_over_unmet_dummy() -> None:
    pytest.importorskip("ortools")
    from ortools.graph.python import min_cost_flow

    solver = min_cost_flow.SimpleMinCostFlow()
    lane_arc = solver.add_arc_with_capacity_and_unit_cost(0, 1, 5, 3)
    solver.add_arc_with_capacity_and_unit_cost(0, 3, 8, 0)
    unmet_arc = solver.add_arc_with_capacity_and_unit_cost(2, 1, 6, 4)
    solver.add_arc_with_capacity_and_unit_cost(2, 3, 6, 0)
    for node, supply in enumerate((8, -6, 6, -8)):
        solver.set_node_supply(node, supply)

    assert solver.solve() == solver.OPTIMAL
    assert solver.flow(lane_arc) == 5
    assert solver.flow(unmet_arc) == 1
