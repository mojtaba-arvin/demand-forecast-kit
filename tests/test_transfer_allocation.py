from __future__ import annotations

from types import SimpleNamespace

import pytest

from demand_forecast_kit.transfer_allocation import (
    InboundShipment,
    TransferLane,
    TransferPlan,
    WarehouseDemand,
    WarehouseInventory,
    allocate_greedy_interwarehouse_transfers,
    allocate_interwarehouse_transfers,
)


class _FakeMinCostFlow:
    OPTIMAL = 0

    def __init__(self) -> None:
        self.arcs: list[dict[str, int]] = []
        self.supplies: dict[int, int] = {}

    def add_arc_with_capacity_and_unit_cost(
        self, tail: int, head: int, capacity: int, cost: int
    ) -> int:
        self.arcs.append(
            {"tail": tail, "head": head, "capacity": capacity, "cost": cost, "flow": 0}
        )
        return len(self.arcs) - 1

    def set_node_supply(self, node: int, supply: int) -> None:
        self.supplies[node] = supply

    def solve(self) -> int:
        sink = max(self.supplies)
        dummy_source = sink - 1
        source_remaining = {
            node: supply
            for node, supply in self.supplies.items()
            if supply > 0 and node != dummy_source
        }
        demand_remaining = {
            node: -supply for node, supply in self.supplies.items() if supply < 0 and node != sink
        }
        for _index, arc in sorted(
            enumerate(self.arcs),
            key=lambda item: (item[1]["cost"], item[1]["tail"], item[1]["head"]),
        ):
            tail, head = arc["tail"], arc["head"]
            if tail in source_remaining and head in demand_remaining:
                moved = min(
                    arc["capacity"],
                    source_remaining[tail],
                    demand_remaining[head],
                )
                arc["flow"] = moved
                source_remaining[tail] -= moved
                demand_remaining[head] -= moved
        dummy_remaining = self.supplies[dummy_source]
        for arc in self.arcs:
            if arc["tail"] == dummy_source and arc["head"] in demand_remaining:
                moved = demand_remaining[arc["head"]]
                arc["flow"] = moved
                dummy_remaining -= moved
                demand_remaining[arc["head"]] = 0
        for arc in self.arcs:
            if arc["tail"] in source_remaining and arc["head"] == sink:
                moved = source_remaining[arc["tail"]]
                arc["flow"] = moved
                source_remaining[arc["tail"]] = 0
            elif arc["tail"] == dummy_source and arc["head"] == sink:
                arc["flow"] = dummy_remaining
        return self.OPTIMAL

    def flow(self, arc: int) -> int:
        return self.arcs[arc]["flow"]


def assert_plan_invariants(
    plan: TransferPlan,
    stock: tuple[WarehouseInventory, ...],
    lanes: tuple[TransferLane, ...],
) -> None:
    allocations = plan.allocations
    transferable_by_lot = {(row.warehouse_id, row.lot_id): row.transferable_units for row in stock}
    moved_by_lot: dict[tuple[str, str], int] = {}
    moved_by_lane: dict[str, int] = {}
    moved_by_destination: dict[str, int] = {}
    for allocation in allocations:
        lot_key = (allocation.source_warehouse_id, allocation.lot_id)
        moved_by_lot[lot_key] = moved_by_lot.get(lot_key, 0) + allocation.units
        lane_key = allocation.lane_id
        moved_by_lane[lane_key] = moved_by_lane.get(lane_key, 0) + allocation.units
        moved_by_destination[allocation.destination_warehouse_id] = (
            moved_by_destination.get(allocation.destination_warehouse_id, 0) + allocation.units
        )
    assert all(units <= transferable_by_lot[lot_key] for lot_key, units in moved_by_lot.items())
    capacity_by_lane: dict[str, int] = {}
    for lane in lanes:
        if lane.available:
            capacity_by_lane[lane.lane_id] = lane.capacity_units
    assert all(
        units <= capacity_by_lane.get(lane_key, 0) for lane_key, units in moved_by_lane.items()
    )
    assert all(row.currency == plan.currency for row in allocations)
    assert plan.total_transferred_units == sum(row.units for row in allocations)
    assert plan.total_transferred_units + plan.total_unmet_units == sum(
        plan.net_demand_by_warehouse.values()
    )
    assert all(
        units <= plan.net_demand_by_warehouse[destination]
        for destination, units in moved_by_destination.items()
    )


def inventory(
    warehouse: str,
    units: int,
    protection: int = 0,
    *,
    lot_id: str | None = None,
    expires_at: str | None = None,
    handling_class: str = "ambient",
) -> WarehouseInventory:
    return WarehouseInventory(
        warehouse_id=warehouse,
        sku_id="sku-1",
        lot_id=lot_id or f"lot-{warehouse}",
        as_of="2026-01-01T00:00:00Z",
        available_units=units,
        protection_floor_units=protection,
        expires_at=expires_at,
        handling_class=handling_class,
    )


