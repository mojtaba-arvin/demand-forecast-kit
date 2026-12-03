from __future__ import annotations

from datetime import UTC, datetime, timedelta

from demand_forecast_kit.operations import OperationalStore


def test_scheduler_history_records_lateness_duration_and_tenant_scope(tmp_path) -> None:
    store = OperationalStore(tmp_path / "operations.sqlite")
    store.create_warehouse("tenant-a", "WH-1", "Main", "main")
    now = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
    job = store.create_schedule(
        "tenant-a",
        job_type="model_health",
        payload={"warehouse_id": "WH-1", "sku_id": "SKU-1"},
        interval_seconds=300,
        first_run_at=now - timedelta(seconds=60),
    )

    claimed = store.claim_due_schedules("tenant-a", now=now)
    assert len(claimed) == 1
    assert claimed[0]["job_id"] == job["job_id"]
    assert claimed[0]["last_lateness_seconds"] == 60.0
    store.complete_schedule(
        "tenant-a",
        job["job_id"],
        lease_token=claimed[0]["lease_token"],
        completed_at=now + timedelta(seconds=12),
    )

    history = store.list_scheduler_runs("tenant-a")
    assert len(history) == 1
    assert history[0]["status"] == "completed"
    assert history[0]["lateness_seconds"] == 60.0
    assert history[0]["execution_seconds"] == 12.0
    status = store.scheduler_status("tenant-a")
    assert status["history_sample_count"] == 1
    assert status["lateness_seconds"]["p95"] == 60.0
    assert status["execution_seconds"]["p95"] == 12.0
    assert status["overdue_job_count"] == 0
    assert store.scheduler_status("tenant-b")["job_count"] == 0


def test_scheduler_reclaims_expired_run_and_records_failed_attempt(tmp_path) -> None:
    store = OperationalStore(tmp_path / "operations.sqlite")
    store.create_warehouse("tenant-a", "WH-1", "Main", "main")
    now = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
    job = store.create_schedule(
        "tenant-a",
        job_type="model_health",
        payload={"warehouse_id": "WH-1", "sku_id": "SKU-1"},
        interval_seconds=300,
        first_run_at=now - timedelta(seconds=10),
    )
    first = store.claim_due_schedules("tenant-a", now=now)
    second = store.claim_due_schedules("tenant-a", now=now + timedelta(seconds=301))

    history = store.list_scheduler_runs("tenant-a")
    assert [item["status"] for item in history] == ["running", "expired"] or [
        item["status"] for item in history
    ] == ["expired", "running"]
    assert len(second) == 1
    store.release_schedule(
        "tenant-a",
        job["job_id"],
        lease_token=second[0]["lease_token"],
        retry_after_seconds=60,
    )
    assert any(item["status"] == "failed" for item in store.list_scheduler_runs("tenant-a"))
