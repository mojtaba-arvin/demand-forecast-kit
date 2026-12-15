from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from demand_forecast_kit.connectors import (
    CanonicalEventEnvelope,
    ConnectorConfig,
    ConnectorError,
    EventType,
    Provenance,
    ReferenceFixtureConnector,
)


def provenance() -> Provenance:
    return Provenance(
        source_reference="fixture://tenant-a/events",
        extraction_job_id="fixture-job-001",
        connector_version="reference-fixture/1.0.0",
        mapping_version="mapping/1.0.0",
        content_fingerprint="sha256:fixture-content",
    )


def event(
    *,
    tenant_id: str = "tenant-a",
    provider: str = "erp",
    event_type: EventType = EventType.SALES_TRANSACTION_COMPLETED,
    event_time: datetime | None = None,
    ingested_at: datetime | None = None,
    source_object_id: str = "object-1",
    source_event_id: str | None = "event-1",
    source_revision: str | None = "revision-1",
    payload: dict[str, object] | None = None,
    event_time_quality: str = "trusted",
    source_event_time_raw: str | None = None,
) -> CanonicalEventEnvelope:
    occurred = event_time or datetime(2025, 1, 1, 10, tzinfo=UTC)
    received = ingested_at or occurred + timedelta(minutes=5)
    payload = {
        "sku_id": "sku-1",
        "location_id": "store-1",
        "quantity": 1,
        "unit_of_measure": "EA",
        "transaction_id": "transaction-1",
        "status": "completed",
    } | (payload or {})
    return CanonicalEventEnvelope.create(
        tenant_id=tenant_id,
        provider=provider,
        source_object_type="sales_invoice",
        source_object_id=source_object_id,
        event_type=event_type,
        event_time=occurred if event_time_quality == "trusted" else None,
        ingested_at=received,
        source_timezone="Europe/Berlin",
        payload=(
            payload
            if payload is not None
            else {
                "sku_id": "sku-1",
                "location_id": "store-1",
                "quantity": 5,
                "unit_of_measure": "EA",
                "transaction_id": "txn-1",
                "status": "completed",
            }
        ),
        provenance=provenance(),
        source_event_id=source_event_id,
        source_revision=source_revision,
        event_time_quality=event_time_quality,
        source_event_time_raw=source_event_time_raw,
    )


def test_idempotency_key_is_stable_and_source_revision_changes_identity() -> None:
    first = event()
    replay = event()
    correction = event(
        source_revision="revision-2",
        source_event_id="event-2",
    )

    assert first.idempotency_key == replay.idempotency_key
    assert correction.idempotency_key != first.idempotency_key


def test_unknown_event_time_is_not_replaced_by_ingestion_time() -> None:
    ingested = datetime(2025, 1, 4, 12, tzinfo=UTC)
    record = event(
        event_time_quality="unknown",
        event_time=None,
        ingested_at=ingested,
        source_event_time_raw="provider_timestamp_unparseable",
    )

    serialized = record.to_dict()
    assert record.event_time is None
    assert record.ingested_at == ingested
    assert serialized["event_time"] is None
    assert serialized["event_time_quality"] == "unknown"
    assert serialized["source_event_time_raw"] == "provider_timestamp_unparseable"


def test_event_envelope_rejects_naive_timestamps_and_unknown_time_without_raw_value() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        event(event_time=datetime(2025, 1, 1, 10))
    with pytest.raises(ValueError, match="event_time must be a timezone-aware"):
        event(
            event_time=datetime(2025, 1, 1, 10),
            ingested_at=datetime(2025, 1, 1, 11, tzinfo=UTC),
        )

    with pytest.raises(ValueError, match="source_event_time_raw"):
        event(event_time_quality="unknown", source_event_time_raw=None)


