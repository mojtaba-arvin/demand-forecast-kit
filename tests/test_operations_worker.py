import sqlite3
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from demand_forecast_kit.operations import OperationalStore
from demand_forecast_kit.operations_worker import OperationalWorker
from demand_forecast_kit.run_service import RunService


def test_worker_executes_scheduled_forecast_and_persists_run(tmp_path) -> None:
    service = RunService(tmp_path / "state")
    store = OperationalStore(service.state_dir / "operations.sqlite")
    store.create_warehouse("tenant-a", "WH-1", "Main", "main")
    start = datetime.now(UTC) - timedelta(days=21)
    for index in range(21):
        store.record_demand(
            "tenant-a",
            "WH-1",
            "SKU-1",
            float(index % 7),
            observed_at=start + timedelta(days=index),
        )
    store.create_schedule(
        "tenant-a",
        job_type="forecast_refresh",
        payload={"warehouse_id": "WH-1", "sku_id": "SKU-1", "horizon": 3},
        interval_seconds=300,
        first_run_at=datetime.now(UTC) - timedelta(seconds=1),
    )

    report = OperationalWorker(service, store).run_once("tenant-a")

    assert report["claimed"] == 1
    assert report["failed"] == []
    assert report["completed"][0]["result"]["forecast"]["horizon"] == 3
    run_id = report["completed"][0]["result"]["run"]["run_id"]
    assert service.registry.get_run(run_id).status == "completed"


def test_worker_executes_replenishment_and_records_immutable_decision(tmp_path) -> None:
    service = RunService(tmp_path / "state")
    store = OperationalStore(service.state_dir / "operations.sqlite")
    store.create_warehouse("tenant-a", "WH-1", "Main", "main")
    store.record_inventory("tenant-a", "WH-1", "SKU-1", 10, reserved=2)
    store.create_schedule(
        "tenant-a",
        job_type="replenishment_review",
        payload={
            "warehouse_id": "WH-1",
            "sku_id": "SKU-1",
            "lead_time_demand_quantiles": {"0.1": 10, "0.5": 20, "0.9": 40},
            "underage_cost": 9,
            "overage_cost": 1,
            "pack_size": 6,
        },
        interval_seconds=300,
        first_run_at=datetime.now(UTC) - timedelta(seconds=1),
    )

    report = OperationalWorker(service, store).run_once("tenant-a")

    assert report["failed"] == []
    result = report["completed"][0]["result"]
    assert result["decision"]["decision_key"]
    run = service.registry.get_run(result["run"]["run_id"])
    decisions = service.registry.list_inventory_decisions(run.run_id)
    assert len(decisions) == 1
    assert decisions[0].decision["quantity"] == 36


def test_worker_releases_failed_job_for_retry(tmp_path) -> None:
    service = RunService(tmp_path / "state")
    store = OperationalStore(service.state_dir / "operations.sqlite")
    store.create_warehouse("tenant-a", "WH-1", "Main", "main")
    job = store.create_schedule(
        "tenant-a",
        job_type="forecast_refresh",
        payload={"warehouse_id": "WH-1", "sku_id": "missing"},
        interval_seconds=300,
        first_run_at=datetime.now(UTC) - timedelta(seconds=1),
    )

    report = OperationalWorker(service, store).run_once("tenant-a")

    assert report["claimed"] == 1
    assert len(report["failed"]) == 1
    schedule = store.list_schedules("tenant-a")[0]
    assert schedule["job_id"] == job["job_id"]
    assert schedule["lease_until"] is None


def test_worker_runs_policy_review_from_realized_outcomes(tmp_path) -> None:
    service = RunService(tmp_path / "state")
    store = OperationalStore(service.state_dir / "operations.sqlite")
    store.create_warehouse("tenant-a", "WH-1", "Main", "main")
    for index in range(5):
        store.record_policy_outcome(
            "tenant-a",
            warehouse_id="WH-1",
            sku_id="SKU-1",
            policy_id="validated-policy",
            decision_key=f"decision-{index}",
            inventory_position=0,
            ordered_quantity=10,
            realized_demand=8,
            holding_cost_per_unit=1,
            shortage_cost_per_unit=10,
        )
    store.create_schedule(
        "tenant-a",
        job_type="policy_review",
        payload={"warehouse_id": "WH-1", "sku_id": "SKU-1", "min_samples": 5},
        interval_seconds=300,
        first_run_at=datetime.now(UTC) - timedelta(seconds=1),
    )
    report = OperationalWorker(service, store).run_once("tenant-a")
    assert report["failed"] == []
    assert report["completed"][0]["result"]["selected"]["policy_id"] == "validated-policy"


