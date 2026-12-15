# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Single-period, single-commodity inter-warehouse transfer allocation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from importlib import import_module
from typing import Any
from typing import cast


MAX_INT64 = (1 << 63) - 1


@dataclass(frozen=True, slots=True)
class WarehouseInventory:
    """Timestamped inventory position for one warehouse/SKU/lot, including expiry."""

    warehouse_id: str
    sku_id: str
    lot_id: str
    as_of: str
    available_units: int
    reserved_units: int = 0
    damaged_units: int = 0
    expired_units: int = 0
    in_transit_units: int = 0
    protection_floor_units: int = 0
    handling_class: str = "ambient"
    expires_at: str | None = None

    @property
    def transferable_units(self) -> int:
        """Available, unreserved units above the source protection floor."""
        return max(
            0,
            self.available_units
            - self.reserved_units
            - self.damaged_units
            - self.expired_units
            - self.protection_floor_units,
        )


@dataclass(frozen=True, slots=True)
class TransferLane:
    """Stable-identified lane with explicit currency, capacity, transit, and shelf-life rules."""

    source_warehouse_id: str
    destination_warehouse_id: str
    unit_cost: int
    capacity_units: int
    transit_days: int
    lane_id: str
    currency: str
    available: bool = True
    handling_class: str = "ambient"
    min_remaining_shelf_life_days: int = 0
    allowed_handling_classes: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class WarehouseDemand:
    """Destination requirement for one SKU and planning period."""

    warehouse_id: str
    sku_id: str
    required_units: int
    priority: int = 0
    handling_class: str = "ambient"


@dataclass(frozen=True, slots=True)
class InboundShipment:
    """Committed inbound shipment; received lots must already be in on-hand inventory."""

    shipment_id: str
    destination_warehouse_id: str
    sku_id: str
    eta: str
    expected_units: int
    received_units: int = 0
    status: str = "in_transit"
    handling_class: str = "ambient"
    received_lots: tuple[tuple[str, int], ...] = ()


@dataclass(frozen=True, slots=True)
class TransferAllocation:
    lane_id: str
    source_warehouse_id: str
    destination_warehouse_id: str
    sku_id: str
    lot_id: str
    units: int
    unit_cost: int
    currency: str
    transit_days: int
    total_cost: int


@dataclass(frozen=True, slots=True)
class TransferPlan:
    """Auditable recommendation; it never executes a warehouse movement."""

    status: str
    planning_timestamp: str
    planning_horizon_days: int
    sku_id: str
    currency: str | None
    allocations: tuple[TransferAllocation, ...]
    unmet_by_warehouse: dict[str, int]
    inbound_coverage_by_warehouse: dict[str, int]
    net_demand_by_warehouse: dict[str, int]
    unused_surplus_by_warehouse: dict[str, int]
    total_transferred_units: int
    total_unmet_units: int
    total_cost: int
    solver: str
    diagnostics: tuple[str, ...]


def _validate_inventory(rows: tuple[WarehouseInventory, ...], sku_id: str) -> None:
    seen: set[tuple[str, str]] = set()
    for row in rows:
        if any(
            type(value) is not str or not value.strip()
            for value in (row.warehouse_id, row.sku_id, row.lot_id, row.as_of, row.handling_class)
        ):
            raise ValueError("inventory warehouse_id, lot_id, and as_of must be non-blank")
        if row.sku_id != sku_id:
            raise ValueError("one planning run may contain exactly one SKU")
        key = (row.warehouse_id, row.lot_id)
        if key in seen:
            raise ValueError(f"duplicate warehouse/lot inventory row: {key!r}")
        seen.add(key)
        quantities = (
            row.available_units,
            row.reserved_units,
            row.damaged_units,
            row.expired_units,
            row.in_transit_units,
            row.protection_floor_units,
        )
        if any(type(value) is not int or value < 0 for value in quantities):
            raise ValueError("inventory quantities must be non-negative integers")
        if row.reserved_units + row.damaged_units + row.expired_units > row.available_units:
            raise ValueError(f"inventory status quantities exceed available units for {key!r}")
        if row.expires_at is not None:
            _parse_timestamp("inventory expires_at", row.expires_at)


def _parse_timestamp(name: str, value: str) -> datetime:
    if type(value) is not str or not value.strip():
        raise ValueError(f"{name} must be a non-blank ISO timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{name} must be an ISO timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware")
    return parsed


