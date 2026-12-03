from datetime import UTC, datetime, timedelta

import pytest

from demand_forecast_kit.lifecycle import (
    ModelLifecycle,
    TrainingBudgetExceededError,
    TrainingContext,
    TrainingResult,
)
from demand_forecast_kit.model_registry import ModelArtifactRegistry
from demand_forecast_kit.operations import OperationalStore


def _store_with_warehouse(tmp_path) -> OperationalStore:
    store = OperationalStore(tmp_path / "lifecycle.sqlite")
    store.create_warehouse("tenant-a", "WH-1", "Main", "main")
    return store


def test_lifecycle_validation_and_healthy_assessment(tmp_path) -> None:
    store = _store_with_warehouse(tmp_path)
    lifecycle = ModelLifecycle(store)
    with pytest.raises(ValueError, match="model_id"):
        lifecycle.register_trainer(
            " ",
            lambda _request, _history, _context: TrainingResult("v2", 1, 1),
        )
    store.set_model_baseline(
        "tenant-a",
        warehouse_id="WH-1",
        sku_id="SKU-1",
        model_id="model-a",
        model_version="v1",
        baseline_mae=1,
        sample_count=20,
    )
    origin = datetime(2026, 1, 1, tzinfo=UTC)
    store.record_outcome(
        "tenant-a",
        warehouse_id="WH-1",
        sku_id="SKU-1",
        model_id="model-a",
        model_version="v1",
        forecast_origin=origin,
        target_at=origin + timedelta(days=1),
        predicted=10.5,
        actual=10,
    )
    health = lifecycle.assess(
        "tenant-a",
        warehouse_id="WH-1",
        sku_id="SKU-1",
        model_id="model-a",
        model_version="v1",
        min_samples=1,
    )
    assert health["status"] == "healthy"
    assert "retraining_request" not in health


def test_lifecycle_retraining_missing_request_and_empty_history(tmp_path) -> None:
    store = _store_with_warehouse(tmp_path)
    lifecycle = ModelLifecycle(store)
    with pytest.raises(KeyError, match="not found"):
        lifecycle.process_retraining_request("tenant-a", "missing")
    request = store.queue_retraining(
        "tenant-a",
        warehouse_id="WH-1",
        sku_id="SKU-1",
        model_id="model-a",
        model_version="v1",
        reason="drift",
    )
    lifecycle.register_trainer(
        "model-a",
        lambda _request, history, context: (
            context.checkpoint(),
            TrainingResult("v2", 1, len(history)),
        )[1],
        supports_context=True,
    )
    with pytest.raises(ValueError, match="without demand history"):
        lifecycle.process_retraining_request("tenant-a", request["request_id"])
    assert store.list_retraining_requests("tenant-a")[0]["status"] == "failed"


@pytest.mark.parametrize(
    "training_result, message",
    [
        (TrainingResult("", 1, 5), "blank model version"),
        (TrainingResult("v1", 1, 5), "new model version"),
        (TrainingResult("v2", 1, 0), "validation sample"),
        (TrainingResult("v2", float("nan"), 5), "baseline_mae"),
    ],
)
def test_lifecycle_retraining_rejects_invalid_trainer_results(
    tmp_path, training_result: TrainingResult, message: str
) -> None:
    store = _store_with_warehouse(tmp_path)
    start = datetime(2026, 2, 1, tzinfo=UTC)
    for index in range(5):
        store.record_demand(
            "tenant-a",
            "WH-1",
            "SKU-1",
            float(index),
            observed_at=start + timedelta(days=index),
        )
    request = store.queue_retraining(
        "tenant-a",
        warehouse_id="WH-1",
        sku_id="SKU-1",
        model_id="model-a",
        model_version="v1",
        reason="drift",
    )
    lifecycle = ModelLifecycle(store)
    lifecycle.register_trainer(
        "model-a", lambda _request, _history, _context: training_result, supports_context=True
    )
    with pytest.raises(ValueError, match=message):
        lifecycle.process_retraining_request("tenant-a", request["request_id"])
    assert store.list_retraining_requests("tenant-a")[0]["status"] == "failed"


def test_lifecycle_marks_trainer_exceptions_as_failed(tmp_path) -> None:
    store = _store_with_warehouse(tmp_path)
    start = datetime(2026, 3, 1, tzinfo=UTC)
    store.record_demand("tenant-a", "WH-1", "SKU-1", 3, observed_at=start)
    request = store.queue_retraining(
        "tenant-a",
        warehouse_id="WH-1",
        sku_id="SKU-1",
        model_id="model-a",
        model_version="v1",
        reason="drift",
    )

    def fail(_request, _history, context):
        context.checkpoint()
        raise RuntimeError("trainer failed")

    lifecycle = ModelLifecycle(store)
    lifecycle.register_trainer("model-a", fail, supports_context=True)
    with pytest.raises(RuntimeError, match="trainer failed"):
        lifecycle.process_retraining_request("tenant-a", request["request_id"])
    assert store.list_retraining_requests("tenant-a")[0]["status"] == "failed"