def test_worker_runs_registered_model_retraining_plugin(tmp_path) -> None:
    from demand_forecast_kit.lifecycle import TrainingResult

    service = RunService(tmp_path / "state")
    store = OperationalStore(service.state_dir / "operations.sqlite")
    store.create_warehouse("tenant-a", "WH-1", "Main", "main")
    start = datetime(2026, 2, 1, tzinfo=UTC)
    for index in range(20):
        store.record_demand(
            "tenant-a",
            "WH-1",
            "SKU-1",
            float(index % 4),
            observed_at=start + timedelta(days=index),
        )
    store.queue_retraining(
        "tenant-a",
        warehouse_id="WH-1",
        sku_id="SKU-1",
        model_id="model-a",
        model_version="v1",
        reason="drift",
    )
    worker = OperationalWorker(service, store)
    worker.register_trainer(
        "model-a",
        lambda _request, history, context: (
            context.checkpoint(),
            TrainingResult("v2", 0.5, len(history)),
        )[1],
        supports_context=True,
    )

    report = worker.run_once("tenant-a")

    assert report["retraining"][0]["status"] == "completed"
    assert report["retraining"][0]["new_model_version"] == "v2"


def test_worker_automatically_routes_to_best_registered_model(tmp_path) -> None:
    from demand_forecast_kit.contracts import QuantileForecast

    class CandidateAdapter:
        model_id = "candidate-model"
        model_version = "v1"

        def predict(
            self, series_id, history, *, horizon, quantile_levels, seed
        ) -> QuantileForecast:
            values = tuple(5.0 for _ in range(horizon))
            return QuantileForecast(
                series_id=series_id,
                quantiles={float(level): values for level in quantile_levels},
            )

    service = RunService(tmp_path / "state")
    store = OperationalStore(service.state_dir / "operations.sqlite")
    store.create_warehouse("tenant-a", "WH-1", "Main", "main")
    start = datetime(2026, 3, 1, tzinfo=UTC)
    for index in range(21):
        store.record_demand(
            "tenant-a",
            "WH-1",
            "SKU-1",
            float(index % 7),
            observed_at=start + timedelta(days=index),
        )
    for index in range(5):
        store.record_outcome(
            "tenant-a",
            warehouse_id="WH-1",
            sku_id="SKU-1",
            model_id="candidate-model",
            model_version="v1",
            forecast_origin=start + timedelta(days=index),
            target_at=start + timedelta(days=index + 1),
            predicted=10.5,
            actual=10,
        )
    store.create_schedule(
        "tenant-a",
        job_type="forecast_refresh",
        payload={"warehouse_id": "WH-1", "sku_id": "SKU-1", "horizon": 2},
        interval_seconds=300,
        first_run_at=datetime.now(UTC) - timedelta(seconds=1),
    )
    worker = OperationalWorker(service, store)
    worker.register_adapter(CandidateAdapter())

    report = worker.run_once("tenant-a")

    forecast = report["completed"][0]["result"]["forecast"]
    assert forecast["model_id"] == "candidate-model"
    assert forecast["model_selection"]["used_fallback"] is False