def test_event_envelope_validates_timezone_and_canonical_event_type() -> None:
    valid = event()
    with pytest.raises(ValueError, match="IANA timezone"):
        CanonicalEventEnvelope.create(
            tenant_id=valid.tenant_id,
            provider=valid.provider,
            source_object_type=valid.source_object_type,
            source_object_id=valid.source_object_id,
            event_type=valid.event_type,
            event_time=valid.event_time,
            ingested_at=valid.ingested_at,
            source_timezone="Not/A_Timezone",
            payload=valid.to_dict()["payload"],
            provenance=valid.provenance,
            source_event_id=valid.source_event_id,
            source_revision=valid.source_revision,
        )
    with pytest.raises(ValueError, match="canonical schema"):
        CanonicalEventEnvelope.create(
            tenant_id="tenant-a",
            provider="erp",
            source_object_type="unknown",
            source_object_id="object-x",
            event_type="delivery",  # type: ignore[arg-type]
            event_time=valid.event_time,
            ingested_at=valid.ingested_at,
            source_timezone="UTC",
            payload={},
            provenance=provenance(),
        )


def test_payload_is_copied_and_recursively_immutable() -> None:
    source_payload: dict[str, object] = {"nested": {"quantity": 5}}
    record = event(payload=source_payload)
    source_payload["nested"] = {"quantity": 99}

    assert record.payload["nested"]["quantity"] == 5  # type: ignore[index]
    with pytest.raises(TypeError):
        record.payload["new"] = "value"  # type: ignore[index]
    with pytest.raises(TypeError):
        record.payload["nested"]["quantity"] = 99  # type: ignore[index]


def test_connector_paginates_deterministically_and_replays_at_least_once() -> None:
    records = (
        event(source_object_id="object-3", source_event_id="event-3"),
        event(source_object_id="object-1", source_event_id="event-1"),
        event(source_object_id="object-2", source_event_id="event-2"),
        event(tenant_id="tenant-b", source_object_id="foreign"),
    )
    connector = ReferenceFixtureConnector(
        ConnectorConfig(tenant_id="tenant-a", provider="erp", page_size=2),
        records,
    )

    first = connector.fetch_page()
    replay = connector.fetch_page()
    second = connector.fetch_page(cursor=first.next_cursor)

    assert [item.source_object_id for item in first.events] == ["object-1", "object-2"]
    assert first.events == replay.events
    assert first.has_more is True
    assert first.next_cursor is not None
    assert [item.source_object_id for item in second.events] == ["object-3"]
    assert second.has_more is False
    assert second.next_cursor is None
    assert second.watermark == second.events[0].event_time


def test_connector_cursor_is_bound_to_tenant_and_provider() -> None:
    records = (
        event(source_object_id="object-1", source_event_id="event-1"),
        event(source_object_id="object-2", source_event_id="event-2"),
    )
    first_connector = ReferenceFixtureConnector(
        ConnectorConfig(tenant_id="tenant-a", provider="erp", page_size=1),
        records,
    )
    cursor = first_connector.fetch_page().next_cursor
    assert cursor is not None

    other_tenant = ReferenceFixtureConnector(
        ConnectorConfig(tenant_id="tenant-b", provider="erp", page_size=1),
        records,
    )
    with pytest.raises(ConnectorError, match="different tenant"):
        other_tenant.fetch_page(cursor=cursor)


def test_since_watermark_uses_overlap_without_changing_event_time_semantics() -> None:
    records = (
        event(
            source_object_id="old",
            source_event_id="old-event",
            event_time=datetime(2025, 1, 1, tzinfo=UTC),
        ),
        event(
            source_object_id="overlap",
            source_event_id="overlap-event",
            event_time=datetime(2025, 1, 2, tzinfo=UTC),
        ),
        event(
            source_object_id="current",
            source_event_id="current-event",
            event_time=datetime(2025, 1, 3, tzinfo=UTC),
        ),
        event(
            source_object_id="unknown-time",
            source_event_id="unknown-event",
            event_time_quality="unknown",
            event_time=None,
            ingested_at=datetime(2025, 1, 4, tzinfo=UTC),
            source_event_time_raw="unparsed",
        ),
    )
    connector = ReferenceFixtureConnector(
        ConnectorConfig(
            tenant_id="tenant-a",
            provider="erp",
            page_size=10,
            overlap_seconds=24 * 60 * 60,
        ),
        records,
    )

    page = connector.fetch_page(since=datetime(2025, 1, 3, tzinfo=UTC))

    assert {item.source_object_id for item in page.events} == {
        "overlap",
        "current",
        "unknown-time",
    }
    unknown = next(item for item in page.events if item.source_object_id == "unknown-time")
    assert unknown.event_time is None
    assert unknown.ingested_at == datetime(2025, 1, 4, tzinfo=UTC)


