"""Create disposable synthetic ERPNext fixtures for the GitHub Actions integration job."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import frappe
from frappe.core.doctype.user.user import generate_keys
from frappe.permissions import add_permission, has_permission

ROLE = "DFK Integration Read Only"
USER = "dfk-ci-integration@example.invalid"
WAREHOUSE = "DFK-CI-WH"
ITEMS = ("DFK-CI-ITEM-1", "DFK-CI-ITEM-2")
INVOICES = ("DFK-CI-SI-0001", "DFK-CI-SI-0002")
PURCHASE_ORDERS = ("DFK-CI-PO-0001", "DFK-CI-PO-0002")
FIXTURE_PATH = Path("/tmp/dfk-erpnext-fixture.json")

READ_ONLY_DOCTYPES = (
    "Bin",
    "Sales Invoice",
    "Sales Invoice Item",
    "Purchase Order",
    "Purchase Order Item",
)


def _insert_fixture(doctype: str, name: str, values: dict[str, Any]) -> str:
    if frappe.db.exists(doctype, name):
        return name
    document = frappe.get_doc({"doctype": doctype, "name": name, **values})
    document.flags.ignore_validate = True
    document.insert(
        ignore_permissions=True,
        ignore_links=True,
        ignore_mandatory=True,
        set_name=name,
    )
    return document.name


def _create_read_only_user() -> dict[str, str]:
    if not frappe.db.exists("Role", ROLE):
        frappe.get_doc(
            {"doctype": "Role", "role_name": ROLE, "desk_access": 0}
        ).insert(ignore_permissions=True, ignore_mandatory=True)

    for doctype in READ_ONLY_DOCTYPES:
        add_permission(doctype, ROLE, 0, "read")

    if frappe.db.exists("User", USER):
        user = frappe.get_doc("User", USER)
        user.roles = []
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
        if not has_permission(doctype, "read", user=USER):
            raise RuntimeError(f"read permission was not granted for {doctype}")
        for action in ("create", "write", "delete", "submit", "cancel", "amend"):
            if has_permission(doctype, action, user=USER):
                raise RuntimeError(f"unexpected {action} permission for {doctype}")

    return generate_keys(USER)


def _create_fixtures() -> dict[str, int]:
    for index, item in enumerate(ITEMS, start=1):
        _insert_fixture(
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
        _insert_fixture(
            "Sales Invoice",
            invoice,
            {
                "customer": "DFK-CI-CUSTOMER",
                "company": "DFK-CI-COMPANY",
                "posting_date": f"2026-12-0{index}",
                "items": [
                    {
                        "item_code": item,
                        "qty": 2 + index,
                        "rate": 10,
                        "warehouse": WAREHOUSE,
                    }
                ],
            },
        )
        frappe.db.sql(
            "UPDATE `tabSales Invoice` SET docstatus = 1 WHERE name = %s",
            invoice,
        )

    for index, (order, item) in enumerate(
        zip(PURCHASE_ORDERS, ITEMS, strict=True), start=1
    ):
        _insert_fixture(
            "Purchase Order",
            order,
            {
                "supplier": "DFK-CI-SUPPLIER",
                "company": "DFK-CI-COMPANY",
                "transaction_date": f"2026-12-0{index}",
                "schedule_date": f"2026-12-0{index + 7}",
                "items": [
                    {
                        "item_code": item,
                        "qty": 5 + index,
                        "received_qty": 2,
                        "rate": 4,
                        "warehouse": WAREHOUSE,
                    }
                ],
            },
        )
        frappe.db.sql(
            "UPDATE `tabPurchase Order` SET docstatus = 1 WHERE name = %s",
            order,
        )

    frappe.db.commit()
    submitted_invoices = frappe.get_all(
        "Sales Invoice", filters={"docstatus": 1}, pluck="name"
    )
    submitted_orders = frappe.get_all(
        "Purchase Order", filters={"docstatus": 1}, pluck="name"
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