def test_worker_routes_to_exact_selected_model_version_when_multiple_are_registered(
    tmp_path,
) -> None:
    from demand_forecast_kit.contracts import QuantileForecast

    class VersionedAdapter:
        model_id = "shared-model"

        def __init__(self, model_version: str, value: float) -> None:
            self.model_version = model_version
            self.value = value

        def predict(
            self, series_id, history, *, horizon, quantile_levels, seed
        ) -> QuantileForecast:
            values = tuple(self.value for _ in range(horizon))
            return QuantileForecast(
                series_id=series_id,
                quantiles={float(level): values for level in quantile_levels},
            )

    service = RunService(tmp_path / "state")
    store = OperationalStore(service.state_dir / "operations.sqlite")
    store.create_warehouse("tenant-a", "WH-1", "Main", "main")
    start = datetime(2026, 4, 1, tzinfo=UTC)
    for index in range(21):
        store.record_demand(
            "tenant-a",
            "WH-1",
            "SKU-1",
            float(index % 7),
            observed_at=start + timedelta(days=index),
        )
    for index in range(5):
        for version, predicted in (("v1", 10.0), ("v2", 15.0)):
            store.record_outcome(
                "tenant-a",
                warehouse_id="WH-1",
                sku_id="SKU-1",
                model_id="shared-model",
                model_version=version,
                forecast_origin=start + timedelta(days=index),
                target_at=start + timedelta(days=index + 1),
                predicted=predicted,
                actual=10.0,
            )
    store.create_schedule(
        "tenant-a",
        job_type="forecast_refresh",
        payload={"warehouse_id": "WH-1", "sku_id": "SKU-1", "horizon": 2},
        interval_seconds=300,
        first_run_at=datetime.now(UTC) - timedelta(seconds=1),
    )
    worker = OperationalWorker(service, store)
    worker.register_adapter(VersionedAdapter("v1", 1.0))
    worker.register_adapter(VersionedAdapter("v2", 2.0))

    report = worker.run_once("tenant-a")

    forecast = report["completed"][0]["result"]["forecast"]
    assert forecast["model_id"] == "shared-model"
    assert forecast["model_version"] == "v1"
    assert forecast["quantiles"]["0.5"] == [1.0, 1.0]


def test_worker_loads_only_explicitly_activated_model_artifact(tmp_path) -> None:
    from demand_forecast_kit.contracts import QuantileForecast
    from demand_forecast_kit.model_registry import ModelArtifactRegistry

    class LoadedAdapter:
        model_id = "artifact-model"
        model_version = "v1"

        def predict(
            self, series_id, history, *, horizon, quantile_levels, seed
        ) -> QuantileForecast:
            values = tuple(42.0 for _ in range(horizon))
            return QuantileForecast(
                series_id=series_id,
                quantiles={float(level): values for level in quantile_levels},
            )

    service = RunService(tmp_path / "state")
    store = OperationalStore(service.state_dir / "operations.sqlite")
    store.create_warehouse("tenant-a", "WH-1", "Main", "main")
    start = datetime(2026, 5, 1, tzinfo=UTC)
    for index in range(21):
        store.record_demand(
            "tenant-a",
            "WH-1",
            "SKU-1",
            float(index % 7),
            observed_at=start + timedelta(days=index),
        )
    for index in range(5):
        store.record_outcome(
            "tenant-a",
            warehouse_id="WH-1",
            sku_id="SKU-1",
            model_id="artifact-model",
            model_version="v1",
            forecast_origin=start + timedelta(days=index),
            target_at=start + timedelta(days=index + 1),
            predicted=10.5,
            actual=10.0,
        )
    store.create_schedule(
        "tenant-a",
        job_type="forecast_refresh",
        payload={"warehouse_id": "WH-1", "sku_id": "SKU-1", "horizon": 2},
        interval_seconds=300,
        first_run_at=datetime.now(UTC) - timedelta(seconds=1),
    )
    artifacts = ModelArtifactRegistry(
        service.state_dir / "models.sqlite", service.state_dir / "model-artifacts"
    )
    artifacts.register_artifact(
        "tenant-a",
        "artifact-model",
        "v1",
        b"reviewed-model-bytes",
        evaluation_report=b'{"wql":0.1}',
        media_type="application/vnd.test.forecast",
        validation_mae=0.5,
        validation_sample_count=100,
    )
    artifacts.activate("tenant-a", "artifact-model", "v1", expected_active_version=None)
    worker = OperationalWorker(service, store, model_artifact_registry=artifacts)
    loads: list[bytes] = []

    def loader(payload, record):
        assert record.model_id == "artifact-model"
        loads.append(payload)
        return LoadedAdapter()

    worker.register_artifact_loader("application/vnd.test.forecast", loader)
    report = worker.run_once("tenant-a")

    forecast = report["completed"][0]["result"]["forecast"]
    assert report["failed"] == []
    assert forecast["model_id"] == "artifact-model"
    assert forecast["model_version"] == "v1"
    assert forecast["quantiles"]["0.5"] == [42.0, 42.0]
    assert forecast["model_selection"]["active_artifact_version"] == "v1"
    assert forecast["model_selection"]["adapter_fallback"] is False
    assert loads == [b"reviewed-model-bytes"]