def test_duplicate_delivery_is_deduplicated_but_conflicting_content_is_rejected() -> None:
    original = event()
    connector = ReferenceFixtureConnector(
        ConnectorConfig(tenant_id="tenant-a", provider="erp"),
        (original, original),
    )
    assert len(connector.fetch_page().events) == 1

    conflicting = event(payload={"quantity": 99})
    conflict_connector = ReferenceFixtureConnector(
        ConnectorConfig(tenant_id="tenant-a", provider="erp"),
        (original, conflicting),
    )
    with pytest.raises(ConnectorError, match="conflicting immutable content"):
        conflict_connector.fetch_page()


def test_business_event_types_remain_distinct() -> None:
    records = (
        event(
            source_object_id="shipment-1",
            source_event_id="dispatch-1",
            event_type=EventType.SHIPMENT_DISPATCHED,
            payload={
                "shipment_id": "shipment-1",
                "dispatch_time": "2025-01-01T10:00:00+00:00",
                "shipped_quantity": 5,
                "unit_of_measure": "EA",
                "origin": "warehouse-a",
                "destination": "warehouse-b",
                "po_line_id": "po-line-1",
            },
        ),
        event(
            source_object_id="receipt-1",
            source_event_id="recorded-1",
            event_type=EventType.GOODS_RECEIPT_RECORDED,
            payload={
                "receipt_record_id": "receipt-1",
                "recorded_at": "2025-01-02T10:00:00+00:00",
                "recorded_quantity": 5,
                "unit_of_measure": "EA",
                "receipt_status": "recorded",
                "po_line_id": "po-line-1",
            },
        ),
        event(
            source_object_id="shipment-1",
            source_event_id="arrival-1",
            event_type=EventType.SHIPMENT_PHYSICALLY_ARRIVED,
            payload={
                "arrival_event_id": "arrival-1",
                "shipment_id": "shipment-1",
                "physical_arrival_time": "2025-01-02T09:00:00+00:00",
                "accepted_quantity": 4,
                "rejected_quantity": 1,
                "unit_of_measure": "EA",
                "inspection_status": "partially_accepted",
                "evidence_reference": "fixture://arrival-1",
            },
        ),
        event(
            source_object_id="receipt-1",
            source_event_id="accepted-1",
            event_type=EventType.GOODS_RECEIPT_QUANTITY_ACCEPTED,
            payload={
                "receipt_record_id": "receipt-1",
                "accepted_quantity": 4,
                "unit_of_measure": "EA",
                "inspection_status": "accepted",
                "evidence_reference": "fixture://accepted-1",
            },
        ),
    )
    connector = ReferenceFixtureConnector(
        ConnectorConfig(tenant_id="tenant-a", provider="erp", page_size=10),
        records,
    )

    result = {item.event_type for item in connector.fetch_page().events}

    assert result == {
        EventType.SHIPMENT_DISPATCHED,
        EventType.GOODS_RECEIPT_RECORDED,
        EventType.SHIPMENT_PHYSICALLY_ARRIVED,
        EventType.GOODS_RECEIPT_QUANTITY_ACCEPTED,
    }


def test_invalid_cursor_and_nonpositive_page_size_are_rejected() -> None:
    connector = ReferenceFixtureConnector(
        ConnectorConfig(tenant_id="tenant-a", provider="erp"),
        (event(),),
    )
    with pytest.raises(ConnectorError, match="malformed"):
        connector.fetch_page(cursor="not-a-valid-cursor")
    with pytest.raises(ValueError, match="page_size"):
        ConnectorConfig(tenant_id="tenant-a", provider="erp", page_size=0)


def test_connector_capabilities_declare_replay_and_timestamp_quality() -> None:
    connector = ReferenceFixtureConnector(
        ConnectorConfig(tenant_id="tenant-a", provider="erp"),
        (event(),),
    )

    connector.validate_config()
    capabilities = connector.capabilities()
    health = connector.health()

    assert capabilities.supports_incremental is True
    assert capabilities.supports_replay is True
    assert capabilities.source_timestamp_quality == "mixed"
    assert EventType.SHIPMENT_PHYSICALLY_ARRIVED in capabilities.supported_event_types
    assert health.status == "fixture"
    assert health.retry_count == 0
    assert "no provider health probe" in health.warnings[0]



