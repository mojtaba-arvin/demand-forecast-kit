"""Create disposable synthetic ERPNext fixtures for the GitHub Actions integration job."""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

import frappe
from frappe.core.doctype.user.user import generate_keys
from frappe.permissions import add_permission, has_permission

ROLE = "DFK Integration Read Only"
USER = "dfk-ci-integration@example.com"
WAREHOUSE = "DFK-CI-WH"
ITEMS = ("DFK-CI-ITEM-1", "DFK-CI-ITEM-2")
INVOICES = ("DFK-CI-SI-0001", "DFK-CI-SI-0002")
PURCHASE_ORDERS = ("DFK-CI-PO-0001", "DFK-CI-PO-0002")
FIXTURE_PATH = Path("/tmp/dfk-erpnext-fixture.json")

READ_ONLY_DOCTYPES = (
    "Item",
    "Bin",
    "Sales Invoice",
    "Sales Invoice Item",
    "Purchase Order",
    "Purchase Order Item",
)
PARENT_DOCTYPES = {
    "Sales Invoice Item": "Sales Invoice",
    "Purchase Order Item": "Purchase Order",
}
STANDARD_COLUMNS = {
    "name",
    "owner",
    "creation",
    "modified",
    "modified_by",
    "docstatus",
    "idx",
    "parent",
    "parenttype",
    "parentfield",
}


def _insert_row(
    doctype: str,
    name: str,
    values: dict[str, Any],
    *,
    docstatus: int = 0,
    parent: str | None = None,
    parentfield: str | None = None,
    idx: int = 1,
) -> None:
    """Insert a minimal row directly; do not invoke business-document workflows."""
    if frappe.db.exists(doctype, name):
        return
    valid_columns = set(frappe.get_meta(doctype).get_valid_columns())
    row: dict[str, Any] = {
        "name": name,
        "owner": "Administrator",
        "creation": datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f"),
        "modified": datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f"),
        "modified_by": "Administrator",
        "docstatus": docstatus,
        "idx": idx,
        **values,
    }
    if parent is not None:
        parenttype = "Sales Invoice" if doctype == "Sales Invoice Item" else "Purchase Order"
        row.update(
            {
                "parent": parent,
                "parenttype": parenttype,
                "parentfield": parentfield or "items",
            }
        )
    unknown = sorted(set(row) - valid_columns - STANDARD_COLUMNS)
    if unknown:
        raise RuntimeError(f"{doctype} fixture uses unsupported fields: {unknown}")
    columns = list(row)
    column_sql = ", ".join(f"`{column}`" for column in columns)
    placeholders = ", ".join(["%s"] * len(columns))
    frappe.db.sql(
        f"INSERT INTO `tab{doctype}` ({column_sql}) VALUES ({placeholders})",
        tuple(row[column] for column in columns),
    )


def _create_read_only_user() -> dict[str, str]:
    if not frappe.db.exists("Role", ROLE):
        frappe.get_doc({"doctype": "Role", "role_name": ROLE, "desk_access": 0}).insert(
            ignore_permissions=True, ignore_mandatory=True
        )

    for doctype in ("Item", "Bin", "Sales Invoice", "Purchase Order"):
        add_permission(doctype, ROLE, 0, "read")

    if frappe.db.exists("User", USER):
        user = frappe.get_doc("User", USER)
        user.set("roles", [])
        user.append("roles", {"role": ROLE})
        user.save(ignore_permissions=True)
    else:
        user = frappe.get_doc(
            {
                "doctype": "User",
                "email": USER,
                "first_name": "DFK CI Integration",
                "enabled": 1,
                "user_type": "System User",
                "send_welcome_email": 0,
                "roles": [{"role": ROLE}],
            }
        )
        user.insert(ignore_permissions=True, ignore_mandatory=True)

    for doctype in READ_ONLY_DOCTYPES:
        parent_doctype = PARENT_DOCTYPES.get(doctype)
        permission_args = {"parent_doctype": parent_doctype} if parent_doctype else {}
        if not has_permission(doctype, "read", user=USER, **permission_args):
            raise RuntimeError(f"read permission was not granted for {doctype}")
        for action in ("create", "write", "delete", "submit", "cancel", "amend"):
            if has_permission(doctype, action, user=USER, **permission_args):
                raise RuntimeError(f"unexpected {action} permission for {doctype}")

    return generate_keys(USER)