def test_worker_falls_back_when_selected_artifact_is_not_active(tmp_path) -> None:
    from demand_forecast_kit.contracts import QuantileForecast
    from demand_forecast_kit.model_registry import ModelArtifactRegistry

    class CandidateAdapter:
        model_id = "inactive-model"
        model_version = "v1"

        def predict(
            self, series_id, history, *, horizon, quantile_levels, seed
        ) -> QuantileForecast:
            values = tuple(99.0 for _ in range(horizon))
            return QuantileForecast(
                series_id=series_id,
                quantiles={float(level): values for level in quantile_levels},
            )

    service = RunService(tmp_path / "state")
    store = OperationalStore(service.state_dir / "operations.sqlite")
    store.create_warehouse("tenant-a", "WH-1", "Main", "main")
    start = datetime(2026, 6, 1, tzinfo=UTC)
    for index in range(21):
        store.record_demand(
            "tenant-a",
            "WH-1",
            "SKU-1",
            float(index % 7),
            observed_at=start + timedelta(days=index),
        )
    for index in range(5):
        store.record_outcome(
            "tenant-a",
            warehouse_id="WH-1",
            sku_id="SKU-1",
            model_id="inactive-model",
            model_version="v1",
            forecast_origin=start + timedelta(days=index),
            target_at=start + timedelta(days=index + 1),
            predicted=10.5,
            actual=10.0,
        )
    store.create_schedule(
        "tenant-a",
        job_type="forecast_refresh",
        payload={"warehouse_id": "WH-1", "sku_id": "SKU-1", "horizon": 2},
        interval_seconds=300,
        first_run_at=datetime.now(UTC) - timedelta(seconds=1),
    )
    artifacts = ModelArtifactRegistry(
        service.state_dir / "models.sqlite", service.state_dir / "model-artifacts"
    )
    artifacts.register_artifact(
        "tenant-a",
        "inactive-model",
        "v1",
        b"candidate-bytes",
        evaluation_report=b'{"wql":0.1}',
        media_type="application/vnd.test.forecast",
        validation_mae=0.5,
        validation_sample_count=100,
    )
    worker = OperationalWorker(service, store, model_artifact_registry=artifacts)
    worker.register_adapter(CandidateAdapter())
    worker.register_artifact_loader(
        "application/vnd.test.forecast", lambda _payload, _record: CandidateAdapter()
    )

    report = worker.run_once("tenant-a")

    forecast = report["completed"][0]["result"]["forecast"]
    assert report["failed"] == []
    assert forecast["model_id"] == "seasonal-naive"
    assert forecast["model_selection"]["adapter_fallback"] is True
    assert forecast["model_selection"]["adapter_fallback_reason"] == "no_active_model_artifact"


def test_worker_heartbeat_is_tenant_scoped_and_stops_cleanly(tmp_path) -> None:
    service = RunService(tmp_path / "state")
    store = OperationalStore(service.state_dir / "operations.sqlite")
    worker = OperationalWorker(service, store)

    worker.heartbeat("tenant-a")
    active = store.list_worker_heartbeats("tenant-a")
    assert len(active) == 1
    assert active[0]["status"] == "running"
    assert active[0]["healthy"] is True
    assert store.list_worker_heartbeats("tenant-b") == []

    assert worker.stop("tenant-a") is True
    stopped = store.list_worker_heartbeats("tenant-a")
    assert stopped[0]["status"] == "stopped"
    assert stopped[0]["healthy"] is False


def test_worker_heartbeat_expires_after_process_crash(tmp_path) -> None:
    service = RunService(tmp_path / "state")
    store = OperationalStore(service.state_dir / "operations.sqlite")
    worker = OperationalWorker(service, store)
    started = datetime(2026, 11, 25, 12, 0, tzinfo=UTC)
    store.heartbeat_worker(
        "tenant-a",
        worker.worker_id,
        worker.hostname,
        1234,
        started,
        now=started,
    )

    stale = store.list_worker_heartbeats(
        "tenant-a",
        stale_after_seconds=90,
        now=started + timedelta(seconds=91),
    )
    assert stale[0]["status"] == "stale"
    assert stale[0]["healthy"] is False