def test_event_rejects_invalid_quality_and_non_json_payload() -> None:
    with pytest.raises(ValueError, match="event_time_quality"):
        event(event_time_quality="approximate")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="finite JSON-compatible"):
        event(payload={"quantity": float("nan")})


def test_event_rejects_mismatched_idempotency_key() -> None:
    valid = event()
    with pytest.raises(ValueError, match="does not match"):
        CanonicalEventEnvelope(
            tenant_id=valid.tenant_id,
            provider=valid.provider,
            source_object_type=valid.source_object_type,
            source_object_id=valid.source_object_id,
            event_type=valid.event_type,
            event_time=valid.event_time,
            ingested_at=valid.ingested_at,
            source_timezone=valid.source_timezone,
            payload=valid.to_dict()["payload"],
            provenance=valid.provenance,
            idempotency_key="not-the-canonical-hash",
            source_event_id=valid.source_event_id,
            source_revision=valid.source_revision,
        )


def test_config_and_fixture_constructor_reject_invalid_values() -> None:
    with pytest.raises(ValueError, match="overlap_seconds"):
        ConnectorConfig(
            tenant_id="tenant-a",
            provider="erp",
            overlap_seconds=-1,
        )
    with pytest.raises(ValueError, match="immutable tuple"):
        ReferenceFixtureConnector(
            ConnectorConfig(tenant_id="tenant-a", provider="erp"),
            [event()],  # type: ignore[arg-type]
        )
    with pytest.raises(ValueError, match="schema_version"):
        ReferenceFixtureConnector(
            ConnectorConfig(
                tenant_id="tenant-a",
                provider="erp",
                schema_version="2.0.0",
            ),
            (event(),),
        )


def test_connector_rejects_invalid_limit_and_cursor_offset() -> None:
    connector = ReferenceFixtureConnector(
        ConnectorConfig(tenant_id="tenant-a", provider="erp", page_size=2),
        (event(),),
    )
    with pytest.raises(ValueError, match="limit"):
        connector.fetch_page(limit=0)
    fingerprint = connector._query_fingerprint(None)
    cursor = connector._encode_cursor(5, fingerprint)
    with pytest.raises(ConnectorError, match="offset exceeds"):
        connector.fetch_page(cursor=cursor)



def test_event_payload_contract_rejects_missing_fields_and_negative_quantity() -> None:
    base = event()
    with pytest.raises(ValueError, match="payload missing required fields"):
        CanonicalEventEnvelope.create(
            tenant_id=base.tenant_id,
            provider=base.provider,
            source_object_type="sales_invoice",
            source_object_id="missing-fields",
            event_type=EventType.SALES_TRANSACTION_COMPLETED,
            event_time=base.event_time,
            ingested_at=base.ingested_at,
            source_timezone=base.source_timezone,
            payload={"quantity": 5},
            provenance=base.provenance,
        )
    with pytest.raises(ValueError, match="finite and non-negative"):
        event(
            payload={
                "sku_id": "sku-1",
                "location_id": "store-1",
                "quantity": -1,
                "unit_of_measure": "EA",
                "transaction_id": "txn-1",
                "status": "completed",
            }
        )


def test_receipt_correction_requires_superseded_event_reference() -> None:
    with pytest.raises(ValueError, match="requires supersedes_event_id"):
        event(
            event_type=EventType.GOODS_RECEIPT_CORRECTED,
            payload={
                "receipt_record_id": "receipt-1",
                "recorded_at": "2025-01-02T10:00:00+00:00",
                "recorded_quantity": 5,
                "unit_of_measure": "EA",
                "receipt_status": "corrected",
                "po_line_id": "po-line-1",
            },
        )



def test_event_payload_timestamps_must_be_timezone_aware_iso_values() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        event(
            event_type=EventType.SHIPMENT_DISPATCHED,
            payload={
                "shipment_id": "shipment-1",
                "dispatch_time": "2025-01-01T10:00:00",
                "shipped_quantity": 5,
                "unit_of_measure": "EA",
                "origin": "warehouse-a",
                "destination": "warehouse-b",
                "po_line_id": "po-line-1",
            },
        )



