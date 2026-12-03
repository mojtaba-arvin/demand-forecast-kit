from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

from demand_forecast_kit.model_registry import ModelArtifactRegistry
from demand_forecast_kit.operations import OperationalStore
from demand_forecast_kit.operations_worker import OperationalWorker
from demand_forecast_kit.run_service import RunService


def test_worker_trains_and_registers_tenant_scoped_candidate_without_activation(tmp_path) -> None:
    service = RunService(tmp_path / "state")
    store = OperationalStore(service.state_dir / "operations.sqlite")
    registry = ModelArtifactRegistry(
        service.state_dir / "models.sqlite",
        service.state_dir / "model-artifacts",
    )
    store.create_warehouse("tenant-a", "WH-1", "Main", "main")
    start = datetime(2026, 1, 1, tzinfo=UTC)
    for index in range(70):
        value = float((index % 7) + (index // 28))
        store.record_demand(
            "tenant-a",
            "WH-1",
            "SKU-1",
            value,
            observed_at=start + timedelta(days=index),
        )
    request = store.queue_retraining(
        "tenant-a",
        warehouse_id="WH-1",
        sku_id="SKU-1",
        model_id="seasonal-naive",
        model_version="0.1.0",
        reason="rolling_mae_degradation",
    )

    worker = OperationalWorker(service, store, model_artifact_registry=registry)
    report = worker.run_once("tenant-a")

    assert report["failed"] == []
    result = report["retraining"][0]
    assert result["status"] == "completed"
    assert result["request_id"] == request["request_id"]
    assert result["candidate_artifact_registered"] is True
    assert result["activated"] is False
    assert store.list_retraining_requests("tenant-a")[0]["status"] == "completed"

    record = registry.get_artifact("tenant-a", "seasonal-naive", result["new_model_version"])
    assert record.validation_sample_count == 14
    assert record.validation_mae == result["baseline_mae"]
    assert registry.get_active("tenant-a", "seasonal-naive") is None
    evaluation = json.loads(
        registry.read_evaluation_report("tenant-a", "seasonal-naive", record.model_version)
    )
    assert evaluation["holdout_used_for_selection"] is False
    assert evaluation["holdout_sample_count"] == 14
    assert evaluation["dataset_fingerprint"] == record.metadata["dataset_fingerprint"]
    assert evaluation["training_cutoff"] == record.metadata["training_cutoff"]
    assert evaluation["training_observation_count"] == 70
    assert evaluation["history_limit"] == 2048
    assert record.metadata["history_limit"] == 2048
    assert evaluation["resource_usage"]["wall_seconds"] >= 0
    assert evaluation["resource_usage"]["process_cpu_seconds"] >= 0


def test_activated_candidate_loads_only_matching_immutable_artifact(tmp_path) -> None:
    service = RunService(tmp_path / "state")
    store = OperationalStore(service.state_dir / "operations.sqlite")
    registry = ModelArtifactRegistry(
        service.state_dir / "models.sqlite",
        service.state_dir / "model-artifacts",
    )
    store.create_warehouse("tenant-a", "WH-1", "Main", "main")
    start = datetime(2026, 2, 1, tzinfo=UTC)
    for index in range(70):
        store.record_demand(
            "tenant-a",
            "WH-1",
            "SKU-1",
            float(index % 7),
            observed_at=start + timedelta(days=index),
        )
    store.queue_retraining(
        "tenant-a",
        warehouse_id="WH-1",
        sku_id="SKU-1",
        model_id="seasonal-naive",
        model_version="0.1.0",
        reason="test",
    )
    worker = OperationalWorker(service, store, model_artifact_registry=registry)
    result = worker.run_once("tenant-a")["retraining"][0]
    version = result["new_model_version"]
    registry.activate("tenant-a", "seasonal-naive", version, expected_active_version=None)
    record = registry.get_active("tenant-a", "seasonal-naive")
    assert record is not None

    payload = registry.read_artifact("tenant-a", "seasonal-naive", version)
    adapter = worker._load_trained_seasonal_naive(payload, record)
    assert adapter.model_id == "seasonal-naive"
    assert adapter.model_version == version
    assert (
        adapter.predict(
            "SKU-1",
            [float(index % 7) for index in range(21)],
            horizon=3,
            quantile_levels=(0.5,),
            seed=0,
        ).horizon
        == 3
    )