def _available_lot_units(row: WarehouseInventory, planning_start: datetime) -> int:
    if row.expires_at is not None and _parse_timestamp(
        "inventory expires_at", row.expires_at
    ) <= planning_start:
        return 0
    return row.transferable_units


def _lane_accepts_handling_class(lane: TransferLane, handling_class: str) -> bool:
    allowed = lane.allowed_handling_classes or (lane.handling_class,)
    return handling_class in allowed


def _lot_meets_lane_shelf_life(
    row: WarehouseInventory, lane: TransferLane, planning_start: datetime
) -> bool:
    if not _lane_accepts_handling_class(lane, row.handling_class):
        return False
    if _available_lot_units(row, planning_start) <= 0:
        return False
    if row.expires_at is None:
        return True
    expiry = _parse_timestamp("inventory expires_at", row.expires_at)
    required_expiry = planning_start + timedelta(
        days=lane.transit_days + lane.min_remaining_shelf_life_days
    )
    return expiry >= required_expiry


def _validate_lanes(lanes: tuple[TransferLane, ...]) -> str | None:
    lane_ids: set[str] = set()
    currencies: set[str] = set()
    for lane in lanes:
        if type(lane.lane_id) is not str or not lane.lane_id.strip():
            raise ValueError("lane_id must be non-blank")
        if any(
            type(value) is not str or not value.strip()
            for value in (lane.source_warehouse_id, lane.destination_warehouse_id)
        ):
            raise ValueError("lane source and destination IDs must be non-blank")
        if lane.lane_id in lane_ids:
            raise ValueError(f"duplicate lane_id: {lane.lane_id}")
        lane_ids.add(lane.lane_id)
        if (
            type(lane.currency) is not str
            or len(lane.currency) != 3
            or not lane.currency.isascii()
            or not lane.currency.isalpha()
            or not lane.currency.isupper()
        ):
            raise ValueError("lane currency must be a three-letter uppercase code")
        currencies.add(lane.currency)
        if (
            type(lane.min_remaining_shelf_life_days) is not int
            or lane.min_remaining_shelf_life_days < 0
        ):
            raise ValueError("min_remaining_shelf_life_days must be a non-negative integer")
        if type(lane.available) is not bool:
            raise ValueError("lane available must be a boolean")
        if type(lane.handling_class) is not str or not lane.handling_class.strip():
            raise ValueError("lane handling_class must be non-blank")
        if type(lane.allowed_handling_classes) is not tuple or any(
            type(value) is not str or not value.strip()
            for value in lane.allowed_handling_classes
        ):
            raise ValueError("allowed_handling_classes must be a tuple of non-blank strings")
        if len(set(lane.allowed_handling_classes)) != len(lane.allowed_handling_classes):
            raise ValueError("allowed_handling_classes must be unique")
        if type(lane.unit_cost) is not int or lane.unit_cost < 0:
            raise ValueError("lane unit_cost must be a non-negative integer cost unit")
        if type(lane.capacity_units) is not int or lane.capacity_units < 0:
            raise ValueError("lane capacity must be a non-negative integer")
        if type(lane.transit_days) is not int or lane.transit_days < 0:
            raise ValueError("lane transit_days must be a non-negative integer")
    if len(currencies) > 1:
        raise ValueError("all transfer lanes in one plan must use the same currency")
    return next(iter(currencies)) if currencies else None


