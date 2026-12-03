import sqlite3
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


def test_policy_registry_requires_supplier_evidence_and_rejects_contradictory_constraints(
    tmp_path,
) -> None:
    registry = ReplenishmentPolicyRegistry(tmp_path / "policies.sqlite")
    base = {"schema_version": 2, "policy_type": "newsvendor", "underage_cost": 9, "overage_cost": 1}
    with pytest.raises(ValueError, match="supplier_constraint_reference"):
        registry.register_policy(
            "tenant-a", "policy", "missing-moq-source", {**base, "supplier_moq": 12}
        )
    with pytest.raises(ValueError, match="supplier_constraint_reference"):
        registry.register_policy(
            "tenant-a", "policy", "missing-pack-source", {**base, "supplier_pack_size": 6}
        )
    with pytest.raises(ValueError, match="must not contradict"):
        registry.register_policy(
            "tenant-a",
            "policy",
            "contradictory-pack",
            {
                **base,
                "pack_size": 6,
                "supplier_pack_size": 12,
                "supplier_constraint_reference": "vendor-contract:v1",
            },
        )

    valid = registry.register_policy(
        "tenant-a",
        "policy",
        "v1",
        {
            **base,
            "supplier_pack_size": 6,
            "supplier_moq": 12,
            "supplier_constraint_reference": "vendor-contract:v1",
            "review_period_days": 7,
            "safety_stock_multiplier": 0.5,
        },
    )
    assert valid.definition["supplier_pack_size"] == 6
    assert valid.definition["supplier_moq"] == 12
    assert valid.definition["review_period_days"] == 7
    assert valid.definition["safety_stock_multiplier"] == 0.5


@pytest.mark.parametrize(
    "extra",
    [
        {"review_period_days": -1},
        {"review_period_days": True},
        {"review_period_days": 366},
        {"safety_stock_multiplier": -0.1},
        {"safety_stock_multiplier": float("nan")},
        {"supplier_moq": True},
        {"supplier_pack_size": 0},
    ],
)
def test_policy_registry_rejects_invalid_extended_constraints(tmp_path, extra) -> None:
    registry = ReplenishmentPolicyRegistry(tmp_path / "policies.sqlite")
    definition = {
        "schema_version": 2,
        "policy_type": "newsvendor",
        "underage_cost": 9,
        "overage_cost": 1,
        **extra,
    }
    if "supplier_moq" in extra or extra.get("supplier_pack_size", 1) not in (0, 1):
        definition["supplier_constraint_reference"] = "vendor-contract:v1"
    with pytest.raises(ValueError):
        registry.register_policy("tenant-a", "policy", "v1", definition)


def test_policy_schema_version_guards_extended_fields(tmp_path) -> None:
    registry = ReplenishmentPolicyRegistry(tmp_path / "schema.sqlite")
    with pytest.raises(ValueError, match="schema_version=2"):
        registry.register_policy(
            "tenant-a",
            "policy",
            "legacy-with-v2-field",
            {
                "schema_version": 1,
                "policy_type": "newsvendor",
                "underage_cost": 9,
                "overage_cost": 1,
                "review_period_days": 7,
            },
        )
    with pytest.raises(ValueError, match="schema_version must be 1 or 2"):
        registry.register_policy(
            "tenant-a",
            "policy",
            "unsupported-schema",
            {
                "schema_version": 3,
                "policy_type": "newsvendor",
                "underage_cost": 9,
                "overage_cost": 1,
            },
        )