def test_worker_only_claims_jobs_for_the_requested_tenant(tmp_path) -> None:
    service = RunService(tmp_path / "state")
    store = OperationalStore(service.state_dir / "operations.sqlite")
    due = datetime.now(UTC) - timedelta(seconds=1)
    store.create_warehouse("tenant-a", "WH-A", "A", "a")
    store.create_warehouse("tenant-b", "WH-B", "B", "b")
    store.create_schedule(
        "tenant-a",
        job_type="forecast_refresh",
        payload={"warehouse_id": "WH-A", "sku_id": "missing"},
        interval_seconds=300,
        first_run_at=due,
    )
    store.create_schedule(
        "tenant-b",
        job_type="forecast_refresh",
        payload={"warehouse_id": "WH-B", "sku_id": "missing"},
        interval_seconds=300,
        first_run_at=due,
    )

    report = OperationalWorker(service, store).run_once("tenant-a")

    assert report["claimed"] == 1
    assert len(store.list_schedules("tenant-b")) == 1
    assert store.list_schedules("tenant-b")[0]["lease_until"] is None


def test_worker_uses_active_versioned_policy_instead_of_schedule_costs(tmp_path) -> None:
    from demand_forecast_kit.policy_registry import ReplenishmentPolicyRegistry

    service = RunService(tmp_path / "state")
    store = OperationalStore(service.state_dir / "operations.sqlite")
    store.create_warehouse("tenant-a", "WH-1", "Main", "main")
    store.record_inventory("tenant-a", "WH-1", "SKU-1", 10, reserved=2)
    policies = ReplenishmentPolicyRegistry(service.state_dir / "policies.sqlite")
    policies.register_policy(
        "tenant-a",
        "service-level-90",
        "v2",
        {"policy_type": "newsvendor", "underage_cost": 9, "overage_cost": 1, "pack_size": 6},
    )
    policies.activate("tenant-a", "service-level-90", "v2", expected_active_version=None)
    store.create_schedule(
        "tenant-a",
        job_type="replenishment_review",
        payload={
            "warehouse_id": "WH-1",
            "sku_id": "SKU-1",
            "policy_id": "service-level-90",
            "lead_time_demand_quantiles": {"0.1": 10, "0.5": 20, "0.9": 40},
            "underage_cost": 1,
            "overage_cost": 99,
            "pack_size": 1,
        },
        interval_seconds=172800,
        first_run_at=datetime.now(UTC) - timedelta(seconds=1),
    )

    report = OperationalWorker(service, store, policy_registry=policies).run_once("tenant-a")

    assert report["failed"] == []
    stored = report["completed"][0]["result"]["decision"]
    run = service.registry.get_run(stored["run_id"])
    decisions = service.registry.list_inventory_decisions(run.run_id)
    decision = decisions[0].decision
    assert decision["quantity"] == 36
    assert decision["policy"] == "service-level-90"
    assert decision["policy_version"] == "v2"
    assert decision["policy_definition_sha256"]
    assert run.model_id == "replenishment-policy:service-level-90"
    assert run.model_version == "v2"


