"""Create disposable, synthetic ERPNext fixtures for the GitHub Actions integration job.

This module is copied into a throwaway Frappe container and invoked with:
    bench --site frontend execute dfk_erpnext_ci_fixtures.setup

It creates one dedicated read-only API user, a minimal five-DocType fixture, and a
source-side manifest derived from MariaDB (not from the connector's REST responses).
The API key/secret are written only to a mode-0600 file in the disposable container.
"""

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
ITEM = "DFK-CI-ITEM"
INVOICE = "DFK-CI-SI-0001"
PURCHASE_ORDER = "DFK-CI-PO-0001"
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
    _insert_fixture(
        "Bin",
        "DFK-CI-BIN-0001",
        {
            "item_code": ITEM,
            "warehouse": WAREHOUSE,
            "actual_qty": 12,
            "reserved_qty": 2,
        },
    )

    _insert_fixture(
        "Sales Invoice",
        INVOICE,
        {
            "customer": "DFK-CI-CUSTOMER",
            "company": "DFK-CI-COMPANY",
            "posting_date": "2026-12-01",
            "items": [
                {
                    "item_code": ITEM,
                    "qty": 3,
                    "rate": 10,
                    "warehouse": WAREHOUSE,
                }
            ],
        },
    )
    frappe.db.sql("UPDATE `tabSales Invoice` SET docstatus = 1 WHERE name = %s", INVOICE)

    _insert_fixture(
        "Purchase Order",
        PURCHASE_ORDER,
        {
            "supplier": "DFK-CI-SUPPLIER",
            "company": "DFK-CI-COMPANY",
            "transaction_date": "2026-12-01",
            "schedule_date": "2026-12-08",
            "items": [
                {
                    "item_code": ITEM,
                    "qty": 5,
                    "received_qty": 2,
                    "rate": 4,
                    "warehouse": WAREHOUSE,
                }
            ],
        },
    )
    frappe.db.sql(
        "UPDATE `tabPurchase Order` SET docstatus = 1 WHERE name = %s",
        PURCHASE_ORDER,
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
    if any(count < 1 for count in expected_counts.values()):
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