def _net_destination_demands(
    inventory: tuple[WarehouseInventory, ...],
    demands: tuple[WarehouseDemand, ...],
    inbound_shipments: tuple[InboundShipment, ...],
    *,
    planning_timestamp: str,
    planning_horizon_days: int,
    sku_id: str,
) -> tuple[dict[str, int], dict[str, int]]:
    if type(planning_horizon_days) is not int or planning_horizon_days < 0:
        raise ValueError("planning_horizon_days must be a non-negative integer")
    start = _parse_timestamp("planning_timestamp", planning_timestamp)
    horizon_end = start + timedelta(days=planning_horizon_days)
    demand_by_warehouse = {row.warehouse_id: row.required_units for row in demands}
    demand_handling = {row.warehouse_id: row.handling_class for row in demands}
    inventory_lots = {(row.warehouse_id, row.lot_id): row for row in inventory}
    seen_shipments: set[str] = set()
    outstanding_by_warehouse: dict[str, int] = {}
    valid_statuses = {"planned", "in_transit", "partially_received", "received", "cancelled"}
    for shipment in inbound_shipments:
        if any(
            type(value) is not str or not value.strip()
            for value in (
                shipment.shipment_id,
                shipment.destination_warehouse_id,
                shipment.sku_id,
                shipment.handling_class,
                shipment.status,
            )
        ):
            raise ValueError("inbound shipment identity and handling fields must be non-blank")
        if shipment.shipment_id in seen_shipments:
            raise ValueError(f"duplicate inbound shipment: {shipment.shipment_id}")
        seen_shipments.add(shipment.shipment_id)
        if shipment.sku_id != sku_id:
            raise ValueError("inbound shipment SKU must match the one-SKU planning run")
        if shipment.destination_warehouse_id not in demand_by_warehouse:
            raise ValueError("inbound shipment destination must have a demand record")
        if shipment.handling_class != demand_handling[shipment.destination_warehouse_id]:
            raise ValueError("inbound shipment handling class must match destination demand")
        if (
            type(shipment.expected_units) is not int
            or shipment.expected_units < 1
            or type(shipment.received_units) is not int
            or not 0 <= shipment.received_units <= shipment.expected_units
        ):
            raise ValueError(
                "inbound expected/received quantities must be valid non-negative integers"
            )
        if shipment.status not in valid_statuses:
            raise ValueError("inbound shipment status is not supported")
        if shipment.status == "planned" and shipment.received_units != 0:
            raise ValueError("planned inbound shipments cannot have received units")
        if shipment.status == "in_transit" and shipment.received_units != 0:
            raise ValueError(
                "in_transit shipments with receipts must use partially_received status"
            )
        if shipment.status == "partially_received" and not (
            0 < shipment.received_units < shipment.expected_units
        ):
            raise ValueError("partially_received status requires a partial receipt")
        if shipment.status == "received" and shipment.received_units != shipment.expected_units:
            raise ValueError("received status requires all expected units to be received")
        if type(shipment.received_lots) is not tuple:
            raise ValueError("received_lots must be an immutable tuple")
        if shipment.received_units == 0 and shipment.received_lots:
            raise ValueError("received_lots must be empty when received_units is zero")
        if shipment.received_units > 0:
            if not shipment.received_lots:
                raise ValueError("received_lots must account for every received unit")
            seen_lots: set[str] = set()
            received_total = 0
            for item in shipment.received_lots:
                if type(item) is not tuple or len(item) != 2:
                    raise ValueError("received_lots entries must be (lot_id, units) tuples")
                lot_id, units = item
                if (
                    type(lot_id) is not str
                    or not lot_id.strip()
                    or type(units) is not int
                    or units < 1
                    or lot_id in seen_lots
                ):
                    raise ValueError(
                        "received lot references and quantities must be valid and unique"
                    )
                seen_lots.add(lot_id)
                received_total += units
                lot = inventory_lots.get((shipment.destination_warehouse_id, lot_id))
                if lot is None or lot.sku_id != sku_id or lot.available_units < units:
                    raise ValueError(
                        "received units must already be represented by destination on-hand lots"
                    )
            if received_total != shipment.received_units:
                raise ValueError("received_lots must account for every received unit")
        eta = _parse_timestamp("inbound shipment eta", shipment.eta)
        if shipment.status in {"in_transit", "partially_received"} and start <= eta <= horizon_end:
            outstanding = shipment.expected_units - shipment.received_units
            outstanding_by_warehouse[shipment.destination_warehouse_id] = (
                outstanding_by_warehouse.get(shipment.destination_warehouse_id, 0) + outstanding
            )
    inbound_coverage = {
        warehouse: min(required, outstanding_by_warehouse.get(warehouse, 0))
        for warehouse, required in demand_by_warehouse.items()
    }
    net_demand = {
        warehouse: max(0, required - inbound_coverage[warehouse])
        for warehouse, required in demand_by_warehouse.items()
    }
    return inbound_coverage, net_demand