def test_worker_executes_periodic_review_with_versioned_supplier_terms(tmp_path) -> None:
    from demand_forecast_kit.policy_registry import ReplenishmentPolicyRegistry

    service = RunService(tmp_path / "state")
    store = OperationalStore(service.state_dir / "operations.sqlite")
    store.create_warehouse("tenant-a", "WH-1", "Main", "main")
    store.record_inventory("tenant-a", "WH-1", "SKU-1", 0)
    policies = ReplenishmentPolicyRegistry(service.state_dir / "policies.sqlite")
    policies.register_policy(
        "tenant-a",
        "periodic-policy",
        "v1",
        {
            "policy_type": "newsvendor",
            "underage_cost": 9.0,
            "overage_cost": 1.0,
            "pack_size": 6,
            "review_period_days": 2,
            "safety_stock_multiplier": 0.5,
            "supplier_constraints": {
                "supplier-a": {
                    "minimum_order_quantity": 17,
                    "pack_size": 4,
                    "evidence_reference": "contract://supplier-a/terms-v1",
                    "source_kind": "contract",
                }
            },
        },
    )
    policies.activate("tenant-a", "periodic-policy", "v1", expected_active_version=None)
    store.create_schedule(
        "tenant-a",
        job_type="replenishment_review",
        payload={
            "warehouse_id": "WH-1",
            "sku_id": "SKU-1",
            "policy_id": "periodic-policy",
            "lead_time_days": 2,
            "protection_period_demand_quantiles": {"4": {"0.1": 5, "0.5": 10, "0.9": 20}},
            "supplier_id": " supplier-a ",
        },
        interval_seconds=172800,
        first_run_at=datetime.now(UTC) - timedelta(seconds=1),
    )

    report = OperationalWorker(service, store, policy_registry=policies).run_once("tenant-a")

    assert report["failed"] == []
    result = report["completed"][0]["result"]
    stored_decisions = service.registry.list_inventory_decisions(result["run"]["run_id"])
    decision = stored_decisions[0].decision
    assert decision["quantity"] == 24
    assert decision["review_period_days"] == 2
    assert decision["protection_period_days"] == 4
    assert decision["supplier_id"] == "supplier-a"
    assert decision["supplier_constraint_evidence_reference"] == "contract://supplier-a/terms-v1"


@pytest.mark.parametrize(
    ("interval_seconds", "payload_overrides", "message"),
    [
        (300, {}, "scheduled job interval must match"),
        (172800, {"lead_time_days": None}, "positive lead_time_days"),
        (172800, {"protection_period_demand_quantiles": {}}, "missing quantiles"),
        (172800, {"supplier_id": None}, "supplier_id is required"),
        (172800, {"supplier_id": "supplier-b"}, "no constraints for supplier"),
    ],
)
def test_worker_rejects_periodic_review_schedule_and_supplier_mismatches(
    tmp_path, interval_seconds: int, payload_overrides: dict[str, Any], message: str
) -> None:
    from demand_forecast_kit.policy_registry import ReplenishmentPolicyRegistry

    service = RunService(tmp_path / "state")
    store = OperationalStore(service.state_dir / "operations.sqlite")
    store.create_warehouse("tenant-a", "WH-1", "Main", "main")
    store.record_inventory("tenant-a", "WH-1", "SKU-1", 0)
    policies = ReplenishmentPolicyRegistry(service.state_dir / "policies.sqlite")
    policies.register_policy(
        "tenant-a",
        "periodic-policy",
        "v1",
        {
            "policy_type": "newsvendor",
            "underage_cost": 9.0,
            "overage_cost": 1.0,
            "pack_size": 6,
            "review_period_days": 2,
            "safety_stock_multiplier": 0.5,
            "supplier_constraints": {
                "supplier-a": {
                    "minimum_order_quantity": 17,
                    "pack_size": 4,
                    "evidence_reference": "contract://supplier-a/terms-v1",
                    "source_kind": "contract",
                }
            },
        },
    )
    policies.activate("tenant-a", "periodic-policy", "v1", expected_active_version=None)
    payload: dict[str, Any] = {
        "warehouse_id": "WH-1",
        "sku_id": "SKU-1",
        "policy_id": "periodic-policy",
        "lead_time_days": 2,
        "protection_period_demand_quantiles": {"4": {"0.1": 5, "0.5": 10, "0.9": 20}},
        "supplier_id": "supplier-a",
    }
    payload.update(payload_overrides)
    store.create_schedule(
        "tenant-a",
        job_type="replenishment_review",
        payload=payload,
        interval_seconds=interval_seconds,
        first_run_at=datetime.now(UTC) - timedelta(seconds=1),
    )

    report = OperationalWorker(service, store, policy_registry=policies).run_once("tenant-a")

    assert report["completed"] == []
    assert message in report["failed"][0]["error"]


