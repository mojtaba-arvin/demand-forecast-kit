import sqlite3
from contextlib import closing

import pytest

from demand_forecast_kit.model_registry import ModelArtifactRegistry


def _register(
    registry: ModelArtifactRegistry, version: str, *, tenant_id: str = "tenant-a"
) -> None:
    registry.register_artifact(
        tenant_id,
        "demand-model",
        version,
        f"opaque-model-bytes:{version}".encode(),
        evaluation_report=f"out-of-sample-report:{version}".encode(),
        media_type="application/vnd.example.model",
        validation_mae=1.25,
        validation_sample_count=120,
        metadata={"dataset_fingerprint": "sha256:dataset", "seed": 7},
    )


def test_artifacts_and_evaluation_evidence_survive_registry_restart(tmp_path) -> None:
    database = tmp_path / "registry.sqlite"
    artifact_root = tmp_path / "artifacts"
    registry = ModelArtifactRegistry(database, artifact_root)
    _register(registry, "v1")

    restarted = ModelArtifactRegistry(database, artifact_root)
    record = restarted.get_artifact("tenant-a", "demand-model", "v1")

    assert record.validation_mae == 1.25
    assert record.validation_sample_count == 120
    assert record.metadata == {"dataset_fingerprint": "sha256:dataset", "seed": 7}
    assert restarted.read_artifact("tenant-a", "demand-model", "v1") == b"opaque-model-bytes:v1"
    assert (
        restarted.read_evaluation_report("tenant-a", "demand-model", "v1")
        == b"out-of-sample-report:v1"
    )


def test_register_is_idempotent_but_model_versions_are_immutable(tmp_path) -> None:
    registry = ModelArtifactRegistry(tmp_path / "registry.sqlite", tmp_path / "artifacts")
    _register(registry, "v1")
    original = registry.get_artifact("tenant-a", "demand-model", "v1")
    _register(registry, "v1")
    assert registry.get_artifact("tenant-a", "demand-model", "v1") == original

    with pytest.raises(ValueError, match="different content or evidence"):
        registry.register_artifact(
            "tenant-a",
            "demand-model",
            "v1",
            b"different-model-bytes",
            evaluation_report=b"out-of-sample-report:v1",
            media_type="application/vnd.example.model",
            validation_mae=1.25,
            validation_sample_count=120,
            metadata={"dataset_fingerprint": "sha256:dataset", "seed": 7},
        )


@pytest.mark.parametrize(
    "kwargs, message",
    [
        ({"payload": b""}, "payload"),
        ({"evaluation_report": b""}, "evaluation_report"),
        ({"validation_mae": float("nan")}, "validation_mae"),
        ({"validation_mae": -1.0}, "validation_mae"),
        ({"validation_mae": True}, "validation_mae"),
        ({"validation_sample_count": 0}, "validation_sample_count"),
        ({"metadata": {"invalid": float("inf")}}, "finite JSON"),
    ],
)
def test_registration_rejects_invalid_artifact_evidence(tmp_path, kwargs, message) -> None:
    registry = ModelArtifactRegistry(tmp_path / "registry.sqlite", tmp_path / "artifacts")
    values = {
        "payload": b"model",
        "evaluation_report": b"report",
        "validation_mae": 1.0,
        "validation_sample_count": 10,
        "metadata": {},
    }
    values.update(kwargs)
    with pytest.raises(ValueError, match=message):
        registry.register_artifact(
            "tenant-a",
            "model",
            "v1",
            values["payload"],
            evaluation_report=values["evaluation_report"],
            media_type="application/octet-stream",
            validation_mae=values["validation_mae"],
            validation_sample_count=values["validation_sample_count"],
            metadata=values["metadata"],
        )


