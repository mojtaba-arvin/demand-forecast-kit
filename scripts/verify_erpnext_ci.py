"""Exercise read-only ERPNext REST, permission filtering, and lifecycle reconciliation."""

from __future__ import annotations

import argparse
import json
import uuid
from pathlib import Path
from typing import Any

from demand_forecast_kit.erpnext import ERPNextClient
from demand_forecast_kit.operations import OperationalStore

TENANT = "erpnext-ci-tenant"


def _assert_snapshot(result: dict[str, Any], expected_counts: dict[str, int]) -> None:
    if result.get("snapshot_verified") is not True:
        raise RuntimeError("ERPNext reconciliation did not verify its two source snapshots")
    if result.get("expected_snapshot_counts") != expected_counts:
        raise RuntimeError("ERPNext result did not preserve the independent fixture manifest")
    if result.get("source_snapshot_counts") != expected_counts:
        raise RuntimeError("ERPNext REST counts do not match the MariaDB fixture manifest")


def _client(url: str, fixture: dict[str, Any], *, filtered: bool = False) -> ERPNextClient:
    key = fixture["filtered_api_key"] if filtered else fixture["api_key"]
    secret = fixture["filtered_api_secret"] if filtered else fixture["api_secret"]
    return ERPNextClient(url, str(key), str(secret), page_size=1, max_retries=0)


def _verify_permission_filtering(
    client: ERPNextClient,
    store_path: Path,
    warehouse_id: str,
    fixture: dict[str, Any],
    expected_counts: dict[str, int],
) -> dict[str, Any]:
    item_ids = fixture["item_ids"]
    invoice_ids = fixture["invoice_ids"]
    order_ids = fixture["purchase_order_ids"]

    visible_invoices = client._all_resources(
        "Sales Invoice",
        fields=["name", "posting_date", "docstatus", "modified"],
        filters=[["docstatus", "in", [1, 2]]],
    )
    visible_orders = client._all_resources(
        "Purchase Order",
        fields=["name", "supplier", "schedule_date", "docstatus", "modified"],
        filters=[["docstatus", "in", [1, 2]]],
    )
    filtered_bins = client._resource(
        "Bin",
        fields=["item_code", "warehouse", "actual_qty", "reserved_qty", "modified"],
        filters=[["warehouse", "=", warehouse_id]],
    )
    filtered_sales_items = client._all_resources(
        "Sales Invoice Item",
        fields=["item_code", "qty", "parent", "warehouse"],
        filters=[["parent", "in", invoice_ids], ["warehouse", "=", warehouse_id]],
        parent="Sales Invoice",
    )
    filtered_purchase_items = client._all_resources(
        "Purchase Order Item",
        fields=["item_code", "qty", "received_qty", "rate", "parent", "warehouse"],
        filters=[["parent", "in", order_ids], ["warehouse", "=", warehouse_id]],
        parent="Purchase Order",
    )

    if len(visible_invoices) != 2 or len(visible_orders) != 2:
        raise RuntimeError("filtered user should retain read access to parent documents")
    if filtered_bins or filtered_sales_items or filtered_purchase_items:
        raise RuntimeError(
            "Item User Permission did not filter linked source resources to empty: "
            f"bins={len(filtered_bins)} sales_items={len(filtered_sales_items)} "
            f"purchase_items={len(filtered_purchase_items)}"
        )

    probe_store = OperationalStore(
        store_path.with_name(f"permission-probe-{uuid.uuid4().hex}.sqlite")
    )
    probe_store.create_warehouse(TENANT, warehouse_id, "CI Warehouse", "ci")
    try:
        client.reconcile_warehouse(
            probe_store,
            TENANT,
            warehouse_id,
            expected_counts=expected_counts,
        )
    except ValueError:
        pass
    except RuntimeError as exc:
        if "no local changes were applied" not in str(exc):
            raise
    else:
        raise RuntimeError("permission-filtered empty resources were accepted as a valid snapshot")

    probe_position = probe_store.inventory_position(TENANT, warehouse_id, item_ids[0])
    if probe_position["as_of"] is not None or any(
        float(probe_position[field]) != 0
        for field in ("on_hand", "reserved", "backorders", "confirmed_inbound")
    ):
        raise RuntimeError("permission-filtered reconciliation mutated inventory before failing")
    if probe_store.demand_history(TENANT, warehouse_id, item_ids[0]):
        raise RuntimeError("permission-filtered reconciliation mutated demand before failing")
    try:
        probe_order = probe_store.get_purchase_order(TENANT, f"erpnext:{order_ids[0]}")
    except KeyError:
        probe_order = None
    if probe_order is not None:
        raise RuntimeError("permission-filtered reconciliation mutated purchase orders")

    return {
        "visible_parent_invoices": len(visible_invoices),
        "visible_parent_purchase_orders": len(visible_orders),
        "filtered_bin_rows": len(filtered_bins),
        "filtered_sales_item_rows": len(filtered_sales_items),
        "filtered_purchase_item_rows": len(filtered_purchase_items),
        "fail_closed": True,
    }