def _lane(
    source: str,
    destination: str,
    unit_cost: int,
    capacity_units: int,
    transit_days: int,
    *,
    lane_id: str | None = None,
    currency: str = "EUR",
    available: bool = True,
    handling_class: str = "ambient",
    min_remaining_shelf_life_days: int = 0,
    allowed_handling_classes: tuple[str, ...] = (),
) -> TransferLane:
    handling_key = "-".join(allowed_handling_classes) or handling_class
    return TransferLane(
        source_warehouse_id=source,
        destination_warehouse_id=destination,
        unit_cost=unit_cost,
        capacity_units=capacity_units,
        transit_days=transit_days,
        lane_id=lane_id
        or f"{source}-{destination}-{unit_cost}-{transit_days}-{handling_key}-{currency}",
        currency=currency,
        available=available,
        handling_class=handling_class,
        min_remaining_shelf_life_days=min_remaining_shelf_life_days,
        allowed_handling_classes=allowed_handling_classes,
    )


def test_min_cost_flow_respects_protection_capacity_and_reports_unmet_demand() -> None:
    pytest.importorskip("ortools")
    plan = allocate_interwarehouse_transfers(
        (inventory("A", 10, protection=2),),
        (_lane("A", "B", unit_cost=3, capacity_units=5, transit_days=2),),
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
    assert plan.total_cost == 5 * 3 + 1 * 19


def test_min_cost_flow_chooses_cheapest_available_lane() -> None:
    pytest.importorskip("ortools")
    plan = allocate_interwarehouse_transfers(
        (inventory("A", 5), inventory("C", 5)),
        (
            _lane("A", "B", unit_cost=9, capacity_units=5, transit_days=1),
            _lane("C", "B", unit_cost=2, capacity_units=5, transit_days=3),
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
    assert plan.currency is None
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
            (_lane("A", "B", unit_cost=-1, capacity_units=4, transit_days=1),),
            (WarehouseDemand("B", "sku-1", required_units=4),),
            planning_timestamp="2026-01-01T00:00:00Z",
        )


def test_ortools_min_cost_flow_prefers_cheaper_real_supply_over_unmet_dummy() -> None:
    pytest.importorskip("ortools")
    from ortools.graph.python import min_cost_flow

    solver = min_cost_flow.SimpleMinCostFlow()
    lane_arc = solver.add_arc_with_capacity_and_unit_cost(0, 1, 5, 3)
    solver.add_arc_with_capacity_and_unit_cost(0, 3, 8, 0)
    unmet_arc = solver.add_arc_with_capacity_and_unit_cost(2, 1, 6, 19)
    solver.add_arc_with_capacity_and_unit_cost(2, 3, 6, 0)
    for node, supply in enumerate((8, -6, 6, -8)):
        solver.set_node_supply(node, supply)

    assert solver.solve() == solver.OPTIMAL
    assert solver.flow(lane_arc) == 5
    assert solver.flow(unmet_arc) == 1


def test_min_cost_flow_beats_priority_first_greedy_on_competing_destinations() -> None:
    pytest.importorskip("ortools")
    stock = (
        inventory("A", 4),
        inventory("C", 4),
    )
    lanes = (
        _lane("A", "B", unit_cost=1, capacity_units=4, transit_days=1),
        _lane("A", "D", unit_cost=2, capacity_units=4, transit_days=1),
        _lane("C", "B", unit_cost=3, capacity_units=4, transit_days=2),
    )
    demands = (
        WarehouseDemand("B", "sku-1", required_units=4),
        WarehouseDemand("D", "sku-1", required_units=4),
    )
    optimal = allocate_interwarehouse_transfers(
        stock, lanes, demands, planning_timestamp="2026-01-01T00:00:00Z"
    )
    greedy = allocate_greedy_interwarehouse_transfers(
        stock, lanes, demands, planning_timestamp="2026-01-01T00:00:00Z"
    )

    assert optimal.status == "optimal"
    assert optimal.total_unmet_units == 0
    assert optimal.total_cost == 20
    assert greedy.status == "greedy_with_unmet_demand"
    assert greedy.total_unmet_units == 4
    assert greedy.total_cost == 104
    assert optimal.total_cost < greedy.total_cost


def test_transfer_benchmark_compares_optimal_and_greedy_objectives() -> None:
    pytest.importorskip("ortools")
    from evals.run_ortools_transfer_allocation_benchmark import run_benchmark

    report = run_benchmark(repeats=1)

    assert report["provenance"]["data_kind"].startswith("deterministic synthetic")
    assert len(report["results"]) == 3
    for result in report["results"]:
        assert result["ortools"]["objective_cost"] <= result["greedy"]["objective_cost"]
        assert result["greedy_objective_regret"] >= 0
        assert result["ortools"]["mean_runtime_seconds"] >= 0
        assert result["greedy"]["mean_runtime_seconds"] >= 0


def test_multiple_lanes_cannot_overallocate_the_same_source_lot() -> None:
    pytest.importorskip("ortools")
    stock = (
        WarehouseInventory(
            warehouse_id="A",
            sku_id="sku-1",
            lot_id="lot-1",
            as_of="2026-01-01T00:00:00Z",
            available_units=3,
        ),
        WarehouseInventory(
            warehouse_id="A",
            sku_id="sku-1",
            lot_id="lot-2",
            as_of="2026-01-01T00:00:00Z",
            available_units=5,
        ),
    )
    plan = allocate_interwarehouse_transfers(
        stock,
        (
            _lane("A", "B", 1, 5, 1),
            _lane("A", "C", 2, 5, 1),
        ),
        (
            WarehouseDemand("B", "sku-1", 5),
            WarehouseDemand("C", "sku-1", 3),
        ),
        planning_timestamp="2026-01-01T00:00:00Z",
    )

    moved_by_lot = {}
    for allocation in plan.allocations:
        moved_by_lot[allocation.lot_id] = moved_by_lot.get(allocation.lot_id, 0) + allocation.units

    assert plan.total_transferred_units == 8
    assert moved_by_lot == {"lot-1": 3, "lot-2": 5}


def test_allocator_maps_optional_solver_flow_to_lots_without_installing_ortools(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import demand_forecast_kit.transfer_allocation as allocation_module

    monkeypatch.setattr(
        allocation_module,
        "import_module",
        lambda _name: SimpleNamespace(SimpleMinCostFlow=_FakeMinCostFlow),
    )
    stock = (
        WarehouseInventory("A", "sku-1", "lot-1", "2026-01-01T00:00:00Z", 3),
        WarehouseInventory("A", "sku-1", "lot-2", "2026-01-01T00:00:00Z", 5),
    )
    plan = allocate_interwarehouse_transfers(
        stock,
        (_lane("A", "B", 2, 2, 1),),
        (WarehouseDemand("B", "sku-1", 4),),
        planning_timestamp="2026-01-01T00:00:00Z",
    )

    assert plan.status == "optimal_with_unmet_demand"
    assert [(row.lot_id, row.units) for row in plan.allocations] == [("lot-1", 2)]
    assert plan.unmet_by_warehouse == {"B": 2}
    assert plan.unused_surplus_by_warehouse == {"A": 6}
    assert plan.total_cost == 22
    assert_plan_invariants(plan, stock, (_lane("A", "B", 2, 2, 1),))


def test_allocator_reports_solver_failure_without_fabricating_allocations(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import demand_forecast_kit.transfer_allocation as allocation_module

    class FailedSolver(_FakeMinCostFlow):
        def solve(self) -> int:
            return 1

    monkeypatch.setattr(
        allocation_module,
        "import_module",
        lambda _name: SimpleNamespace(SimpleMinCostFlow=FailedSolver),
    )
    plan = allocate_interwarehouse_transfers(
        (inventory("A", 5),),
        (_lane("A", "B", 1, 5, 1),),
        (WarehouseDemand("B", "sku-1", 4),),
        planning_timestamp="2026-01-01T00:00:00Z",
    )

    assert plan.status == "solver_failure"
    assert plan.allocations == ()
    assert plan.total_unmet_units == 4
    assert "non-optimal status" in plan.diagnostics[0]


def test_allocator_explains_missing_optional_dependency(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import demand_forecast_kit.transfer_allocation as allocation_module

    def missing_module(_name: str) -> object:
        raise ImportError("optional package is absent")

    monkeypatch.setattr(allocation_module, "import_module", missing_module)
    with pytest.raises(RuntimeError, match="allocation-research"):
        allocate_interwarehouse_transfers(
            (inventory("A", 5),),
            (_lane("A", "B", 1, 5, 1),),
            (WarehouseDemand("B", "sku-1", 4),),
            planning_timestamp="2026-01-01T00:00:00Z",
        )


def test_allocator_rejects_duplicate_inventory_lots_and_invalid_quantities() -> None:
    duplicate = inventory("A", 5)
    with pytest.raises(ValueError, match="duplicate warehouse/lot"):
        allocate_interwarehouse_transfers(
            (duplicate, duplicate),
            (),
            (WarehouseDemand("B", "sku-1", 1),),
            planning_timestamp="2026-01-01T00:00:00Z",
        )
    invalid = WarehouseInventory(
        "A", "sku-1", "lot-bad", "2026-01-01T00:00:00Z", available_units=-1
    )
    with pytest.raises(ValueError, match="non-negative integers"):
        allocate_interwarehouse_transfers(
            (invalid,),
            (),
            (WarehouseDemand("B", "sku-1", 1),),
            planning_timestamp="2026-01-01T00:00:00Z",
        )


def test_allocator_rejects_invalid_demands_lanes_and_penalty() -> None:
    with pytest.raises(ValueError, match="duplicate destination"):
        allocate_interwarehouse_transfers(
            (inventory("A", 5),),
            (),
            (WarehouseDemand("B", "sku-1", 1), WarehouseDemand("B", "sku-1", 2)),
            planning_timestamp="2026-01-01T00:00:00Z",
        )
    with pytest.raises(ValueError, match="priority"):
        allocate_interwarehouse_transfers(
            (inventory("A", 5),),
            (),
            (WarehouseDemand("B", "sku-1", 1, priority=-1),),
            planning_timestamp="2026-01-01T00:00:00Z",
        )
    with pytest.raises(ValueError, match="known inventory source"):
        allocate_interwarehouse_transfers(
            (inventory("A", 5),),
            (_lane("X", "B", 1, 2, 1),),
            (WarehouseDemand("B", "sku-1", 1),),
            planning_timestamp="2026-01-01T00:00:00Z",
        )
    with pytest.raises(ValueError, match="self-transfer"):
        allocate_interwarehouse_transfers(
            (inventory("A", 5),),
            (_lane("A", "A", 1, 2, 1),),
            (WarehouseDemand("A", "sku-1", 1),),
            planning_timestamp="2026-01-01T00:00:00Z",
        )
    with pytest.raises(ValueError, match="capacity"):
        allocate_interwarehouse_transfers(
            (inventory("A", 5),),
            (_lane("A", "B", 1, -1, 1),),
            (WarehouseDemand("B", "sku-1", 1),),
            planning_timestamp="2026-01-01T00:00:00Z",
        )
    with pytest.raises(ValueError, match="unmet_penalty_cost"):
        allocate_interwarehouse_transfers(
            (inventory("A", 5),),
            (_lane("A", "B", 2, 2, 1),),
            (WarehouseDemand("B", "sku-1", 2),),
            planning_timestamp="2026-01-01T00:00:00Z",
            unmet_penalty_cost=4,
        )


def test_greedy_baseline_covers_complete_and_unmet_paths_without_ortools() -> None:
    complete = allocate_greedy_interwarehouse_transfers(
        (inventory("A", 5),),
        (_lane("A", "B", 2, 5, 1),),
        (WarehouseDemand("B", "sku-1", 3),),
        planning_timestamp="2026-01-01T00:00:00Z",
    )
    assert complete.status == "greedy_complete"
    assert complete.total_transferred_units == 3
    assert complete.unused_surplus_by_warehouse == {"A": 2}

    unmet = allocate_greedy_interwarehouse_transfers(
        (inventory("A", 5),),
        (),
        (WarehouseDemand("B", "sku-1", 3),),
        planning_timestamp="2026-01-01T00:00:00Z",
    )
    assert unmet.status == "greedy_with_unmet_demand"
    assert unmet.unmet_by_warehouse == {"B": 3}
    assert unmet.unused_surplus_by_warehouse == {"A": 5}
    assert unmet.diagnostics == ("greedy baseline left demand unmet",)


def test_greedy_baseline_validates_demands_and_lanes() -> None:
    with pytest.raises(ValueError, match="destination demand fields"):
        allocate_greedy_interwarehouse_transfers(
            (inventory("A", 5),),
            (),
            (WarehouseDemand("B", "sku-1", -1),),
            planning_timestamp="2026-01-01T00:00:00Z",
        )
    with pytest.raises(ValueError, match="transfer lane fields"):
        allocate_greedy_interwarehouse_transfers(
            (inventory("A", 5),),
            (_lane("X", "B", 1, 2, 1),),
            (WarehouseDemand("B", "sku-1", 1),),
            planning_timestamp="2026-01-01T00:00:00Z",
        )


def test_partial_inbound_receipt_nets_only_outstanding_units_within_horizon(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import demand_forecast_kit.transfer_allocation as allocation_module

    monkeypatch.setattr(
        allocation_module,
        "import_module",
        lambda _name: SimpleNamespace(SimpleMinCostFlow=_FakeMinCostFlow),
    )
    stock = (
        inventory("A", 10),
        WarehouseInventory(
            "B",
            "sku-1",
            "received-lot-1",
            "2026-01-01T00:00:00Z",
            available_units=4,
        ),
    )
    inbound = InboundShipment(
        shipment_id="shipment-1",
        destination_warehouse_id="B",
        sku_id="sku-1",
        eta="2026-01-03T00:00:00Z",
        expected_units=10,
        received_units=4,
        status="partially_received",
        received_lots=(("received-lot-1", 4),),
    )

    plan = allocate_interwarehouse_transfers(
        stock,
        (_lane("A", "B", 2, 10, 2),),
        (WarehouseDemand("B", "sku-1", 10),),
        planning_timestamp="2026-01-01T00:00:00Z",
        inbound_shipments=(inbound,),
        planning_horizon_days=7,
    )

    assert plan.inbound_coverage_by_warehouse == {"B": 6}
    assert plan.net_demand_by_warehouse == {"B": 4}
    assert plan.total_transferred_units == 4
    assert plan.total_unmet_units == 0
    assert_plan_invariants(plan, stock, (_lane("A", "B", 2, 10, 2),))
    greedy = allocate_greedy_interwarehouse_transfers(
        stock,
        (_lane("A", "B", 2, 10, 2),),
        (WarehouseDemand("B", "sku-1", 10),),
        planning_timestamp="2026-01-01T00:00:00Z",
        inbound_shipments=(inbound,),
        planning_horizon_days=7,
    )
    assert greedy.inbound_coverage_by_warehouse == {"B": 6}
    assert greedy.net_demand_by_warehouse == {"B": 4}
    assert greedy.total_transferred_units == 4
    assert_plan_invariants(greedy, stock, (_lane("A", "B", 2, 10, 2),))


def test_inbound_after_horizon_or_already_received_does_not_reduce_shortage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import demand_forecast_kit.transfer_allocation as allocation_module

    monkeypatch.setattr(
        allocation_module,
        "import_module",
        lambda _name: SimpleNamespace(SimpleMinCostFlow=_FakeMinCostFlow),
    )
    stock = (
        inventory("A", 10),
        WarehouseInventory(
            "B",
            "sku-1",
            "received-lot-1",
            "2026-01-01T00:00:00Z",
            available_units=10,
        ),
    )
    late = InboundShipment(
        "shipment-late",
        "B",
        "sku-1",
        "2026-01-20T00:00:00Z",
        expected_units=10,
        received_units=4,
        status="partially_received",
        received_lots=(("received-lot-1", 4),),
    )
    planned = InboundShipment(
        "shipment-planned",
        "B",
        "sku-1",
        "2026-01-03T00:00:00Z",
        expected_units=10,
        status="planned",
    )
    cancelled = InboundShipment(
        "shipment-cancelled",
        "B",
        "sku-1",
        "2026-01-03T00:00:00Z",
        expected_units=10,
        received_units=4,
        status="cancelled",
        received_lots=(("received-lot-1", 4),),
    )
    received = InboundShipment(
        "shipment-received",
        "B",
        "sku-1",
        "2026-01-03T00:00:00Z",
        expected_units=10,
        received_units=10,
        status="received",
        received_lots=(("received-lot-1", 10),),
    )

    plan = allocate_interwarehouse_transfers(
        stock,
        (_lane("A", "B", 2, 10, 2),),
        (WarehouseDemand("B", "sku-1", 10),),
        planning_timestamp="2026-01-01T00:00:00Z",
        inbound_shipments=(late, planned, cancelled, received),
        planning_horizon_days=7,
    )

    assert plan.inbound_coverage_by_warehouse == {"B": 0}
    assert plan.net_demand_by_warehouse == {"B": 10}
    assert plan.total_transferred_units == 10


def test_inbound_contract_rejects_received_units_not_recorded_in_on_hand_lots() -> None:
    inbound = InboundShipment(
        "shipment-1",
        "B",
        "sku-1",
        "2026-01-03T00:00:00Z",
        expected_units=10,
        received_units=4,
        status="partially_received",
        received_lots=(("missing-lot", 4),),
    )
    with pytest.raises(ValueError, match="already be represented"):
        allocate_interwarehouse_transfers(
            (inventory("A", 10),),
            (_lane("A", "B", 2, 10, 2),),
            (WarehouseDemand("B", "sku-1", 10),),
            planning_timestamp="2026-01-01T00:00:00Z",
            inbound_shipments=(inbound,),
            planning_horizon_days=7,
        )


def test_inbound_contract_rejects_invalid_status_quantity_and_horizon() -> None:
    invalid_status = InboundShipment(
        "shipment-1",
        "B",
        "sku-1",
        "2026-01-03T00:00:00Z",
        expected_units=10,
        received_units=0,
        status="partially_received",
    )
    with pytest.raises(ValueError, match="partial receipt"):
        allocate_interwarehouse_transfers(
            (inventory("A", 10),),
            (_lane("A", "B", 2, 10, 2),),
            (WarehouseDemand("B", "sku-1", 10),),
            planning_timestamp="2026-01-01T00:00:00Z",
            inbound_shipments=(invalid_status,),
            planning_horizon_days=7,
        )
    with pytest.raises(ValueError, match="planning_horizon_days"):
        allocate_interwarehouse_transfers(
            (inventory("A", 10),),
            (_lane("A", "B", 2, 10, 2),),
            (WarehouseDemand("B", "sku-1", 10),),
            planning_timestamp="2026-01-01T00:00:00Z",
            planning_horizon_days=-1,
        )


def test_plan_and_allocations_report_explicit_lane_currency_and_identity() -> None:
    pytest.importorskip("ortools")
    plan = allocate_interwarehouse_transfers(
        (inventory("A", 5),),
        (_lane("A", "B", 2, 5, 1, lane_id="lane-a-b", currency="EUR"),),
        (WarehouseDemand("B", "sku-1", 5),),
        planning_timestamp="2026-01-01T00:00:00Z",
    )

    assert plan.currency == "EUR"
    assert plan.allocations[0].lane_id == "lane-a-b"
    assert plan.allocations[0].currency == "EUR"


def test_transfer_plan_rejects_duplicate_lane_ids_and_mixed_currencies() -> None:
    stock = (inventory("A", 5),)
    demand = (WarehouseDemand("B", "sku-1", 5),)
    with pytest.raises(ValueError, match="duplicate lane_id"):
        allocate_interwarehouse_transfers(
            stock,
            (
                _lane("A", "B", 1, 5, 1, lane_id="duplicate"),
                _lane("A", "B", 2, 5, 1, lane_id="duplicate"),
            ),
            demand,
            planning_timestamp="2026-01-01T00:00:00Z",
        )
    with pytest.raises(ValueError, match="same currency"):
        allocate_interwarehouse_transfers(
            stock,
            (
                _lane("A", "B", 1, 5, 1, lane_id="eur-lane", currency="EUR"),
                _lane("A", "B", 2, 5, 1, lane_id="usd-lane", currency="USD"),
            ),
            demand,
            planning_timestamp="2026-01-01T00:00:00Z",
        )


def test_lot_expiry_and_minimum_shelf_life_are_checked_at_arrival(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "demand_forecast_kit.transfer_allocation.import_module",
        lambda _name: SimpleNamespace(SimpleMinCostFlow=_FakeMinCostFlow),
    )
    stock = (
        inventory(
            "A",
            5,
            lot_id="lot-too-short",
            expires_at="2026-01-03T00:00:00Z",
        ),
        inventory(
            "A",
            5,
            lot_id="lot-valid",
            expires_at="2026-01-05T00:00:00Z",
        ),
    )
    plan = allocate_interwarehouse_transfers(
        stock,
        (
            _lane(
                "A",
                "B",
                1,
                5,
                2,
                lane_id="lane-shelf-life",
                min_remaining_shelf_life_days=1,
            ),
        ),
        (WarehouseDemand("B", "sku-1", 5),),
        planning_timestamp="2026-01-01T00:00:00Z",
    )

    assert plan.total_transferred_units == 5
    assert {row.lot_id for row in plan.allocations} == {"lot-valid"}
    assert {row.lane_id for row in plan.allocations} == {"lane-shelf-life"}


def test_lots_expired_before_planning_are_not_counted_as_source_supply(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "demand_forecast_kit.transfer_allocation.import_module",
        lambda _name: SimpleNamespace(SimpleMinCostFlow=_FakeMinCostFlow),
    )
    plan = allocate_interwarehouse_transfers(
        (
            inventory(
                "A",
                5,
                expires_at="2025-12-31T23:59:59Z",
            ),
        ),
        (_lane("A", "B", 1, 5, 1, lane_id="expired-source"),),
        (WarehouseDemand("B", "sku-1", 5),),
        planning_timestamp="2026-01-01T00:00:00Z",
    )

    assert plan.total_transferred_units == 0
    assert plan.total_unmet_units == 5
    assert plan.unused_surplus_by_warehouse == {}


def test_equivalent_lane_tie_break_is_stable_by_lane_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "demand_forecast_kit.transfer_allocation.import_module",
        lambda _name: SimpleNamespace(SimpleMinCostFlow=_FakeMinCostFlow),
    )
    stock = (inventory("A", 5),)
    demand = (WarehouseDemand("B", "sku-1", 5),)
    lanes = (
        _lane("A", "B", 1, 5, 1, lane_id="z-lane"),
        _lane("A", "B", 1, 5, 1, lane_id="a-lane"),
    )
    plans = tuple(
        allocate_interwarehouse_transfers(
            stock,
            lane_order,
            demand,
            planning_timestamp="2026-01-01T00:00:00Z",
        )
        for lane_order in (lanes, tuple(reversed(lanes)))
    )

    assert all(plan.allocations[0].lane_id == "a-lane" for plan in plans)


def test_solver_objective_overflow_is_rejected_before_loading_ortools() -> None:
    with pytest.raises(ValueError, match="signed 64-bit"):
        allocate_interwarehouse_transfers(
            (inventory("A", 1),),
            (),
            (WarehouseDemand("B", "sku-1", 10**18, priority=10**18),),
            planning_timestamp="2026-01-01T00:00:00Z",
        )


def test_inventory_expiry_requires_timezone_aware_timestamp() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        allocate_interwarehouse_transfers(
            (inventory("A", 5, expires_at="2026-01-03T00:00:00"),),
            (_lane("A", "B", 1, 5, 1, lane_id="naive-expiry"),),
            (WarehouseDemand("B", "sku-1", 5),),
            planning_timestamp="2026-01-01T00:00:00Z",
        )


def test_handling_class_mismatch_makes_lane_ineligible() -> None:
    plan = allocate_greedy_interwarehouse_transfers(
        (inventory("A", 5, handling_class="chilled"),),
        (_lane("A", "B", 1, 5, 1, handling_class="ambient"),),
        (WarehouseDemand("B", "sku-1", 5, handling_class="ambient"),),
        planning_timestamp="2026-01-01T00:00:00Z",
    )

    assert plan.total_transferred_units == 0
    assert plan.total_unmet_units == 5


def test_service_priority_weights_unmet_demand_before_equal_cost_destinations() -> None:
    pytest.importorskip("ortools")
    plan = allocate_interwarehouse_transfers(
        (inventory("A", 5),),
        (
            _lane("A", "B", 1, 5, 1, lane_id="lane-priority-b"),
            _lane("A", "C", 1, 5, 1, lane_id="lane-priority-c"),
        ),
        (
            WarehouseDemand("B", "sku-1", 5, priority=10),
            WarehouseDemand("C", "sku-1", 5, priority=0),
        ),
        planning_timestamp="2026-01-01T00:00:00Z",
    )

    assert {row.destination_warehouse_id for row in plan.allocations} == {"B"}
    assert plan.unmet_by_warehouse == {"C": 5}


def test_lane_transit_beyond_planning_horizon_is_reported_as_unmet() -> None:
    plan = allocate_greedy_interwarehouse_transfers(
        (inventory("A", 5),),
        (_lane("A", "B", 1, 5, 3, lane_id="slow-lane"),),
        (WarehouseDemand("B", "sku-1", 5),),
        planning_timestamp="2026-01-01T00:00:00Z",
        planning_horizon_days=2,
    )

    assert plan.total_transferred_units == 0
    assert plan.total_unmet_units == 5
    assert plan.planning_horizon_days == 2


def test_zero_net_demand_short_circuits_without_loading_ortools(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail_import(_name: str) -> object:
        raise AssertionError("OR-Tools must not load for zero net demand")

    monkeypatch.setattr("demand_forecast_kit.transfer_allocation.import_module", fail_import)
    plan = allocate_interwarehouse_transfers(
        (inventory("A", 5),),
        (_lane("A", "B", 1, 5, 1, lane_id="no-demand-lane"),),
        (WarehouseDemand("B", "sku-1", 0),),
        planning_timestamp="2026-01-01T00:00:00Z",
    )

    assert plan.status == "optimal"
    assert plan.total_transferred_units == 0
    assert plan.total_unmet_units == 0
    assert plan.unused_surplus_by_warehouse == {"A": 5}
    assert plan.currency == "EUR"


def test_planning_inputs_reject_mutable_collections() -> None:
    with pytest.raises(ValueError, match="immutable tuples"):
        allocate_interwarehouse_transfers(
            [inventory("A", 5)],  # type: ignore[arg-type]
            (),
            (WarehouseDemand("B", "sku-1", 5),),
            planning_timestamp="2026-01-01T00:00:00Z",
        )


def test_lane_currency_and_shelf_life_contracts_are_validated() -> None:
    with pytest.raises(ValueError, match="three-letter uppercase"):
        allocate_interwarehouse_transfers(
            (inventory("A", 5),),
            (_lane("A", "B", 1, 5, 1, lane_id="bad-currency", currency="euro"),),
            (WarehouseDemand("B", "sku-1", 5),),
            planning_timestamp="2026-01-01T00:00:00Z",
        )
    with pytest.raises(ValueError, match="min_remaining_shelf_life_days"):
        allocate_interwarehouse_transfers(
            (inventory("A", 5),),
            (
                _lane(
                    "A",
                    "B",
                    1,
                    5,
                    1,
                    lane_id="negative-shelf-life",
                    min_remaining_shelf_life_days=-1,
                ),
            ),
            (WarehouseDemand("B", "sku-1", 5),),
            planning_timestamp="2026-01-01T00:00:00Z",
        )


def test_min_cost_flow_excludes_lanes_beyond_planning_horizon(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "demand_forecast_kit.transfer_allocation.import_module",
        lambda _name: SimpleNamespace(SimpleMinCostFlow=_FakeMinCostFlow),
    )
    plan = allocate_interwarehouse_transfers(
        (inventory("A", 5),),
        (_lane("A", "B", 1, 5, 3, lane_id="slow-lane"),),
        (WarehouseDemand("B", "sku-1", 5),),
        planning_timestamp="2026-01-01T00:00:00Z",
        planning_horizon_days=2,
    )

    assert plan.total_transferred_units == 0
    assert plan.total_unmet_units == 5
    assert plan.planning_horizon_days == 2
    assert any("no eligible available lane" in item for item in plan.diagnostics)


def test_unavailable_and_zero_capacity_lanes_are_ineligible() -> None:
    stock = (inventory("A", 5),)
    demand = (WarehouseDemand("B", "sku-1", 5),)
    unavailable = allocate_greedy_interwarehouse_transfers(
        stock,
        (_lane("A", "B", 1, 5, 1, lane_id="unavailable", available=False),),
        demand,
        planning_timestamp="2026-01-01T00:00:00Z",
    )
    zero_capacity = allocate_greedy_interwarehouse_transfers(
        stock,
        (_lane("A", "B", 1, 0, 1, lane_id="zero-capacity"),),
        demand,
        planning_timestamp="2026-01-01T00:00:00Z",
    )

    assert unavailable.total_transferred_units == 0
    assert zero_capacity.total_transferred_units == 0
    assert unavailable.total_unmet_units == zero_capacity.total_unmet_units == 5


def test_lane_handling_allowlist_accepts_only_declared_classes() -> None:
    plan = allocate_greedy_interwarehouse_transfers(
        (inventory("A", 5, handling_class="chilled"),),
        (
            _lane(
                "A",
                "B",
                1,
                5,
                1,
                lane_id="multi-class-lane",
                allowed_handling_classes=("chilled", "frozen"),
            ),
        ),
        (WarehouseDemand("B", "sku-1", 5, handling_class="chilled"),),
        planning_timestamp="2026-01-01T00:00:00Z",
    )

    assert plan.total_transferred_units == 5
    assert plan.allocations[0].lane_id == "multi-class-lane"

    rejected = allocate_greedy_interwarehouse_transfers(
        (inventory("A", 5, handling_class="ambient"),),
        (
            _lane(
                "A",
                "B",
                1,
                5,
                1,
                lane_id="multi-class-lane",
                allowed_handling_classes=("chilled", "frozen"),
            ),
        ),
        (WarehouseDemand("B", "sku-1", 5, handling_class="ambient"),),
        planning_timestamp="2026-01-01T00:00:00Z",
    )
    assert rejected.total_transferred_units == 0
    assert rejected.total_unmet_units == 5


def test_lane_identity_currency_and_policy_types_are_strict() -> None:
    stock = (inventory("A", 5),)
    demand = (WarehouseDemand("B", "sku-1", 5),)
    invalid_lanes = (
        _lane("A", "B", 1, 5, 1, lane_id=" "),
        _lane("", "B", 1, 5, 1, lane_id="blank-source"),
        _lane("A", "B", 1, 5, 1, lane_id="non-ascii-currency", currency="€UR"),
        _lane("A", "B", 1, 5, 1, lane_id="non-boolean-availability", available=1),  # type: ignore[arg-type]
        _lane(
            "A",
            "B",
            1,
            5,
            1,
            lane_id="mutable-allowlist",
            allowed_handling_classes=["ambient"],  # type: ignore[arg-type]
        ),
        _lane(
            "A",
            "B",
            1,
            5,
            1,
            lane_id="duplicate-allowlist",
            allowed_handling_classes=("ambient", "ambient"),
        ),
    )
    for lane in invalid_lanes:
        with pytest.raises(ValueError):
            allocate_interwarehouse_transfers(
                stock,
                (lane,),
                demand,
                planning_timestamp="2026-01-01T00:00:00Z",
            )