def test_activation_requires_expected_version_and_supports_rollback(tmp_path) -> None:
    database = tmp_path / "registry.sqlite"
    artifact_root = tmp_path / "artifacts"
    registry = ModelArtifactRegistry(database, artifact_root)
    _register(registry, "v1")
    _register(registry, "v2")

    first = registry.activate("tenant-a", "demand-model", "v1", expected_active_version=None)
    assert first.action == "activate"
    assert first.previous_model_version is None
    assert registry.get_active("tenant-a", "demand-model").model_version == "v1"

    second = registry.activate("tenant-a", "demand-model", "v2", expected_active_version="v1")
    assert second.previous_model_version == "v1"
    assert registry.get_active("tenant-a", "demand-model").model_version == "v2"

    with pytest.raises(ValueError, match="version changed"):
        registry.rollback("tenant-a", "demand-model", "v1", expected_active_version="v1")
    rolled_back = registry.rollback("tenant-a", "demand-model", "v1", expected_active_version="v2")
    assert rolled_back.action == "rollback"
    assert rolled_back.previous_model_version == "v2"

    restarted = ModelArtifactRegistry(database, artifact_root)
    assert restarted.get_active("tenant-a", "demand-model").model_version == "v1"
    assert [event.action for event in restarted.activation_history("tenant-a", "demand-model")] == [
        "activate",
        "activate",
        "rollback",
    ]


def test_activation_is_idempotent_and_requires_registered_version(tmp_path) -> None:
    registry = ModelArtifactRegistry(tmp_path / "registry.sqlite", tmp_path / "artifacts")
    with pytest.raises(KeyError, match="artifact not found"):
        registry.activate("tenant-a", "model", "missing", expected_active_version=None)

    _register(registry, "v1")
    first = registry.activate("tenant-a", "demand-model", "v1", expected_active_version=None)
    unchanged = registry.activate("tenant-a", "demand-model", "v1", expected_active_version="v1")
    assert first.event_id is not None
    assert unchanged.event_id is None
    assert unchanged.action == "unchanged"
    assert len(registry.activation_history("tenant-a", "demand-model")) == 1


def test_artifact_bytes_are_verified_on_read(tmp_path) -> None:
    artifact_root = tmp_path / "artifacts"
    registry = ModelArtifactRegistry(tmp_path / "registry.sqlite", artifact_root)
    _register(registry, "v1")
    record = registry.get_artifact("tenant-a", "demand-model", "v1")
    path = artifact_root / record.artifact_sha256[:2] / record.artifact_sha256[2:]
    path.write_bytes(b"tampered")

    with pytest.raises(OSError, match="integrity"):
        registry.read_artifact("tenant-a", "demand-model", "v1")


def test_artifact_metadata_and_activation_history_are_immutable(tmp_path) -> None:
    database = tmp_path / "registry.sqlite"
    registry = ModelArtifactRegistry(database, tmp_path / "artifacts")
    _register(registry, "v1")
    registry.activate("tenant-a", "demand-model", "v1", expected_active_version=None)

    with closing(sqlite3.connect(database)) as connection, connection:
        with pytest.raises(sqlite3.IntegrityError, match="model artifacts are immutable"):
            connection.execute(
                "UPDATE model_artifacts SET validation_mae=0 WHERE model_id=?",
                ("demand-model",),
            )
        with pytest.raises(sqlite3.IntegrityError, match="model activation events are immutable"):
            connection.execute(
                "DELETE FROM model_activation_events WHERE model_id=?",
                ("demand-model",),
            )


def test_same_model_version_is_isolated_between_tenants(tmp_path) -> None:
    registry = ModelArtifactRegistry(tmp_path / "models.sqlite", tmp_path / "artifacts")
    tenant_a = registry.register_artifact(
        "tenant-a",
        "shared-model",
        "v1",
        b"tenant-a-bytes",
        evaluation_report=b"tenant-a-report",
        media_type="application/vnd.test.model",
        validation_mae=0.5,
        validation_sample_count=20,
    )
    tenant_b = registry.register_artifact(
        "tenant-b",
        "shared-model",
        "v1",
        b"tenant-b-bytes",
        evaluation_report=b"tenant-b-report",
        media_type="application/vnd.test.model",
        validation_mae=0.7,
        validation_sample_count=18,
    )
    assert tenant_a.artifact_sha256 != tenant_b.artifact_sha256
    assert registry.read_artifact("tenant-a", "shared-model", "v1") == b"tenant-a-bytes"
    assert registry.read_artifact("tenant-b", "shared-model", "v1") == b"tenant-b-bytes"
    registry.activate("tenant-a", "shared-model", "v1", expected_active_version=None)
    registry.activate("tenant-b", "shared-model", "v1", expected_active_version=None)
    assert registry.get_active("tenant-a", "shared-model").tenant_id == "tenant-a"
    assert registry.get_active("tenant-b", "shared-model").tenant_id == "tenant-b"