def _initial_phase(
    client: ERPNextClient,
    filtered_client: ERPNextClient,
    fixture: dict[str, Any],
    expected_counts: dict[str, int],
    store_path: Path,
    warehouse_id: str,
) -> None:
    permission_result = _verify_permission_filtering(
        filtered_client,
        store_path,
        warehouse_id,
        fixture,
        expected_counts,
    )

    store = OperationalStore(store_path)
    store.create_warehouse(TENANT, warehouse_id, "CI Warehouse", "ci")
    first = client.reconcile_warehouse(
        store,
        TENANT,
        warehouse_id,
        expected_counts=expected_counts,
    )
    _assert_snapshot(first, expected_counts)
    if first.get("inventory_items", 0) != 2:
        raise RuntimeError("ERPNext REST API did not return both Bin fixtures")
    if first.get("daily_demand_rows", 0) != 2:
        raise RuntimeError("ERPNext REST API did not return both submitted invoice items")
    if first.get("purchase_orders", 0) != 2:
        raise RuntimeError("ERPNext REST API did not return both purchase orders")

    item_id = fixture["item_ids"][0]
    store.record_inventory(TENANT, warehouse_id, item_id, 99, source="manual")
    repeated = client.reconcile_warehouse(
        store,
        TENANT,
        warehouse_id,
        expected_counts=expected_counts,
    )
    _assert_snapshot(repeated, expected_counts)
    if store.inventory_position(TENANT, warehouse_id, item_id)["on_hand"] != 99:
        raise RuntimeError("ERPNext reconciliation overwrote manually owned inventory")

    print(
        json.dumps(
            {
                "phase": "initial",
                "status": "passed",
                "site": "disposable-erpnext-v16",
                "fixture_user": fixture["fixture_user"],
                "page_size": 1,
                "snapshot_verified": first["snapshot_verified"],
                "expected_counts": expected_counts,
                "observed_counts": first["source_snapshot_counts"],
                "inventory_items": first["inventory_items"],
                "daily_demand_rows": first["daily_demand_rows"],
                "purchase_orders": first["purchase_orders"],
                "manual_inventory_preserved": 99,
                "permission_filter_probe": permission_result,
                "http_method_contract": "GET-only",
            },
            sort_keys=True,
        )
    )


def _mutated_phase(
    client: ERPNextClient,
    fixture: dict[str, Any],
    expected_counts: dict[str, int],
    store_path: Path,
    warehouse_id: str,
) -> None:
    store = OperationalStore(store_path)
    result = client.reconcile_warehouse(
        store,
        TENANT,
        warehouse_id,
        expected_counts=expected_counts,
    )
    _assert_snapshot(result, expected_counts)

    item_manual, item_deleted = fixture["item_ids"]
    invoice_cancelled, invoice_edited = fixture["invoice_ids"]
    order_deleted, order_retained = fixture["purchase_order_ids"]

    if result.get("deleted_inventory_items") != 1:
        raise RuntimeError("hard-deleted Bin was not reconciled as one inventory tombstone")
    if result.get("deleted_sales_invoices") != 1:
        raise RuntimeError("cancelled Sales Invoice was not removed from active demand")
    if result.get("deleted_purchase_orders") != 1:
        raise RuntimeError("hard-deleted Purchase Order was not reconciled as a tombstone")
    if store.inventory_position(TENANT, warehouse_id, item_manual)["on_hand"] != 99:
        raise RuntimeError("manual inventory ownership was lost during source deletion")
    if store.inventory_position(TENANT, warehouse_id, item_deleted)["on_hand"] != 0:
        raise RuntimeError("hard-deleted Bin inventory was not tombstoned")
    if store.demand_history(TENANT, warehouse_id, item_manual)[0]["demand"] != 0:
        raise RuntimeError("cancelled invoice demand remains active")
    if store.demand_history(TENANT, warehouse_id, item_deleted)[0]["demand"] != 9:
        raise RuntimeError("edited invoice quantity was not reconciled")
    if store.get_purchase_order(TENANT, f"erpnext:{order_deleted}")["status"] != "cancelled":
        raise RuntimeError("hard-deleted purchase order was not tombstoned")
    if (
        store.get_purchase_order(TENANT, f"erpnext:{order_retained}")["status"]
        != "partially_received"
    ):
        raise RuntimeError("retained partially received purchase order was not preserved")
    if store.list_erpnext_sales_invoice_ids(TENANT, warehouse_id) != {invoice_edited}:
        raise RuntimeError("active ERPNext invoice identity set is incorrect")

    if store.record_erpnext_inventory_snapshot(
        TENANT,
        warehouse_id,
        item_deleted,
        8,
        as_of="2026-12-01T09:02:00+00:00",
    ):
        raise RuntimeError("stale pre-delete inventory snapshot resurrected a hard-deleted Bin")

    print(
        json.dumps(
            {
                "phase": "mutated",
                "status": "passed",
                "expected_counts": expected_counts,
                "observed_counts": result["source_snapshot_counts"],
                "deleted_inventory_items": result["deleted_inventory_items"],
                "deleted_sales_invoices": result["deleted_sales_invoices"],
                "deleted_purchase_orders": result["deleted_purchase_orders"],
                "manual_inventory_preserved": 99,
                "edited_invoice_demand": 9,
                "cancelled_invoice": invoice_cancelled,
                "hard_deleted_bin": item_deleted,
                "hard_deleted_purchase_order": order_deleted,
            },
            sort_keys=True,
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    parser.add_argument("--fixture-file", type=Path, required=True)
    parser.add_argument("--store-path", type=Path, required=True)
    parser.add_argument("--phase", choices=("initial", "mutated"), required=True)
    args = parser.parse_args()

    fixture: dict[str, Any] = json.loads(args.fixture_file.read_text(encoding="utf-8"))
    client = _client(args.url, fixture)
    expected_counts = fixture["expected_counts"]
    warehouse_id = str(fixture["warehouse_id"])

    if args.phase == "initial":
        filtered_client = _client(args.url, fixture, filtered=True)
        _initial_phase(
            client,
            filtered_client,
            fixture,
            expected_counts,
            args.store_path,
            warehouse_id,
        )
    else:
        _mutated_phase(client, fixture, expected_counts, args.store_path, warehouse_id)


if __name__ == "__main__":
    main()