def test_queued_retraining_cancellation_is_tenant_scoped_and_requeueable(tmp_path) -> None:
    store = _store_with_warehouse(tmp_path)
    request = store.queue_retraining(
        "tenant-a",
        warehouse_id="WH-1",
        sku_id="SKU-1",
        model_id="model-a",
        model_version="v1",
        reason="drift",
    )
    cancelled = store.cancel_retraining("tenant-a", request["request_id"])
    assert cancelled["status"] == "cancelled"
    assert store.list_retraining_requests("tenant-a")[0]["status"] == "cancelled"
    with pytest.raises(KeyError, match="not found"):
        store.cancel_retraining("tenant-b", request["request_id"])

    replacement = store.queue_retraining(
        "tenant-a",
        warehouse_id="WH-1",
        sku_id="SKU-1",
        model_id="model-a",
        model_version="v1",
        reason="new-drift",
    )
    assert replacement["request_id"] != request["request_id"]


def test_claimed_retraining_cancellation_prevents_baseline_persistence(tmp_path) -> None:
    store = _store_with_warehouse(tmp_path)
    request = store.queue_retraining(
        "tenant-a",
        warehouse_id="WH-1",
        sku_id="SKU-1",
        model_id="model-a",
        model_version="v1",
        reason="drift",
    )
    claim = store.claim_retraining("tenant-a", request["request_id"])
    assert (
        store.cancel_retraining("tenant-a", request["request_id"])["status"] == "cancel_requested"
    )
    assert store.retraining_cancellation_requested(
        "tenant-a", request["request_id"], claim["claim_token"]
    )
    finished = store.finish_retraining(
        "tenant-a",
        request["request_id"],
        success=False,
        claim_token=claim["claim_token"],
        error="cancelled at trainer checkpoint",
    )
    assert finished["status"] == "cancelled"
    assert store.list_retraining_requests("tenant-a")[0]["status"] == "cancelled"
    assert (
        store.model_health(
            "tenant-a",
            warehouse_id="WH-1",
            sku_id="SKU-1",
            model_id="model-a",
            model_version="v2",
        )["status"]
        == "baseline_missing"
    )


def test_finalization_is_the_atomic_cancellation_boundary(tmp_path) -> None:
    store = _store_with_warehouse(tmp_path)
    request = store.queue_retraining(
        "tenant-a",
        warehouse_id="WH-1",
        sku_id="SKU-1",
        model_id="model-a",
        model_version="v1",
        reason="drift",
    )
    claim = store.claim_retraining("tenant-a", request["request_id"])
    assert store.begin_retraining_finalization(
        "tenant-a", request["request_id"], claim_token=claim["claim_token"]
    )
    assert store.cancel_retraining("tenant-a", request["request_id"])["status"] == "too_late"
    finished = store.finish_retraining(
        "tenant-a",
        request["request_id"],
        success=True,
        claim_token=claim["claim_token"],
        baseline={
            "warehouse_id": "WH-1",
            "sku_id": "SKU-1",
            "model_id": "model-a",
            "model_version": "v2",
            "baseline_mae": 0.5,
            "sample_count": 20,
        },
    )
    assert finished["status"] == "completed"
    assert (
        store.model_health(
            "tenant-a",
            warehouse_id="WH-1",
            sku_id="SKU-1",
            model_id="model-a",
            model_version="v2",
            min_samples=1,
        )["baseline_mae"]
        == 0.5
    )


def test_pending_cancellation_wins_before_finalization(tmp_path) -> None:
    store = _store_with_warehouse(tmp_path)
    request = store.queue_retraining(
        "tenant-a",
        warehouse_id="WH-1",
        sku_id="SKU-1",
        model_id="model-a",
        model_version="v1",
        reason="drift",
    )
    claim = store.claim_retraining("tenant-a", request["request_id"])
    store.cancel_retraining("tenant-a", request["request_id"])
    assert not store.begin_retraining_finalization(
        "tenant-a", request["request_id"], claim_token=claim["claim_token"]
    )
    assert store.list_retraining_requests("tenant-a")[0]["status"] == "cancelled"


def test_retraining_history_limit_is_enforced_before_trainer_runs(tmp_path) -> None:
    store = _store_with_warehouse(tmp_path)
    start = datetime(2026, 4, 1, tzinfo=UTC)
    for index in range(3):
        store.record_demand(
            "tenant-a", "WH-1", "SKU-1", float(index), observed_at=start + timedelta(days=index)
        )
    request = store.queue_retraining(
        "tenant-a",
        warehouse_id="WH-1",
        sku_id="SKU-1",
        model_id="model-a",
        model_version="v1",
        reason="drift",
    )
    called = False

    def trainer(_request, _history, context):
        nonlocal called
        called = True
        context.checkpoint()
        return TrainingResult("v2", 0.5, 1)

    lifecycle = ModelLifecycle(store, resource_limits={"max_history_rows": 2})
    lifecycle.register_trainer("model-a", trainer, supports_context=True)
    with pytest.raises(TrainingBudgetExceededError, match="history-row"):
        lifecycle.process_retraining_request("tenant-a", request["request_id"])
    assert not called
    assert store.list_retraining_requests("tenant-a")[0]["status"] == "failed"


