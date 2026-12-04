import sqlite3
from typing import Any
from contextlib import closing

import pytest

from demand_forecast_kit.policy_registry import ReplenishmentPolicyRegistry


def _definition(underage: float = 9.0) -> dict[str, object]:
    return {
        "policy_type": "newsvendor",
        "underage_cost": underage,
        "overage_cost": 1.0,
        "pack_size": 6,
        "metadata": {"owner": "inventory"},
    }


def test_policy_versions_are_immutable_idempotent_and_tenant_scoped(tmp_path) -> None:
    registry = ReplenishmentPolicyRegistry(tmp_path / "policies.sqlite")
    first = registry.register_policy("tenant-a", "service-level", "v1", _definition())
    retry = registry.register_policy("tenant-a", "service-level", "v1", _definition())

    assert retry == first
    assert registry.get_policy("tenant-a", "service-level", "v1") == first
    with pytest.raises(ValueError, match="different definition"):
        registry.register_policy("tenant-a", "service-level", "v1", _definition(4.0))
    assert registry.list_policies("tenant-b", "service-level") == ()


def test_policy_activation_uses_compare_and_swap_and_supports_explicit_rollback(tmp_path) -> None:
    registry = ReplenishmentPolicyRegistry(tmp_path / "policies.sqlite")
    registry.register_policy("tenant-a", "service-level", "v1", _definition())
    registry.register_policy("tenant-a", "service-level", "v2", _definition(4.0))

    first = registry.activate("tenant-a", "service-level", "v1", expected_active_version=None)
    second = registry.activate("tenant-a", "service-level", "v2", expected_active_version="v1")
    with pytest.raises(ValueError, match="active policy version changed"):
        registry.activate("tenant-a", "service-level", "v1", expected_active_version=None)
    rollback = registry.rollback("tenant-a", "service-level", "v1", expected_active_version="v2")

    assert first.action == "activate"
    assert second.previous_policy_version == "v1"
    assert rollback.action == "rollback"
    active = registry.get_active("tenant-a", "service-level")
    assert active is not None and active.policy_version == "v1"
    assert [event.action for event in registry.activation_history("tenant-a", "service-level")] == [
        "activate",
        "activate",
        "rollback",
    ]


def test_policy_definitions_reject_invalid_costs_pack_sizes_and_fields(tmp_path) -> None:
    registry = ReplenishmentPolicyRegistry(tmp_path / "policies.sqlite")
    for definition in (
        {"policy_type": "unknown", "underage_cost": 1, "overage_cost": 1},
        {"policy_type": "newsvendor", "underage_cost": 0, "overage_cost": 1},
        {"policy_type": "newsvendor", "underage_cost": float("nan"), "overage_cost": 1},
        {"policy_type": "newsvendor", "underage_cost": 1, "overage_cost": 1, "pack_size": True},
        {**_definition(), "unexpected": True},
    ):
        with pytest.raises(ValueError):
            registry.register_policy("tenant-a", "bad-policy", "v1", definition)


def test_policy_version_and_activation_history_are_immutable(tmp_path) -> None:
    database = tmp_path / "policies.sqlite"
    registry = ReplenishmentPolicyRegistry(database)
    registry.register_policy("tenant-a", "service-level", "v1", _definition())
    registry.activate("tenant-a", "service-level", "v1", expected_active_version=None)

    with closing(sqlite3.connect(database)) as db, db:
        with pytest.raises(sqlite3.IntegrityError, match="policy versions are immutable"):
            db.execute(
                "UPDATE replenishment_policy_versions SET definition_json='{}' "
                "WHERE tenant_id='tenant-a'"
            )
        with pytest.raises(sqlite3.IntegrityError, match="policy events are immutable"):
            db.execute("DELETE FROM replenishment_policy_events")


def test_policy_schema_accepts_review_safety_stock_and_evidenced_supplier_terms(tmp_path) -> None:
    registry = ReplenishmentPolicyRegistry(tmp_path / "policy-extension.sqlite")
    record = registry.register_policy(
        "tenant-a",
        "periodic-policy",
        "v1",
        {
            **_definition(),
            "review_period_days": 7,
            "safety_stock_multiplier": 0.75,
            "supplier_constraints": {
                "supplier-a": {
                    "minimum_order_quantity": 24,
                    "pack_size": 6,
                    "evidence_reference": "contract://supplier-a/terms-v1",
                    "source_kind": "contract",
                }
            },
        },
    )

    assert record.definition["review_period_days"] == 7
    assert record.definition["safety_stock_multiplier"] == 0.75
    assert record.definition["supplier_constraints"]["supplier-a"]["minimum_order_quantity"] == 24


@pytest.mark.parametrize(
    "constraint",
    [
        {
            "minimum_order_quantity": 10,
            "pack_size": 2,
            "evidence_reference": "",
            "source_kind": "contract",
        },
        {
            "minimum_order_quantity": -1,
            "pack_size": 2,
            "evidence_reference": "contract://supplier-a/v1",
            "source_kind": "contract",
        },
        {
            "minimum_order_quantity": 10,
            "pack_size": 0,
            "evidence_reference": "contract://supplier-a/v1",
            "source_kind": "contract",
        },
        {
            "minimum_order_quantity": 10,
            "pack_size": 2,
            "evidence_reference": "scenario://synthetic",
            "source_kind": "simulated",
        },
    ],
)
def test_policy_schema_rejects_unproven_supplier_constraints(tmp_path, constraint) -> None:
    registry = ReplenishmentPolicyRegistry(tmp_path / "invalid-policy.sqlite")
    definition = {
        **_definition(),
        "supplier_constraints": {"supplier-a": constraint},
    }
    with pytest.raises(ValueError):
        registry.register_policy("tenant-a", "bad-policy", "v1", definition)


@pytest.mark.parametrize(
    ("extra", "message"),
    [
        ({"review_period_days": -1}, "review_period_days"),
        ({"review_period_days": 366}, "review_period_days"),
        ({"safety_stock_multiplier": -0.1}, "safety_stock_multiplier"),
        ({"safety_stock_multiplier": 11.0}, "safety_stock_multiplier"),
        ({"supplier_constraints": []}, "supplier_constraints"),
        ({"supplier_constraints": {1: {}}}, "supplier constraint keys"),
        ({"supplier_constraints": {"supplier-a": []}}, "must be objects"),
        ({"supplier_constraints": {"supplier-a": {"minimum_order_quantity": 1}}}, "require MOQ"),
        ({"description": ""}, "description"),
        ({"metadata": []}, "metadata"),
    ],
)
def test_policy_schema_rejects_malformed_extension_fields(
    tmp_path, extra: dict[str, Any], message: str
) -> None:
    registry = ReplenishmentPolicyRegistry(tmp_path / "malformed-policy.sqlite")
    definition = _definition()
    definition.update(extra)
    with pytest.raises(ValueError, match=message):
        registry.register_policy("tenant-a", "bad-policy", "v1", definition)


def test_policy_schema_rejects_supplier_ids_that_collide_after_normalization(tmp_path) -> None:
    registry = ReplenishmentPolicyRegistry(tmp_path / "duplicate-supplier.sqlite")
    terms = {
        "minimum_order_quantity": 1,
        "pack_size": 1,
        "evidence_reference": "contract://supplier-a/v1",
        "source_kind": "contract",
    }
    definition = {
        **_definition(),
        "supplier_constraints": {
            "supplier-a": terms,
            " supplier-a ": terms,
        },
    }
    with pytest.raises(ValueError, match="unique after normalization"):
        registry.register_policy("tenant-a", "bad-policy", "v1", definition)