@pytest.mark.parametrize(
    "extended_fields",
    [
        {"review_period_days": 2},
        {"safety_stock_multiplier": 0.5},
        {
            "supplier_constraints": {
                "supplier-a": {
                    "minimum_order_quantity": 1,
                    "pack_size": 1,
                    "evidence_reference": "contract://supplier-a/v1",
                    "source_kind": "contract",
                }
            }
        },
    ],
)
def test_worker_requires_versioned_policy_for_extended_dimensions(
    tmp_path, extended_fields: dict[str, Any]
) -> None:
    service = RunService(tmp_path / "state")
    store = OperationalStore(service.state_dir / "operations.sqlite")
    store.create_warehouse("tenant-a", "WH-1", "Main", "main")
    store.record_inventory("tenant-a", "WH-1", "SKU-1", 0)
    payload: dict[str, Any] = {
        "warehouse_id": "WH-1",
        "sku_id": "SKU-1",
        "lead_time_demand_quantiles": {"0.1": 5, "0.5": 10, "0.9": 20},
        "underage_cost": 9.0,
        "overage_cost": 1.0,
        "pack_size": 1,
    }
    payload.update(extended_fields)
    store.create_schedule(
        "tenant-a",
        job_type="replenishment_review",
        payload=payload,
        interval_seconds=300,
        first_run_at=datetime.now(UTC) - timedelta(seconds=1),
    )

    report = OperationalWorker(service, store).run_once("tenant-a")

    assert report["completed"] == []
    assert "require an active versioned policy" in report["failed"][0]["error"]


def test_worker_recovers_crashed_scheduled_job_without_duplicate_run(tmp_path, monkeypatch) -> None:
    service = RunService(tmp_path / "state")
    store = OperationalStore(service.state_dir / "operations.sqlite")
    store.create_warehouse("tenant-a", "WH-1", "Main", "main")
    start = datetime.now(UTC) - timedelta(days=21)
    for index in range(21):
        store.record_demand(
            "tenant-a",
            "WH-1",
            "SKU-1",
            float(index % 7),
            observed_at=start + timedelta(days=index),
        )
    job = store.create_schedule(
        "tenant-a",
        job_type="forecast_refresh",
        payload={"warehouse_id": "WH-1", "sku_id": "SKU-1", "horizon": 3},
        interval_seconds=300,
        first_run_at=datetime.now(UTC) - timedelta(seconds=1),
    )

    first_worker = OperationalWorker(service, store)
    first_execution: dict[str, Any] = {}
    original_execute = first_worker._execute

    def capture_execution(tenant_id: str, claimed_job: dict[str, Any]) -> dict[str, Any]:
        result = original_execute(tenant_id, claimed_job)
        first_execution.update(result)
        return result

    def crash_before_acknowledgement(*_args: Any, **_kwargs: Any) -> None:
        raise SystemExit("simulated worker process crash before schedule acknowledgement")

    original_complete = store.complete_schedule
    monkeypatch.setattr(first_worker, "_execute", capture_execution)
    monkeypatch.setattr(store, "complete_schedule", crash_before_acknowledgement)

    with pytest.raises(SystemExit, match="simulated worker process crash"):
        first_worker.run_once("tenant-a")

    monkeypatch.setattr(store, "complete_schedule", original_complete)
    first_run_id = first_execution["run"]["run_id"]
    assert service.registry.get_run(first_run_id).status == "completed"
    leased = store.list_schedules("tenant-a")[0]
    assert leased["job_id"] == job["job_id"]
    assert leased["lease_until"] is not None
    assert leased["current_run_id"] is not None

    expired_at = (datetime.now(UTC) - timedelta(seconds=1)).isoformat()
    with sqlite3.connect(store.database) as connection:
        connection.execute(
            "UPDATE scheduled_jobs SET lease_until=? WHERE tenant_id=? AND job_id=?",
            (expired_at, "tenant-a", job["job_id"]),
        )

    retry_report = OperationalWorker(service, store).run_once("tenant-a")

    assert retry_report["claimed"] == 1
    assert retry_report["failed"] == []
    second_run_id = retry_report["completed"][0]["result"]["run"]["run_id"]
    assert second_run_id == first_run_id
    assert service.registry.get_run(second_run_id).status == "completed"

    with sqlite3.connect(service.registry.database) as connection:
        assert connection.execute("SELECT COUNT(*) FROM forecast_runs").fetchone() == (1,)

    history = store.list_scheduler_runs("tenant-a")
    assert sorted(item["status"] for item in history) == ["completed", "expired"]
    recovered = store.list_schedules("tenant-a")[0]
    assert recovered["lease_until"] is None
    assert recovered["current_run_id"] is None
    assert recovered["last_completed_at"] is not None