def _create_fixtures() -> dict[str, int]:
    for index, item in enumerate(ITEMS, start=1):
        _insert_row(
            "Bin",
            f"DFK-CI-BIN-000{index}",
            {
                "item_code": item,
                "warehouse": WAREHOUSE,
                "actual_qty": 10 + index,
                "reserved_qty": 1,
            },
        )

    for index, (invoice, item) in enumerate(zip(INVOICES, ITEMS, strict=True), start=1):
        _insert_row(
            "Sales Invoice",
            invoice,
            {
                "customer": "DFK-CI-CUSTOMER",
                "company": "DFK-CI-COMPANY",
                "posting_date": f"2026-12-0{index}",
            },
            docstatus=1,
        )
        _insert_row(
            "Sales Invoice Item",
            f"DFK-CI-SII-000{index}",
            {
                "item_code": item,
                "qty": 2 + index,
                "rate": 10,
                "warehouse": WAREHOUSE,
            },
            docstatus=1,
            parent=invoice,
            parentfield="items",
        )

    for index, (order, item) in enumerate(zip(PURCHASE_ORDERS, ITEMS, strict=True), start=1):
        _insert_row(
            "Purchase Order",
            order,
            {
                "supplier": "DFK-CI-SUPPLIER",
                "company": "DFK-CI-COMPANY",
                "transaction_date": f"2026-12-0{index}",
                "schedule_date": f"2026-12-0{index + 7}",
            },
            docstatus=1,
        )
        _insert_row(
            "Purchase Order Item",
            f"DFK-CI-POI-000{index}",
            {
                "item_code": item,
                "qty": 5 + index,
                "received_qty": 2,
                "rate": 4,
                "warehouse": WAREHOUSE,
            },
            docstatus=1,
            parent=order,
            parentfield="items",
        )

    frappe.db.commit()
    submitted_invoices = frappe.get_all("Sales Invoice", filters={"docstatus": 1}, pluck="name")
    submitted_orders = frappe.get_all("Purchase Order", filters={"docstatus": 1}, pluck="name")
    return {
        "Bin": frappe.db.count("Bin", {"warehouse": WAREHOUSE}),
        "Sales Invoice": frappe.db.count("Sales Invoice", {"docstatus": ["in", [1, 2]]}),
        "Sales Invoice Item": (
            frappe.db.count(
                "Sales Invoice Item",
                {"parent": ["in", submitted_invoices], "warehouse": WAREHOUSE},
            )
            if submitted_invoices
            else 0
        ),
        "Purchase Order": frappe.db.count("Purchase Order", {"docstatus": ["in", [1, 2]]}),
        "Purchase Order Item": (
            frappe.db.count(
                "Purchase Order Item",
                {"parent": ["in", submitted_orders], "warehouse": WAREHOUSE},
            )
            if submitted_orders
            else 0
        ),
    }


def setup() -> None:
    """Create fixtures and write the ephemeral integration credentials/manifest."""
    credentials = _create_read_only_user()
    expected_counts = _create_fixtures()
    if any(count < 2 for count in expected_counts.values()):
        raise RuntimeError(f"fixture manifest is incomplete: {expected_counts}")

    payload = {
        "api_key": credentials["api_key"],
        "api_secret": credentials["api_secret"],
        "expected_counts": expected_counts,
        "warehouse_id": WAREHOUSE,
        "fixture_user": USER,
    }
    FIXTURE_PATH.write_text(
        json.dumps(payload, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    os.chmod(FIXTURE_PATH, 0o600)
    frappe.db.commit()