def allocate_interwarehouse_transfers(
    inventory: tuple[WarehouseInventory, ...],
    lanes: tuple[TransferLane, ...],
    demands: tuple[WarehouseDemand, ...],
    *,
    planning_timestamp: str,
    unmet_penalty_cost: int | None = None,
    inbound_shipments: tuple[InboundShipment, ...] = (),
    planning_horizon_days: int = 7,
) -> TransferPlan:
    """Solve a one-period, one-SKU min-cost transfer problem.

    Inventory available for dispatch excludes reserved, damaged, expired and
    protected units. In-transit stock is reported in the source contract but
    is deliberately not treated as available supply. Committed inbound shipments
    reduce destination shortage only for outstanding units with ETA inside the
    explicit planning horizon. Lanes whose transit days exceed that horizon are
    ineligible; each eligible lot must also retain its configured minimum
    shelf life at expected arrival. The horizon defaults to seven days and is
    included in the returned plan. Received units must already appear in
    destination on-hand lots. A high-cost dummy source
    represents unmet demand, allowing a feasible diagnostic plan even when
    the real network cannot satisfy all destinations.

    This is a recommendation only: no dispatch, receipt, lot substitution,
    multi-period optimization, fixed dispatch cost, or service-level optimization
    beyond the priority-weighted unmet-demand penalty is performed.
    """
    if type(inventory) is not tuple or type(lanes) is not tuple or type(demands) is not tuple:
        raise ValueError("inventory, lanes, and demands must be immutable tuples")
    if type(inbound_shipments) is not tuple:
        raise ValueError("inbound_shipments must be an immutable tuple")
    if not inventory or not demands:
        raise ValueError("inventory and destination demands are required")
    if type(planning_timestamp) is not str or not planning_timestamp.strip():
        raise ValueError("planning_timestamp must be non-blank")
    sku_ids = {row.sku_id for row in inventory} | {row.sku_id for row in demands}
    if len(sku_ids) != 1:
        raise ValueError("one planning run may contain exactly one SKU")
    sku_id = next(iter(sku_ids))
    inventory_timestamps = {row.as_of for row in inventory}
    if inventory_timestamps != {planning_timestamp}:
        raise ValueError("all inventory rows must match the planning timestamp")
    planning_start = _parse_timestamp("planning_timestamp", planning_timestamp)
    inventory = tuple(sorted(inventory, key=lambda row: (row.warehouse_id, row.lot_id)))
    plan_currency = _validate_lanes(lanes)
    lanes = tuple(
        sorted(
            lanes,
            key=lambda row: (
                row.source_warehouse_id,
                row.destination_warehouse_id,
                row.unit_cost,
                row.transit_days,
                row.lane_id,
            ),
        )
    )
    demands = tuple(sorted(demands, key=lambda row: row.warehouse_id))
    _validate_inventory(inventory, sku_id)

    positions: dict[str, int] = {}
    for row in inventory:
        available = _available_lot_units(row, planning_start)
        positions[row.warehouse_id] = positions.get(row.warehouse_id, 0) + available
    demand_by_warehouse: dict[str, int] = {}
    for row in demands:
        if (
            type(row.warehouse_id) is not str
            or not row.warehouse_id.strip()
            or type(row.handling_class) is not str
            or not row.handling_class.strip()
            or type(row.required_units) is not int
            or row.required_units < 0
        ):
            raise ValueError("destination warehouse and demand units must be valid")
        if type(row.priority) is not int or row.priority < 0:
            raise ValueError("demand priority must be a non-negative integer")
        if row.warehouse_id in demand_by_warehouse:
            raise ValueError(f"duplicate destination demand: {row.warehouse_id}")
        demand_by_warehouse[row.warehouse_id] = row.required_units

    inbound_coverage, net_demand_by_warehouse = _net_destination_demands(
        inventory,
        demands,
        inbound_shipments,
        planning_timestamp=planning_timestamp,
        planning_horizon_days=planning_horizon_days,
        sku_id=sku_id,
    )
    demand_by_warehouse = net_demand_by_warehouse
    for lane in lanes:
        if (
            lane.source_warehouse_id not in positions
            or lane.destination_warehouse_id not in demand_by_warehouse
        ):
            raise ValueError(
                "each lane must connect a known inventory source to a demanded destination"
            )
        if lane.source_warehouse_id == lane.destination_warehouse_id:
            raise ValueError("self-transfer lanes are not allowed")
        if type(lane.unit_cost) is not int or lane.unit_cost < 0:
            raise ValueError("lane unit_cost must be a non-negative integer cost unit")
        if type(lane.capacity_units) is not int or lane.capacity_units < 0:
            raise ValueError("lane capacity must be a non-negative integer")
        if type(lane.transit_days) is not int or lane.transit_days < 0:
            raise ValueError("lane transit_days must be a non-negative integer")
        if not lane.handling_class.strip():
            raise ValueError("lane handling_class must be non-blank")

    for demand in demands:
        if type(demand.handling_class) is not str or not demand.handling_class.strip():
            raise ValueError("demand handling_class must be non-blank")

    total_demand = sum(demand_by_warehouse.values())
    if total_demand == 0:
        return TransferPlan(
            status="optimal",
            planning_timestamp=planning_timestamp,
            planning_horizon_days=planning_horizon_days,
            sku_id=sku_id,
            currency=plan_currency,
            allocations=(),
            unmet_by_warehouse={},
            inbound_coverage_by_warehouse=inbound_coverage,
            net_demand_by_warehouse=dict(demand_by_warehouse),
            unused_surplus_by_warehouse={
                warehouse: units for warehouse, units in positions.items() if units
            },
            total_transferred_units=0,
            total_unmet_units=0,
            total_cost=0,
            solver="no-demand short-circuit",
            diagnostics=("no net demand remains within the planning horizon",),
        )

    eligible_lanes = tuple(
        lane
        for lane in lanes
        if lane.available
        and lane.capacity_units > 0
        and lane.transit_days <= planning_horizon_days
        and any(
            row.warehouse_id == lane.source_warehouse_id
            and _lot_meets_lane_shelf_life(row, lane, planning_start)
            for row in inventory
        )
        and any(
            demand.warehouse_id == lane.destination_warehouse_id
            and _lane_accepts_handling_class(lane, demand.handling_class)
            for demand in demands
        )
    )
    total_supply = sum(positions.values())
    maximum_lane_cost = max((lane.unit_cost for lane in eligible_lanes), default=0)
    maximum_total_lane_cost = maximum_lane_cost * total_demand
    penalty = unmet_penalty_cost if unmet_penalty_cost is not None else maximum_total_lane_cost + 1
    if type(penalty) is not int or penalty <= maximum_total_lane_cost:
        raise ValueError("unmet_penalty_cost must exceed the maximum possible aggregate lane cost")
    maximum_priority = max((row.priority for row in demands), default=0)
    maximum_objective = maximum_total_lane_cost + penalty * (maximum_priority + 1) * total_demand
    if maximum_objective > MAX_INT64:
        raise ValueError("maximum objective exceeds the OR-Tools signed 64-bit integer range")

    try:
        min_cost_flow = cast(Any, import_module("ortools.graph.python.min_cost_flow"))
    except ImportError as exc:
        raise RuntimeError(
            'Install the optional "allocation-research" extra to run OR-Tools.'
        ) from exc

    source_nodes = {warehouse: index for index, warehouse in enumerate(sorted(positions))}
    demand_offset = len(source_nodes)
    demand_nodes = {
        warehouse: demand_offset + index
        for index, warehouse in enumerate(sorted(demand_by_warehouse))
    }
    dummy_source = demand_offset + len(demand_nodes)
    sink = dummy_source + 1
    solver = min_cost_flow.SimpleMinCostFlow()
    arc_meta: list[tuple[str, Any]] = []

    for lane in eligible_lanes:
        lot_rows = tuple(
            row
            for row in inventory
            if row.warehouse_id == lane.source_warehouse_id
            and _lot_meets_lane_shelf_life(row, lane, planning_start)
        )
        capacity = min(lane.capacity_units, sum(row.transferable_units for row in lot_rows))
        if capacity <= 0:
            continue
        arc = solver.add_arc_with_capacity_and_unit_cost(
            source_nodes[lane.source_warehouse_id],
            demand_nodes[lane.destination_warehouse_id],
            capacity,
            lane.unit_cost,
        )
        arc_meta.append(("lane", (lane, lot_rows, arc)))

    for warehouse, supply in sorted(positions.items()):
        if supply:
            arc = solver.add_arc_with_capacity_and_unit_cost(
                source_nodes[warehouse], sink, supply, 0
            )
            arc_meta.append(("unused", (warehouse, arc)))

    solver.add_arc_with_capacity_and_unit_cost(dummy_source, sink, total_demand, 0)

    for warehouse, required in sorted(demand_by_warehouse.items()):
        if required:
            demand_priority = next(row.priority for row in demands if row.warehouse_id == warehouse)
            destination_penalty = penalty * (demand_priority + 1)
            arc = solver.add_arc_with_capacity_and_unit_cost(
                dummy_source, demand_nodes[warehouse], required, destination_penalty
            )
            arc_meta.append(("unmet", (warehouse, arc, destination_penalty)))

    for warehouse, node in source_nodes.items():
        solver.set_node_supply(node, positions[warehouse])
    for warehouse, node in demand_nodes.items():
        solver.set_node_supply(node, -demand_by_warehouse[warehouse])
    solver.set_node_supply(dummy_source, total_demand)
    solver.set_node_supply(sink, -total_supply)

    status = solver.solve()
    if status != solver.OPTIMAL:
        return TransferPlan(
            status="solver_failure",
            planning_timestamp=planning_timestamp,
            planning_horizon_days=planning_horizon_days,
            sku_id=sku_id,
            currency=plan_currency,
            allocations=(),
            unmet_by_warehouse=dict(demand_by_warehouse),
            inbound_coverage_by_warehouse=inbound_coverage,
            net_demand_by_warehouse=dict(demand_by_warehouse),
            unused_surplus_by_warehouse=dict(positions),
            total_transferred_units=0,
            total_unmet_units=total_demand,
            total_cost=0,
            solver="OR-Tools SimpleMinCostFlow",
            diagnostics=(f"solver returned non-optimal status {status}",),
        )

    allocations: list[TransferAllocation] = []
    remaining_lot_units = {
        (row.warehouse_id, row.lot_id): _available_lot_units(row, planning_start)
        for row in inventory
    }
    penalty_by_warehouse = {
        metadata[0]: metadata[2] for kind, metadata in arc_meta if kind == "unmet"
    }
    unmet: dict[str, int] = {}
    unused: dict[str, int] = {}
    for kind, metadata in arc_meta:
        if kind == "lane":
            lane, lot_rows, arc = metadata
            units = solver.flow(arc)
            remaining = units
            for lot in lot_rows:
                lot_key = (lot.warehouse_id, lot.lot_id)
                moved = min(remaining, remaining_lot_units[lot_key])
                if moved:
                    remaining_lot_units[lot_key] -= moved
                    allocations.append(
                        TransferAllocation(
                            lane_id=lane.lane_id,
                            source_warehouse_id=lane.source_warehouse_id,
                            destination_warehouse_id=lane.destination_warehouse_id,
                            sku_id=sku_id,
                            lot_id=lot.lot_id,
                            units=moved,
                            unit_cost=lane.unit_cost,
                            currency=lane.currency,
                            transit_days=lane.transit_days,
                            total_cost=moved * lane.unit_cost,
                        )
                    )
                    remaining -= moved
                if remaining == 0:
                    break
            if remaining:
                raise RuntimeError("solver flow could not be assigned to source lots")
        elif kind == "unmet":
            warehouse, arc, _destination_penalty = metadata
            if solver.flow(arc):
                unmet[warehouse] = solver.flow(arc)
        else:
            warehouse, arc = metadata
            if solver.flow(arc):
                unused[warehouse] = solver.flow(arc)

    allocations.sort(
        key=lambda row: (
            row.source_warehouse_id,
            row.destination_warehouse_id,
            row.lane_id,
            row.lot_id,
        )
    )
    total_unmet = sum(unmet.values())
    total_transferred = sum(row.units for row in allocations)
    diagnostics: list[str] = []
    if total_unmet:
        diagnostics.append(
            "network capacity or protected source supply is insufficient for all demand"
        )
    if not eligible_lanes and total_demand:
        diagnostics.append(
            "no eligible available lane connects transferable stock to destination demand"
        )
    return TransferPlan(
        status="optimal_with_unmet_demand" if total_unmet else "optimal",
        planning_timestamp=planning_timestamp,
        planning_horizon_days=planning_horizon_days,
        sku_id=sku_id,
        currency=plan_currency,
        allocations=tuple(allocations),
        unmet_by_warehouse=unmet,
        inbound_coverage_by_warehouse=inbound_coverage,
        net_demand_by_warehouse=dict(demand_by_warehouse),
        unused_surplus_by_warehouse=unused,
        total_transferred_units=total_transferred,
        total_unmet_units=total_unmet,
        total_cost=sum(row.total_cost for row in allocations)
        + sum(units * penalty_by_warehouse[warehouse] for warehouse, units in unmet.items()),
        solver="OR-Tools SimpleMinCostFlow",
        diagnostics=tuple(diagnostics),
    )