def test_cancellation_during_training_prevents_candidate_registration(tmp_path) -> None:
    store = _store_with_warehouse(tmp_path)
    start = datetime(2026, 5, 1, tzinfo=UTC)
    for index in range(40):
        store.record_demand(
            "tenant-a", "WH-1", "SKU-1", float(index % 7), observed_at=start + timedelta(days=index)
        )
    registry = ModelArtifactRegistry(tmp_path / "models.sqlite", tmp_path / "model-artifacts")
    request = store.queue_retraining(
        "tenant-a",
        warehouse_id="WH-1",
        sku_id="SKU-1",
        model_id="model-a",
        model_version="v1",
        reason="drift",
    )

    def trainer(_request, history, context):
        store.cancel_retraining("tenant-a", request["request_id"])
        context.checkpoint()
        return TrainingResult("v2", 0.5, len(history))

    lifecycle = ModelLifecycle(store, artifact_registry=registry)
    lifecycle.register_trainer("model-a", trainer, supports_context=True)
    result = lifecycle.process_retraining_request("tenant-a", request["request_id"])
    assert result["status"] == "cancelled"
    assert registry.list_artifacts("tenant-a", "model-a") == ()
    assert store.list_retraining_requests("tenant-a")[0]["status"] == "cancelled"


def test_legacy_trainer_without_context_is_not_executed(tmp_path) -> None:
    store = _store_with_warehouse(tmp_path)
    request = store.queue_retraining(
        "tenant-a",
        warehouse_id="WH-1",
        sku_id="SKU-1",
        model_id="model-a",
        model_version="v1",
        reason="drift",
    )
    lifecycle = ModelLifecycle(store)
    lifecycle.register_trainer(
        "model-a",
        lambda _request, _history, _context: TrainingResult("v2", 1, 1),
    )
    result = lifecycle.process_retraining_request("tenant-a", request["request_id"])
    assert result["status"] == "trainer_context_unsupported"
    assert store.list_retraining_requests("tenant-a")[0]["status"] == "queued"


def test_hard_memory_budget_fails_closed_without_enforceable_cgroup(monkeypatch) -> None:
    from demand_forecast_kit import lifecycle as lifecycle_module

    monkeypatch.setattr(lifecycle_module, "_cgroup_memory", lambda: None)
    with pytest.raises(ValueError, match="hard memory budget cannot be enforced"):
        TrainingContext(
            cancellation_check=lambda: False,
            max_wall_seconds=1.0,
            max_cpu_seconds=1.0,
            max_memory_bytes=16 * 1024 * 1024,
        )


def test_stale_claim_recovery_cancels_pending_request(tmp_path) -> None:
    store = _store_with_warehouse(tmp_path)
    request = store.queue_retraining(
        "tenant-a",
        warehouse_id="WH-1",
        sku_id="SKU-1",
        model_id="model-a",
        model_version="v1",
        reason="drift",
    )
    claim = store.claim_retraining("tenant-a", request["request_id"])
    store.cancel_retraining("tenant-a", request["request_id"])
    recovered = store.recover_stale_retraining(
        "tenant-a",
        stale_after_seconds=1,
        now=datetime.now(UTC) + timedelta(days=1),
    )
    assert recovered == 1
    assert store.list_retraining_requests("tenant-a")[0]["status"] == "cancelled"
    with pytest.raises(ValueError, match="stale"):
        store.finish_retraining(
            "tenant-a",
            request["request_id"],
            success=False,
            claim_token=claim["claim_token"],
        )


def test_stale_finalization_requeues_idempotently(tmp_path) -> None:
    store = _store_with_warehouse(tmp_path)
    request = store.queue_retraining(
        "tenant-a",
        warehouse_id="WH-1",
        sku_id="SKU-1",
        model_id="model-a",
        model_version="v1",
        reason="drift",
    )
    first_claim = store.claim_retraining("tenant-a", request["request_id"])
    assert store.begin_retraining_finalization(
        "tenant-a", request["request_id"], claim_token=first_claim["claim_token"]
    )
    assert (
        store.recover_stale_retraining(
            "tenant-a",
            stale_after_seconds=1,
            now=datetime.now(UTC) + timedelta(days=1),
        )
        == 1
    )
    second_claim = store.claim_retraining("tenant-a", request["request_id"])
    assert second_claim["claim_token"] != first_claim["claim_token"]
    assert store.begin_retraining_finalization(
        "tenant-a", request["request_id"], claim_token=second_claim["claim_token"]
    )
    finished = store.finish_retraining(
        "tenant-a",
        request["request_id"],
        success=True,
        claim_token=second_claim["claim_token"],
    )
    assert finished["status"] == "completed"
