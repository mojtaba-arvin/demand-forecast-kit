"""Add permission-filtered and lifecycle mutations to disposable ERPNext fixtures."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import frappe
from frappe.core.doctype.user.user import generate_keys
from frappe.permissions import has_permission

ROLE = "DFK Integration Read Only"
FILTERED_USER = "dfk-ci-filtered@example.com"
FILTERED_ITEM = "DFK-CI-ITEM-OTHER"
WAREHOUSE = "DFK-CI-WH"
ITEMS = ("DFK-CI-ITEM-1", "DFK-CI-ITEM-2")
INVOICES = ("DFK-CI-SI-0001", "DFK-CI-SI-0002")
PURCHASE_ORDERS = ("DFK-CI-PO-0001", "DFK-CI-PO-0002")
FIXTURE_PATH = Path("/tmp/dfk-erpnext-fixture.json")
PARENT_DOCTYPES = {
    "Sales Invoice Item": "Sales Invoice",
    "Purchase Order Item": "Purchase Order",
}


def _insert_item(item_code: str) -> None:
    if frappe.db.exists("Item", item_code):
        return
    valid_columns = set(frappe.get_meta("Item").get_valid_columns())
    values: dict[str, Any] = {
        "name": item_code,
        "owner": "Administrator",
        "creation": datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f"),
        "modified": datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f"),
        "modified_by": "Administrator",
        "docstatus": 0,
        "idx": 1,
        "item_code": item_code,
        "item_name": item_code,
        "item_group": "DFK-CI-ITEM-GROUP",
        "stock_uom": "Nos",
        "is_stock_item": 1,
    }
    standard = {"name", "owner", "creation", "modified", "modified_by", "docstatus", "idx"}
    unknown = sorted(set(values) - valid_columns - standard)
    if unknown:
        raise RuntimeError(f"Item fixture uses unsupported fields: {unknown}")
    columns = list(values)
    column_sql = ", ".join(f"`{column}`" for column in columns)
    placeholders = ", ".join(["%s"] * len(columns))
    frappe.db.sql(
        f"INSERT INTO `tabItem` ({column_sql}) VALUES ({placeholders})",
        tuple(values[column] for column in columns),
    )


def setup_permission_probe() -> None:
    """Create Item links and a read-only user restricted to a nonmatching Item."""
    for item in (*ITEMS, FILTERED_ITEM):
        _insert_item(item)

    user = frappe.get_doc(
        {
            "doctype": "User",
            "email": FILTERED_USER,
            "first_name": "DFK CI Filtered",
            "enabled": 1,
            "user_type": "System User",
            "send_welcome_email": 0,
            "roles": [{"role": ROLE}],
        }
    )
    if frappe.db.exists("User", FILTERED_USER):
        user = frappe.get_doc("User", FILTERED_USER)
        user.set("roles", [])
        user.append("roles", {"role": ROLE})
        user.save(ignore_permissions=True)
    else:
        user.insert(ignore_permissions=True, ignore_mandatory=True)

    for doctype, parent_doctype in (
        ("Bin", None),
        ("Sales Invoice", None),
        ("Sales Invoice Item", "Sales Invoice"),
        ("Purchase Order", None),
        ("Purchase Order Item", "Purchase Order"),
    ):
        permission_args = {"parent_doctype": parent_doctype} if parent_doctype else {}
        if not has_permission(doctype, "read", user=FILTERED_USER, **permission_args):
            raise RuntimeError(f"filtered user cannot read {doctype}")

    frappe.get_doc(
        {
            "doctype": "User Permission",
            "user": FILTERED_USER,
            "allow": "Item",
            "for_value": FILTERED_ITEM,
            "apply_to_all_doctypes": 1,
        }
    ).insert(ignore_permissions=True, ignore_mandatory=True)
    frappe.db.commit()

    payload = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    credentials = generate_keys(FILTERED_USER)
    payload["filtered_api_key"] = credentials["api_key"]
    payload["filtered_api_secret"] = credentials["api_secret"]
    payload["filtered_fixture_user"] = FILTERED_USER
    payload["item_ids"] = ITEMS
    payload["invoice_ids"] = INVOICES
    payload["purchase_order_ids"] = PURCHASE_ORDERS
    FIXTURE_PATH.write_text(
        json.dumps(payload, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    FIXTURE_PATH.chmod(0o600)


def _manifest() -> dict[str, int]:
    submitted_invoices = frappe.get_all(
        "Sales Invoice",
        filters={"docstatus": 1},
        pluck="name",
    )
    submitted_orders = frappe.get_all(
        "Purchase Order",
        filters={"docstatus": 1},
        pluck="name",
    )
    return {
        "Bin": frappe.db.count("Bin", {"warehouse": WAREHOUSE}),
        "Sales Invoice": frappe.db.count(
            "Sales Invoice", {"docstatus": ["in", [1, 2]]}
        ),
        "Sales Invoice Item": (
            frappe.db.count(
                "Sales Invoice Item",
                {"parent": ["in", submitted_invoices], "warehouse": WAREHOUSE},
            )
            if submitted_invoices
            else 0
        ),
        "Purchase Order": frappe.db.count(
            "Purchase Order", {"docstatus": ["in", [1, 2]]}
        ),
        "Purchase Order Item": (
            frappe.db.count(
                "Purchase Order Item",
                {"parent": ["in", submitted_orders], "warehouse": WAREHOUSE},
            )
            if submitted_orders
            else 0
        ),
    }


def mutate_fixtures() -> None:
    """Cancel/edit an invoice and hard-delete one Bin and one Purchase Order."""
    modified = (datetime.now() + timedelta(seconds=5)).strftime("%Y-%m-%d %H:%M:%S.%f")
    frappe.db.sql(
        "DELETE FROM `tabBin` WHERE item_code = %s AND warehouse = %s",
        (ITEMS[1], WAREHOUSE),
    )
    frappe.db.sql(
        "UPDATE `tabSales Invoice` SET docstatus = 2, modified = %s, "
        "modified_by = %s WHERE name = %s",
        (modified, "Administrator", INVOICES[0]),
    )
    frappe.db.sql(
        "UPDATE `tabSales Invoice Item` SET qty = %s, modified = %s, "
        "modified_by = %s WHERE name = %s",
        (9, modified, "Administrator", "DFK-CI-SII-0002"),
    )
    frappe.db.sql(
        "UPDATE `tabSales Invoice` SET modified = %s, modified_by = %s WHERE name = %s",
        (modified, "Administrator", INVOICES[1]),
    )
    frappe.db.sql(
        "DELETE FROM `tabPurchase Order Item` WHERE parent = %s AND parenttype = %s",
        (PURCHASE_ORDERS[0], "Purchase Order"),
    )
    frappe.db.sql(
        "DELETE FROM `tabPurchase Order` WHERE name = %s",
        (PURCHASE_ORDERS[0],),
    )
    frappe.db.commit()

    payload = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    payload["expected_counts"] = _manifest()
    payload["mutation"] = "cancel-invoice; edit-invoice-qty; hard-delete-bin-and-purchase-order"
    FIXTURE_PATH.write_text(
        json.dumps(payload, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    FIXTURE_PATH.chmod(0o600)