def test_structured_connector_error_preserves_retry_metadata() -> None:
    error = ConnectorError(
        "RATE_LIMITED",
        "provider requested backoff",
        retryable=True,
        retry_after_seconds=2.5,
    )

    assert error.code == "RATE_LIMITED"
    assert error.retryable is True
    assert error.retry_after_seconds == 2.5
    with pytest.raises(ValueError, match="retry_after_seconds"):
        ConnectorError(
            "RATE_LIMITED",
            "invalid retry interval",
            retryable=True,
            retry_after_seconds=-1,
        )



def test_event_payload_rejects_blank_business_identifiers() -> None:
    with pytest.raises(ValueError, match="sku_id"):
        event(
            payload={
                "sku_id": " ",
                "location_id": "store-1",
                "quantity": 5,
                "unit_of_measure": "EA",
                "transaction_id": "txn-1",
                "status": "completed",
            }
        )



def test_event_rejects_non_provenance_payload_and_blank_source_identity() -> None:
    valid = event()
    with pytest.raises(ValueError, match="provenance"):
        CanonicalEventEnvelope.create(
            tenant_id=valid.tenant_id,
            provider=valid.provider,
            source_object_type=valid.source_object_type,
            source_object_id=valid.source_object_id,
            event_type=valid.event_type,
            event_time=valid.event_time,
            ingested_at=valid.ingested_at,
            source_timezone=valid.source_timezone,
            payload=valid.to_dict()["payload"],
            provenance="not-provenance",  # type: ignore[arg-type]
        )
    with pytest.raises(ValueError, match="JSON object"):
        CanonicalEventEnvelope.create(
            tenant_id="tenant-a",
            provider="erp",
            source_object_type="sales_invoice",
            source_object_id="object-1",
            event_type=EventType.SALES_TRANSACTION_COMPLETED,
            event_time=valid.event_time,
            ingested_at=valid.ingested_at,
            source_timezone="UTC",
            payload=42,  # type: ignore[arg-type]
            provenance=provenance(),
        )
    with pytest.raises(ValueError, match="source_event_id"):
        event(source_event_id="")


def test_unknown_event_time_cannot_carry_a_trusted_timestamp() -> None:
    valid = event()
    with pytest.raises(ValueError, match="unknown event_time must remain None"):
        CanonicalEventEnvelope.create(
            tenant_id=valid.tenant_id,
            provider=valid.provider,
            source_object_type=valid.source_object_type,
            source_object_id=valid.source_object_id,
            event_type=valid.event_type,
            event_time=valid.event_time,
            ingested_at=valid.ingested_at,
            source_timezone=valid.source_timezone,
            payload=valid.to_dict()["payload"],
            provenance=valid.provenance,
            event_time_quality="unknown",
            source_event_time_raw="unparsed",
        )


def test_shipment_dispatch_requires_a_purchase_order_or_transfer_line_reference() -> None:
    with pytest.raises(ValueError, match="requires one of"):
        event(
            event_type=EventType.SHIPMENT_DISPATCHED,
            payload={
                "shipment_id": "shipment-1",
                "dispatch_time": "2025-01-01T10:00:00+00:00",
                "shipped_quantity": 5,
                "unit_of_measure": "EA",
                "origin": "warehouse-a",
                "destination": "warehouse-b",
            },
        )


def test_inventory_adjustment_allows_signed_finite_quantity_delta() -> None:
    record = event(
        event_type=EventType.INVENTORY_ADJUSTED,
        payload={
            "sku_id": "sku-1",
            "location_id": "warehouse-a",
            "quantity_delta": -2,
            "unit_of_measure": "EA",
            "adjustment_reason": "cycle_count",
        },
    )

    assert record.payload["quantity_delta"] == -2
    with pytest.raises(ValueError, match="finite JSON-compatible"):
        event(
            event_type=EventType.INVENTORY_ADJUSTED,
            payload={
                "sku_id": "sku-1",
                "location_id": "warehouse-a",
                "quantity_delta": float("inf"),
                "unit_of_measure": "EA",
                "adjustment_reason": "cycle_count",
            },
        )


