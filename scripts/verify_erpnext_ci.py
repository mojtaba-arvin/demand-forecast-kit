"""Exercise the real ERPNext REST API with the read-only integration identity."""

from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path
from typing import Any

from demand_forecast_kit.erpnext import ERPNextClient
from demand_forecast_kit.operations import OperationalStore


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    parser.add_argument("--fixture-file", type=Path, required=True)
    args = parser.parse_args()

    fixture: dict[str, Any] = json.loads(args.fixture_file.read_text(encoding="utf-8"))
    client = ERPNextClient(
        args.url,
        str(fixture["api_key"]),
        str(fixture["api_secret"]),
        page_size=1,
        max_retries=0,
    )
    expected_counts = fixture["expected_counts"]
    warehouse_id = str(fixture["warehouse_id"])

    with tempfile.TemporaryDirectory(prefix="dfk-erpnext-ci-") as directory:
        store = OperationalStore(Path(directory) / "operations.sqlite")
        store.create_warehouse("erpnext-ci-tenant", warehouse_id, "CI Warehouse", "ci")
        result = client.reconcile_warehouse(
            store,
            "erpnext-ci-tenant",
            warehouse_id,
            expected_counts=expected_counts,
        )

        if result.get("snapshot_verified") is not True:
            raise RuntimeError("ERPNext reconciliation did not verify its two source snapshots")
        if result.get("expected_snapshot_counts") != expected_counts:
            raise RuntimeError("ERPNext result did not preserve the independent fixture manifest")
        if result.get("source_snapshot_counts") != expected_counts:
            raise RuntimeError("ERPNext REST counts do not match the MariaDB fixture manifest")
        if result.get("inventory_items", 0) < 1:
            raise RuntimeError("ERPNext REST API did not return the Bin fixture")
        if result.get("daily_demand_rows", 0) < 1:
            raise RuntimeError("ERPNext REST API did not return submitted Sales Invoice items")
        if result.get("purchase_orders", 0) < 1:
            raise RuntimeError("ERPNext REST API did not return submitted Purchase Order items")

        print(
            json.dumps(
                {
                    "status": "passed",
                    "site": "disposable-erpnext-v16",
                    "fixture_user": fixture["fixture_user"],
                    "page_size": 1,
                    "snapshot_verified": result["snapshot_verified"],
                    "expected_counts": expected_counts,
                    "observed_counts": result["source_snapshot_counts"],
                    "inventory_items": result["inventory_items"],
                    "daily_demand_rows": result["daily_demand_rows"],
                    "purchase_orders": result["purchase_orders"],
                    "http_method_contract": "GET-only",
                },
                sort_keys=True,
            )
        )


if __name__ == "__main__":
    main()