def allocate_greedy_interwarehouse_transfers(
    inventory: tuple[WarehouseInventory, ...],
    lanes: tuple[TransferLane, ...],
    demands: tuple[WarehouseDemand, ...],
    *,
    planning_timestamp: str,
    unmet_penalty_cost: int | None = None,
    inbound_shipments: tuple[InboundShipment, ...] = (),
    planning_horizon_days: int = 7,
) -> TransferPlan:
    """Return a deterministic priority-first, cheapest-lane greedy baseline.

    The same committed inbound and planning-horizon semantics are applied as
    in the OR-Tools implementation. This heuristic is intentionally transparent
    and not globally optimal.
    It is used only as a comparison baseline for the min-cost-flow evaluation.
    """
    if type(inventory) is not tuple or type(lanes) is not tuple or type(demands) is not tuple:
        raise ValueError("inventory, lanes, and demands must be immutable tuples")
    if not inventory or not demands:
        raise ValueError("inventory and destination demands are required")
    if type(planning_timestamp) is not str or not planning_timestamp.strip():
        raise ValueError("planning_timestamp must be non-blank")
    if type(inbound_shipments) is not tuple:
        raise ValueError("inbound_shipments must be an immutable tuple")
    sku_ids = {row.sku_id for row in inventory} | {row.sku_id for row in demands}
    if len(sku_ids) != 1:
        raise ValueError("one planning run may contain exactly one SKU")
    sku_id = next(iter(sku_ids))
    planning_start = _parse_timestamp("planning_timestamp", planning_timestamp)
    if {row.as_of for row in inventory} != {planning_timestamp}:
        raise ValueError("all inventory rows must match the planning timestamp")
    _validate_inventory(inventory, sku_id)
    plan_currency = _validate_lanes(lanes)

    demand_by_warehouse: dict[str, int] = {}
    for demand in demands:
        if (
            type(demand.warehouse_id) is not str
            or not demand.warehouse_id.strip()
            or type(demand.handling_class) is not str
            or not demand.handling_class.strip()
            or type(demand.required_units) is not int
            or demand.required_units < 0
            or type(demand.priority) is not int
            or demand.priority < 0
        ):
            raise ValueError("destination demand fields are invalid")
        if demand.warehouse_id in demand_by_warehouse:
            raise ValueError(f"duplicate destination demand: {demand.warehouse_id}")
        demand_by_warehouse[demand.warehouse_id] = demand.required_units

    inbound_coverage, net_demand_by_warehouse = _net_destination_demands(
        inventory,
        demands,
        inbound_shipments,
        planning_timestamp=planning_timestamp,
        planning_horizon_days=planning_horizon_days,
        sku_id=sku_id,
    )
    demand_by_warehouse = net_demand_by_warehouse

    positions: dict[str, int] = {}
    remaining_by_lot: dict[tuple[str, str], int] = {}
    for row in inventory:
        available = _available_lot_units(row, planning_start)
        positions[row.warehouse_id] = positions.get(row.warehouse_id, 0) + available
        remaining_by_lot[(row.warehouse_id, row.lot_id)] = available

    for lane in lanes:
        if (
            lane.source_warehouse_id not in positions
            or lane.destination_warehouse_id not in demand_by_warehouse
            or lane.source_warehouse_id == lane.destination_warehouse_id
            or type(lane.unit_cost) is not int
            or lane.unit_cost < 0
            or type(lane.capacity_units) is not int
            or lane.capacity_units < 0
            or type(lane.transit_days) is not int
            or lane.transit_days < 0
            or not lane.handling_class.strip()
        ):
            raise ValueError("transfer lane fields are invalid")

    ordered_lanes = tuple(
        sorted(
            enumerate(lanes),
            key=lambda item: (
                item[1].unit_cost,
                item[1].transit_days,
                item[1].source_warehouse_id,
                item[1].destination_warehouse_id,
                item[1].lane_id,
            ),
        )
    )
    lane_remaining = {
        index: lane.capacity_units if lane.available else 0 for index, lane in ordered_lanes
    }
    eligible_costs = [
        lane.unit_cost
        for _, lane in ordered_lanes
        if lane.available
        and lane.capacity_units > 0
        and lane.transit_days <= planning_horizon_days
        and any(
            row.warehouse_id == lane.source_warehouse_id
            and _lot_meets_lane_shelf_life(row, lane, planning_start)
            for row in inventory
        )
        and any(
            demand.warehouse_id == lane.destination_warehouse_id
            and _lane_accepts_handling_class(lane, demand.handling_class)
            for demand in demands
        )
    ]
    total_demand = sum(demand_by_warehouse.values())
    maximum_total_lane_cost = max(eligible_costs, default=0) * total_demand
    penalty = unmet_penalty_cost if unmet_penalty_cost is not None else maximum_total_lane_cost + 1
    if type(penalty) is not int or penalty <= maximum_total_lane_cost:
        raise ValueError("unmet_penalty_cost must exceed the maximum possible aggregate lane cost")
    maximum_priority = max((row.priority for row in demands), default=0)
    maximum_objective = maximum_total_lane_cost + penalty * (maximum_priority + 1) * total_demand
    if maximum_objective > MAX_INT64:
        raise ValueError("maximum objective exceeds the OR-Tools signed 64-bit integer range")

    allocations: list[TransferAllocation] = []
    unmet: dict[str, int] = {}
    penalty_by_warehouse: dict[str, int] = {}
    for demand in sorted(demands, key=lambda row: (-row.priority, row.warehouse_id)):
        remaining = demand_by_warehouse[demand.warehouse_id]
        for lane_index, lane in ordered_lanes:
            if (
                remaining == 0
                or lane.destination_warehouse_id != demand.warehouse_id
                or not lane.available
                or lane_remaining[lane_index] == 0
                or lane.transit_days > planning_horizon_days
                or not _lane_accepts_handling_class(lane, demand.handling_class)
            ):
                continue
            lots = sorted(
                (
                    row
                    for row in inventory
                    if row.warehouse_id == lane.source_warehouse_id
                    and _lot_meets_lane_shelf_life(row, lane, planning_start)
                    and remaining_by_lot[(row.warehouse_id, row.lot_id)] > 0
                ),
                key=lambda row: row.lot_id,
            )
            for lot in lots:
                moved = min(
                    remaining,
                    lane_remaining[lane_index],
                    remaining_by_lot[(lot.warehouse_id, lot.lot_id)],
                )
                if moved <= 0:
                    continue
                allocations.append(
                    TransferAllocation(
                        lane_id=lane.lane_id,
                        source_warehouse_id=lane.source_warehouse_id,
                        destination_warehouse_id=lane.destination_warehouse_id,
                        sku_id=sku_id,
                        lot_id=lot.lot_id,
                        units=moved,
                        unit_cost=lane.unit_cost,
                        currency=lane.currency,
                        transit_days=lane.transit_days,
                        total_cost=moved * lane.unit_cost,
                    )
                )
                remaining -= moved
                lane_remaining[lane_index] -= moved
                remaining_by_lot[(lot.warehouse_id, lot.lot_id)] -= moved
                if remaining == 0 or lane_remaining[lane_index] == 0:
                    break
        if remaining:
            unmet[demand.warehouse_id] = remaining
            penalty_by_warehouse[demand.warehouse_id] = penalty * (demand.priority + 1)

    unused: dict[str, int] = {}
    for row in inventory:
        remaining = remaining_by_lot[(row.warehouse_id, row.lot_id)]
        if remaining:
            unused[row.warehouse_id] = unused.get(row.warehouse_id, 0) + remaining

    allocations.sort(
        key=lambda row: (
            row.source_warehouse_id,
            row.destination_warehouse_id,
            row.lane_id,
            row.lot_id,
        )
    )
    total_unmet = sum(unmet.values())
    total_transferred = sum(row.units for row in allocations)
    diagnostics = ("greedy baseline left demand unmet",) if total_unmet else ()
    return TransferPlan(
        status="greedy_with_unmet_demand" if total_unmet else "greedy_complete",
        planning_timestamp=planning_timestamp,
        planning_horizon_days=planning_horizon_days,
        sku_id=sku_id,
        currency=plan_currency,
        allocations=tuple(allocations),
        unmet_by_warehouse=unmet,
        inbound_coverage_by_warehouse=inbound_coverage,
        net_demand_by_warehouse=dict(demand_by_warehouse),
        unused_surplus_by_warehouse=unused,
        total_transferred_units=total_transferred,
        total_unmet_units=total_unmet,
        total_cost=sum(row.total_cost for row in allocations)
        + sum(units * penalty_by_warehouse[warehouse] for warehouse, units in unmet.items()),
        solver="deterministic priority-first cheapest-lane greedy",
        diagnostics=diagnostics,
    )