def test_connector_caps_large_page_size_and_rejects_naive_watermarks() -> None:
    records = (event(source_object_id="one"), event(source_object_id="two"))
    connector = ReferenceFixtureConnector(
        ConnectorConfig(tenant_id="tenant-a", provider="erp", page_size=1),
        records,
    )

    assert len(connector.fetch_page(limit=100).events) == 1
    with pytest.raises(ValueError, match="timezone-aware"):
        connector.fetch_page(since=datetime(2025, 1, 1, 10))


def test_connector_returns_no_business_watermark_for_unknown_event_times() -> None:
    unknown = event(
        event_time_quality="unknown",
        event_time=None,
        source_event_time_raw="not-parseable",
    )
    connector = ReferenceFixtureConnector(
        ConnectorConfig(tenant_id="tenant-a", provider="erp"),
        (unknown,),
    )

    page = connector.fetch_page()

    assert page.watermark is None
    assert page.events[0].event_time is None



def test_supplier_realized_lead_time_requires_physical_arrival_and_accepted_quantity() -> None:
    record = event(
        source_object_id="po-line-1",
        source_event_id="lead-time-1",
        event_type=EventType.SUPPLIER_LEAD_TIME_OBSERVED,
        payload={
            "supplier_id": "supplier-1",
            "po_line_id": "po-line-1",
            "sku_id": "sku-1",
            "order_created_at": "2025-01-01T10:00:00+00:00",
            "physical_arrival_time": "2025-01-04T10:00:00+00:00",
            "accepted_quantity": 4,
            "unit_of_measure": "EA",
            "evidence_reference": "fixture://physical-arrival-1",
        },
    )

    assert record.event_type == EventType.SUPPLIER_LEAD_TIME_OBSERVED
    assert record.payload["physical_arrival_time"] == "2025-01-04T10:00:00+00:00"
    assert record.payload["accepted_quantity"] == 4

    with pytest.raises(ValueError, match="payload missing required fields"):
        event(
            source_object_id="po-line-2",
            source_event_id="lead-time-2",
            event_type=EventType.SUPPLIER_LEAD_TIME_OBSERVED,
            payload={
                "supplier_id": "supplier-1",
                "po_line_id": "po-line-2",
                "sku_id": "sku-1",
                "order_created_at": "2025-01-01T10:00:00+00:00",
                "accepted_quantity": 4,
                "unit_of_measure": "EA",
                "evidence_reference": "fixture://no-arrival-time",
            },
        )



def test_receipt_correction_links_to_the_superseded_source_event() -> None:
    base = event()
    corrected = CanonicalEventEnvelope.create(
        tenant_id=base.tenant_id,
        provider=base.provider,
        source_object_type="goods_receipt",
        source_object_id="receipt-1",
        event_type=EventType.GOODS_RECEIPT_CORRECTED,
        event_time=base.event_time,
        ingested_at=base.ingested_at,
        source_timezone=base.source_timezone,
        payload={
            "receipt_record_id": "receipt-1",
            "recorded_at": "2025-01-03T10:00:00+00:00",
            "recorded_quantity": 4,
            "unit_of_measure": "EA",
            "receipt_status": "corrected",
            "po_line_id": "po-line-1",
        },
        provenance=base.provenance,
        source_event_id="receipt-correction-2",
        source_revision="2",
        supersedes_event_id="receipt-recorded-event-1",
    )

    assert corrected.supersedes_event_id == "receipt-recorded-event-1"
    assert corrected.event_type == EventType.GOODS_RECEIPT_CORRECTED
    assert corrected.idempotency_key != base.idempotency_key


def test_cursor_is_bound_to_the_exact_fixture_fingerprint() -> None:
    first = ReferenceFixtureConnector(
        ConnectorConfig(tenant_id="tenant-a", provider="erp", page_size=1),
        (event(source_object_id="one"), event(source_object_id="two")),
    )
    cursor = first.fetch_page().next_cursor
    assert cursor is not None

    changed_fixture = ReferenceFixtureConnector(
        ConnectorConfig(tenant_id="tenant-a", provider="erp", page_size=1),
        (event(source_object_id="one"), event(source_object_id="different")),
    )
    with pytest.raises(ConnectorError, match="different tenant, provider, fixture, or watermark"):
        changed_fixture.fetch_page(cursor=cursor)