def test_cross_tenant_artifact_access_and_activation_are_denied(tmp_path) -> None:
    registry = ModelArtifactRegistry(tmp_path / "models.sqlite", tmp_path / "artifacts")
    _register(registry, "v1", tenant_id="tenant-a")

    with pytest.raises(KeyError, match="not found"):
        registry.get_artifact("tenant-b", "demand-model", "v1")
    assert registry.list_artifacts("tenant-b", "demand-model") == ()
    with pytest.raises(KeyError, match="not found"):
        registry.read_artifact("tenant-b", "demand-model", "v1")
    with pytest.raises(KeyError, match="not found"):
        registry.read_evaluation_report("tenant-b", "demand-model", "v1")
    with pytest.raises(KeyError, match="not found"):
        registry.activate("tenant-b", "demand-model", "v1", expected_active_version=None)
    with pytest.raises(KeyError, match="not found"):
        registry.rollback("tenant-b", "demand-model", "v1", expected_active_version="v1")
    assert registry.activation_history("tenant-b", "demand-model") == ()


def test_legacy_registry_migration_requires_explicit_tenant_and_preserves_backup(tmp_path) -> None:
    database = tmp_path / "legacy.sqlite"
    with sqlite3.connect(database) as connection:
        connection.executescript(
            """
            CREATE TABLE model_artifacts (
                model_id TEXT NOT NULL, model_version TEXT NOT NULL,
                artifact_sha256 TEXT NOT NULL, evaluation_sha256 TEXT NOT NULL,
                media_type TEXT NOT NULL, validation_mae REAL NOT NULL,
                validation_sample_count INTEGER NOT NULL, created_at TEXT NOT NULL,
                metadata_json TEXT NOT NULL, PRIMARY KEY(model_id, model_version)
            );
            CREATE TABLE active_models (
                model_id TEXT PRIMARY KEY, model_version TEXT NOT NULL, updated_at TEXT NOT NULL,
                FOREIGN KEY(model_id, model_version)
                  REFERENCES model_artifacts(model_id, model_version)
            );
            CREATE TABLE model_activation_events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT, model_id TEXT NOT NULL,
                action TEXT NOT NULL, previous_model_version TEXT,
                active_model_version TEXT NOT NULL, activated_at TEXT NOT NULL,
                FOREIGN KEY(model_id, active_model_version)
                  REFERENCES model_artifacts(model_id, model_version)
            );
            INSERT INTO model_artifacts VALUES (
                'legacy-model', 'v1', 'artifact-hash', 'evaluation-hash',
                'application/test', 0.4, 10, '2026-01-01T00:00:00+00:00', '{}'
            );
            INSERT INTO active_models VALUES (
                'legacy-model', 'v1', '2026-01-01T00:00:00+00:00'
            );
            INSERT INTO model_activation_events (
                model_id, action, previous_model_version, active_model_version, activated_at
            ) VALUES (
                'legacy-model', 'activate', NULL, 'v1', '2026-01-01T00:00:00+00:00'
            );
            """
        )

    with pytest.raises(ValueError, match="legacy_tenant_id"):
        ModelArtifactRegistry(database, tmp_path / "artifacts")

    registry = ModelArtifactRegistry(database, tmp_path / "artifacts", legacy_tenant_id="tenant-a")
    assert registry.get_active("tenant-a", "legacy-model").model_version == "v1"
    assert registry.get_artifact("tenant-a", "legacy-model", "v1").tenant_id == "tenant-a"
    assert registry.activation_history("tenant-a", "legacy-model")[0].action == "activate"
    with sqlite3.connect(database) as connection:
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
    assert "model_artifacts_legacy_v1" in tables
    assert "active_models_legacy_v1" in tables
    assert "model_activation_events_legacy_v1" in tables
