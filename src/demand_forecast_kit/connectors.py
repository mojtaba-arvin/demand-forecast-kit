# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Versioned, read-only canonical connector contracts and a fixture adapter."""

from __future__ import annotations

import base64
import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from math import isfinite
from types import MappingProxyType
from typing import Protocol, cast
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


class EventType(StrEnum):
    PURCHASE_ORDER_CREATED = "purchase_order.created"
    PURCHASE_ORDER_CONFIRMED = "purchase_order.confirmed"
    PURCHASE_ORDER_LINE_CANCELLED = "purchase_order.line_cancelled"
    SHIPMENT_DISPATCHED = "shipment.dispatched"
    SHIPMENT_ESTIMATED_ARRIVAL_UPDATED = "shipment.estimated_arrival_updated"
    GOODS_RECEIPT_RECORDED = "goods_receipt.recorded"
    GOODS_RECEIPT_CORRECTED = "goods_receipt.corrected"
    SHIPMENT_PHYSICALLY_ARRIVED = "shipment.physically_arrived"
    GOODS_RECEIPT_QUANTITY_ACCEPTED = "goods_receipt.quantity_accepted"
    GOODS_RECEIPT_QUANTITY_REJECTED = "goods_receipt.quantity_rejected"
    INVENTORY_SNAPSHOT_RECORDED = "inventory.snapshot_recorded"
    INVENTORY_ADJUSTED = "inventory.adjusted"
    SALES_TRANSACTION_COMPLETED = "sales.transaction_completed"
    SALES_TRANSACTION_RETURNED = "sales.transaction_returned"
    SALES_TRANSACTION_CANCELLED = "sales.transaction_cancelled"
    SUPPLIER_LEAD_TIME_OBSERVED = "supplier.lead_time_observed"


EVENT_REQUIRED_FIELDS: dict[EventType, frozenset[str]] = {
    EventType.PURCHASE_ORDER_CREATED: frozenset(
        {
            "po_id",
            "source_po_id",
            "supplier_id",
            "sku_id",
            "ordered_quantity",
            "unit_of_measure",
            "order_created_at",
            "line_status",
        }
    ),
    EventType.PURCHASE_ORDER_CONFIRMED: frozenset(
        {
            "po_id",
            "supplier_id",
            "sku_id",
            "confirmed_quantity",
            "unit_of_measure",
            "confirmed_delivery_time",
            "line_status",
        }
    ),
    EventType.PURCHASE_ORDER_LINE_CANCELLED: frozenset(
        {"po_id", "sku_id", "cancelled_at", "line_status"}
    ),
    EventType.SHIPMENT_DISPATCHED: frozenset(
        {
            "shipment_id",
            "dispatch_time",
            "shipped_quantity",
            "unit_of_measure",
            "origin",
            "destination",
        }
    ),
    EventType.SHIPMENT_ESTIMATED_ARRIVAL_UPDATED: frozenset({"shipment_id", "estimated_arrival"}),
    EventType.GOODS_RECEIPT_RECORDED: frozenset(
        {
            "receipt_record_id",
            "recorded_at",
            "recorded_quantity",
            "unit_of_measure",
            "receipt_status",
        }
    ),
    EventType.GOODS_RECEIPT_CORRECTED: frozenset(
        {
            "receipt_record_id",
            "recorded_at",
            "recorded_quantity",
            "unit_of_measure",
            "receipt_status",
        }
    ),
    EventType.SHIPMENT_PHYSICALLY_ARRIVED: frozenset(
        {
            "arrival_event_id",
            "shipment_id",
            "physical_arrival_time",
            "accepted_quantity",
            "rejected_quantity",
            "unit_of_measure",
            "inspection_status",
            "evidence_reference",
        }
    ),
    EventType.GOODS_RECEIPT_QUANTITY_ACCEPTED: frozenset(
        {
            "receipt_record_id",
            "accepted_quantity",
            "unit_of_measure",
            "inspection_status",
            "evidence_reference",
        }
    ),
    EventType.GOODS_RECEIPT_QUANTITY_REJECTED: frozenset(
        {
            "receipt_record_id",
            "rejected_quantity",
            "unit_of_measure",
            "inspection_status",
            "evidence_reference",
        }
    ),
    EventType.INVENTORY_SNAPSHOT_RECORDED: frozenset(
        {
            "snapshot_time",
            "sku_id",
            "location_id",
            "quantity_on_hand",
            "unit_of_measure",
            "source_revision",
        }
    ),
    EventType.INVENTORY_ADJUSTED: frozenset(
        {"sku_id", "location_id", "quantity_delta", "unit_of_measure", "adjustment_reason"}
    ),
    EventType.SALES_TRANSACTION_COMPLETED: frozenset(
        {"sku_id", "location_id", "quantity", "unit_of_measure", "transaction_id", "status"}
    ),
    EventType.SALES_TRANSACTION_RETURNED: frozenset(
        {
            "sku_id",
            "location_id",
            "quantity",
            "unit_of_measure",
            "transaction_id",
            "status",
            "return_reference",
        }
    ),
    EventType.SALES_TRANSACTION_CANCELLED: frozenset(
        {
            "sku_id",
            "location_id",
            "quantity",
            "unit_of_measure",
            "transaction_id",
            "status",
            "cancellation_reference",
        }
    ),
    EventType.SUPPLIER_LEAD_TIME_OBSERVED: frozenset(
        {
            "supplier_id",
            "po_line_id",
            "sku_id",
            "order_created_at",
            "physical_arrival_time",
            "accepted_quantity",
            "unit_of_measure",
            "evidence_reference",
        }
    ),
}

EVENT_ALTERNATIVE_FIELDS: dict[EventType, tuple[str, str]] = {
    EventType.SHIPMENT_DISPATCHED: ("po_line_id", "transfer_line_ref"),
    EventType.GOODS_RECEIPT_RECORDED: ("po_line_id", "shipment_line_ref"),
    EventType.GOODS_RECEIPT_CORRECTED: ("po_line_id", "shipment_line_ref"),
}

EVENT_NONBLANK_STRING_FIELDS = frozenset(
    {
        "po_id",
        "source_po_id",
        "supplier_id",
        "sku_id",
        "unit_of_measure",
        "order_created_at",
        "confirmed_delivery_time",
        "line_status",
        "cancelled_at",
        "shipment_id",
        "dispatch_time",
        "origin",
        "destination",
        "po_line_id",
        "transfer_line_ref",
        "estimated_arrival",
        "receipt_record_id",
        "recorded_at",
        "receipt_status",
        "shipment_line_ref",
        "arrival_event_id",
        "physical_arrival_time",
        "inspection_status",
        "evidence_reference",
        "snapshot_time",
        "location_id",
        "source_revision",
        "adjustment_reason",
        "transaction_id",
        "status",
        "return_reference",
        "cancellation_reference",
    }
)

EVENT_DATETIME_FIELDS: dict[EventType, tuple[str, ...]] = {
    EventType.PURCHASE_ORDER_CREATED: ("order_created_at",),
    EventType.PURCHASE_ORDER_CONFIRMED: ("confirmed_delivery_time",),
    EventType.PURCHASE_ORDER_LINE_CANCELLED: ("cancelled_at",),
    EventType.SHIPMENT_DISPATCHED: ("dispatch_time",),
    EventType.SHIPMENT_ESTIMATED_ARRIVAL_UPDATED: ("estimated_arrival",),
    EventType.GOODS_RECEIPT_RECORDED: ("recorded_at",),
    EventType.GOODS_RECEIPT_CORRECTED: ("recorded_at",),
    EventType.SHIPMENT_PHYSICALLY_ARRIVED: ("physical_arrival_time",),
    EventType.SUPPLIER_LEAD_TIME_OBSERVED: ("order_created_at", "physical_arrival_time"),
    EventType.INVENTORY_SNAPSHOT_RECORDED: ("snapshot_time",),
}

EVENT_NONNEGATIVE_QUANTITY_FIELDS: dict[EventType, tuple[str, ...]] = {
    EventType.PURCHASE_ORDER_CREATED: ("ordered_quantity",),
    EventType.PURCHASE_ORDER_CONFIRMED: ("confirmed_quantity",),
    EventType.SHIPMENT_DISPATCHED: ("shipped_quantity",),
    EventType.GOODS_RECEIPT_RECORDED: ("recorded_quantity",),
    EventType.GOODS_RECEIPT_CORRECTED: ("recorded_quantity",),
    EventType.SHIPMENT_PHYSICALLY_ARRIVED: ("accepted_quantity", "rejected_quantity"),
    EventType.GOODS_RECEIPT_QUANTITY_ACCEPTED: ("accepted_quantity",),
    EventType.GOODS_RECEIPT_QUANTITY_REJECTED: ("rejected_quantity",),
    EventType.INVENTORY_SNAPSHOT_RECORDED: ("quantity_on_hand",),
    EventType.SALES_TRANSACTION_COMPLETED: ("quantity",),
    EventType.SALES_TRANSACTION_RETURNED: ("quantity",),
    EventType.SALES_TRANSACTION_CANCELLED: ("quantity",),
    EventType.SUPPLIER_LEAD_TIME_OBSERVED: ("accepted_quantity",),
}


def _nonblank(name: str, value: str) -> None:
    if type(value) is not str or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")


def _aware_datetime(name: str, value: datetime) -> None:
    if type(value) is not datetime or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be a timezone-aware datetime")


def _freeze(value: object) -> object:
    if isinstance(value, Mapping):
        mapping = cast(Mapping[str, object], value)
        return MappingProxyType({str(key): _freeze(item) for key, item in mapping.items()})
    if isinstance(value, list):
        items = cast(list[object], value)
        return tuple(_freeze(item) for item in items)
    return value


def _thaw(value: object) -> object:
    if isinstance(value, Mapping):
        mapping = cast(Mapping[str, object], value)
        return {key: _thaw(item) for key, item in mapping.items()}
    if isinstance(value, tuple):
        items = cast(tuple[object, ...], value)
        return [_thaw(item) for item in items]
    return value


@dataclass(frozen=True, slots=True)
class Provenance:
    source_reference: str
    extraction_job_id: str
    connector_version: str
    mapping_version: str
    content_fingerprint: str

    def __post_init__(self) -> None:
        for name in (
            "source_reference",
            "extraction_job_id",
            "connector_version",
            "mapping_version",
            "content_fingerprint",
        ):
            _nonblank(name, getattr(self, name))


def build_idempotency_key(
    *,
    tenant_id: str,
    provider: str,
    source_object_type: str,
    source_object_id: str,
    event_type: EventType,
    source_event_id: str | None,
    source_revision: str | None,
) -> str:
    identity = {
        "tenant_id": tenant_id,
        "provider": provider,
        "source_object_type": source_object_type,
        "source_object_id": source_object_id,
        "event_type": event_type.value,
        "source_event_id": source_event_id,
        "source_revision": source_revision,
    }
    encoded = json.dumps(identity, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


@dataclass(frozen=True, slots=True)
class CanonicalEventEnvelope:
    tenant_id: str
    provider: str
    source_object_type: str
    source_object_id: str
    event_type: EventType
    event_time: datetime | None
    ingested_at: datetime
    source_timezone: str
    payload: Mapping[str, object]
    provenance: Provenance
    idempotency_key: str
    source_event_id: str | None = None
    source_revision: str | None = None
    supersedes_event_id: str | None = None
    schema_version: str = "1.0.0"
    event_time_quality: str = "trusted"
    source_event_time_raw: str | None = None

    def __post_init__(self) -> None:
        for name in (
            "tenant_id",
            "provider",
            "source_object_type",
            "source_object_id",
            "source_timezone",
            "idempotency_key",
            "schema_version",
        ):
            _nonblank(name, getattr(self, name))
        if self.schema_version != "1.0.0":
            raise ValueError("unsupported canonical schema_version; expected 1.0.0")
        try:
            ZoneInfo(self.source_timezone)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            if self.source_timezone != "UTC":
                raise ValueError("source_timezone must be a valid IANA timezone or UTC") from exc
        _aware_datetime("ingested_at", self.ingested_at)
        try:
            event_type = EventType(self.event_type)
        except ValueError as exc:
            raise ValueError(f"{self.event_type!r} is not part of canonical schema 1.0.0") from exc
        object.__setattr__(self, "event_type", event_type)
        if self.event_time_quality == "trusted":
            if self.event_time is None:
                raise ValueError("trusted event_time must be present")
            _aware_datetime("event_time", self.event_time)
        elif self.event_time_quality == "unknown":
            if self.event_time is not None:
                raise ValueError(
                    "unknown event_time must remain None; do not substitute ingestion time"
                )
            _nonblank("source_event_time_raw", self.source_event_time_raw or "")
        else:
            raise ValueError("event_time_quality must be trusted or unknown")
        if self.source_event_id is not None:
            _nonblank("source_event_id", self.source_event_id)
        if self.source_revision is not None:
            _nonblank("source_revision", self.source_revision)
        if self.supersedes_event_id is not None:
            _nonblank("supersedes_event_id", self.supersedes_event_id)
        if type(self.provenance) is not Provenance:
            raise ValueError("provenance must be a Provenance record")
        if not callable(getattr(self.payload, "items", None)):
            raise ValueError("payload must be a JSON object")
        try:
            copied_raw = json.loads(
                json.dumps(dict(self.payload), sort_keys=True, allow_nan=False)
            )
        except (TypeError, ValueError) as exc:
            raise ValueError("payload must contain finite JSON-compatible values") from exc
        if not isinstance(copied_raw, dict):
            raise ValueError("payload must be a JSON object")
        copied = cast(dict[str, object], copied_raw)
        missing_fields = EVENT_REQUIRED_FIELDS[event_type] - copied.keys()
        if missing_fields:
            raise ValueError(
                f"{event_type.value} payload missing required fields: "
                f"{', '.join(sorted(missing_fields))}"
            )
        alternatives = EVENT_ALTERNATIVE_FIELDS.get(event_type)
        if alternatives and not any(copied.get(field) for field in alternatives):
            raise ValueError(
                f"{event_type.value} payload requires one of: {', '.join(alternatives)}"
            )
        if event_type == EventType.GOODS_RECEIPT_CORRECTED and not self.supersedes_event_id:
            raise ValueError("goods_receipt.corrected requires supersedes_event_id")
        for field in EVENT_DATETIME_FIELDS.get(event_type, ()):
            timestamp = copied[field]
            if not isinstance(timestamp, str):
                raise ValueError(
                    f"{event_type.value} payload field {field} must be an ISO timestamp"
                )
            try:
                parsed_timestamp = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
            except ValueError as exc:
                raise ValueError(
                    f"{event_type.value} payload field {field} must be an ISO timestamp"
                ) from exc
            _aware_datetime(field, parsed_timestamp)
        for field in EVENT_NONNEGATIVE_QUANTITY_FIELDS.get(event_type, ()):
            quantity = copied[field]
            if isinstance(quantity, bool) or not isinstance(quantity, (int, float)):
                raise ValueError(f"{event_type.value} payload field {field} must be numeric")
            if not isfinite(float(quantity)) or float(quantity) < 0:
                raise ValueError(
                    f"{event_type.value} payload field {field} must be finite and non-negative"
                )
        if event_type == EventType.INVENTORY_ADJUSTED:
            delta = copied["quantity_delta"]
            if isinstance(delta, bool) or not isinstance(delta, (int, float)):
                raise ValueError("inventory.adjusted quantity_delta must be numeric")
            if not isfinite(float(delta)):
                raise ValueError("inventory.adjusted quantity_delta must be finite")
        for field in EVENT_NONBLANK_STRING_FIELDS.intersection(copied):
            value = copied[field]
            if not isinstance(value, str):
                raise ValueError(f"{field} must be a non-empty string")
            _nonblank(field, value)
        object.__setattr__(self, "payload", _freeze(copied))
        expected_key = build_idempotency_key(
            tenant_id=self.tenant_id,
            provider=self.provider,
            source_object_type=self.source_object_type,
            source_object_id=self.source_object_id,
            event_type=event_type,
            source_event_id=self.source_event_id,
            source_revision=self.source_revision,
        )
        if self.idempotency_key != expected_key:
            raise ValueError("idempotency_key does not match canonical source identity")

    @classmethod
    def create(
        cls,
        *,
        tenant_id: str,
        provider: str,
        source_object_type: str,
        source_object_id: str,
        event_type: EventType,
        event_time: datetime | None,
        ingested_at: datetime,
        source_timezone: str,
        payload: Mapping[str, object],
        provenance: Provenance,
        source_event_id: str | None = None,
        source_revision: str | None = None,
        supersedes_event_id: str | None = None,
        schema_version: str = "1.0.0",
        event_time_quality: str = "trusted",
        source_event_time_raw: str | None = None,
    ) -> CanonicalEventEnvelope:
        try:
            canonical_event_type = EventType(event_type)
        except ValueError as exc:
            raise ValueError(f"{event_type!r} is not part of canonical schema 1.0.0") from exc
        key = build_idempotency_key(
            tenant_id=tenant_id,
            provider=provider,
            source_object_type=source_object_type,
            source_object_id=source_object_id,
            event_type=canonical_event_type,
            source_event_id=source_event_id,
            source_revision=source_revision,
        )
        return cls(
            tenant_id=tenant_id,
            provider=provider,
            source_object_type=source_object_type,
            source_object_id=source_object_id,
            event_type=canonical_event_type,
            event_time=event_time,
            ingested_at=ingested_at,
            source_timezone=source_timezone,
            payload=payload,
            provenance=provenance,
            idempotency_key=key,
            source_event_id=source_event_id,
            source_revision=source_revision,
            supersedes_event_id=supersedes_event_id,
            schema_version=schema_version,
            event_time_quality=event_time_quality,
            source_event_time_raw=source_event_time_raw,
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "schema_version": self.schema_version,
            "tenant_id": self.tenant_id,
            "provider": self.provider,
            "source_object_type": self.source_object_type,
            "source_object_id": self.source_object_id,
            "source_event_id": self.source_event_id,
            "event_type": self.event_type.value,
            "event_time": self.event_time.isoformat() if self.event_time else None,
            "event_time_quality": self.event_time_quality,
            "source_event_time_raw": self.source_event_time_raw,
            "ingested_at": self.ingested_at.isoformat(),
            "source_timezone": self.source_timezone,
            "source_revision": self.source_revision,
            "idempotency_key": self.idempotency_key,
            "supersedes_event_id": self.supersedes_event_id,
            "payload": _thaw(self.payload),
            "provenance": {
                "source_reference": self.provenance.source_reference,
                "extraction_job_id": self.provenance.extraction_job_id,
                "connector_version": self.provenance.connector_version,
                "mapping_version": self.provenance.mapping_version,
                "content_fingerprint": self.provenance.content_fingerprint,
            },
        }


@dataclass(frozen=True, slots=True)
class ConnectorConfig:
    tenant_id: str
    provider: str
    page_size: int = 100
    overlap_seconds: int = 0
    schema_version: str = "1.0.0"

    def __post_init__(self) -> None:
        _nonblank("tenant_id", self.tenant_id)
        _nonblank("provider", self.provider)
        _nonblank("schema_version", self.schema_version)
        if self.schema_version != "1.0.0":
            raise ValueError("unsupported connector schema_version; expected 1.0.0")
        if type(self.page_size) is not int or self.page_size <= 0:
            raise ValueError("page_size must be a positive integer")
        if type(self.overlap_seconds) is not int or self.overlap_seconds < 0:
            raise ValueError("overlap_seconds must be a non-negative integer")


@dataclass(frozen=True, slots=True)
class ConnectorCapabilities:
    supported_entities: tuple[str, ...]
    supported_event_types: tuple[EventType, ...]
    history_depth_days: int | None
    source_timestamp_quality: str
    incremental_cursor_semantics: str
    supports_incremental: bool
    supports_replay: bool


@dataclass(frozen=True, slots=True)
class ConnectorPage:
    events: tuple[CanonicalEventEnvelope, ...]
    next_cursor: str | None
    watermark: datetime | None
    has_more: bool


@dataclass(frozen=True, slots=True)
class ConnectorHealth:
    status: str
    last_successful_watermark: datetime | None
    retry_count: int
    warnings: tuple[str, ...]


class ConnectorError(RuntimeError):
    def __init__(
        self,
        code: str,
        message: str,
        *,
        retryable: bool = False,
        retry_after_seconds: float | None = None,
    ) -> None:
        _nonblank("code", code)
        _nonblank("message", message)
        if type(retryable) is not bool:
            raise ValueError("retryable must be a boolean")
        if retry_after_seconds is not None and (
            not isfinite(retry_after_seconds) or retry_after_seconds < 0
        ):
            raise ValueError("retry_after_seconds must be finite and non-negative")
        super().__init__(message)
        self.code = code
        self.retryable = retryable
        self.retry_after_seconds = retry_after_seconds


class ConnectorProtocol(Protocol):
    def capabilities(self) -> ConnectorCapabilities: ...

    def validate_config(self) -> None: ...

    def health(self) -> ConnectorHealth: ...

    def fetch_page(
        self,
        *,
        cursor: str | None = None,
        since: datetime | None = None,
        limit: int | None = None,
    ) -> ConnectorPage: ...


class ReferenceFixtureConnector:
    """In-memory, read-only connector; no credentials, network, or provider writes."""

    def __init__(
        self,
        config: ConnectorConfig,
        events: tuple[CanonicalEventEnvelope, ...],
    ) -> None:
        if type(config) is not ConnectorConfig:
            raise ValueError("config must be a ConnectorConfig record")
        if type(events) is not tuple:
            raise ValueError("fixture events must be an immutable tuple")
        if any(type(item) is not CanonicalEventEnvelope for item in events):
            raise ValueError("fixture events must contain canonical event envelopes")
        if any(item.schema_version != config.schema_version for item in events):
            raise ValueError("fixture event schema_version does not match connector config")
        self.config = config
        self._events = events
        fixture_json = json.dumps(
            [event.to_dict() for event in events],
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
        self._fixture_fingerprint = hashlib.sha256(fixture_json).hexdigest()

    def validate_config(self) -> None:
        if type(self.config) is not ConnectorConfig:
            raise ConnectorError("INVALID_CONFIG", "connector config is invalid")

    def health(self) -> ConnectorHealth:
        return ConnectorHealth(
            status="fixture",
            last_successful_watermark=None,
            retry_count=0,
            warnings=("in-memory fixture only; no provider health probe is performed",),
        )

    def capabilities(self) -> ConnectorCapabilities:
        return ConnectorCapabilities(
            supported_entities=(
                "Product",
                "Warehouse",
                "Sales",
                "InventorySnapshot",
                "PurchaseOrder",
                "Shipment",
                "GoodsReceipt",
                "Supplier",
            ),
            supported_event_types=tuple(EventType),
            history_depth_days=None,
            source_timestamp_quality="mixed",
            incremental_cursor_semantics=(
                "opaque cursor bound to tenant, provider, fixture fingerprint, and since watermark"
            ),
            supports_incremental=True,
            supports_replay=True,
        )

    def _query_fingerprint(self, since: datetime | None) -> str:
        value = {
            "tenant_id": self.config.tenant_id,
            "provider": self.config.provider,
            "schema_version": self.config.schema_version,
            "since": since.isoformat() if since else None,
            "overlap_seconds": self.config.overlap_seconds,
            "fixture_fingerprint": self._fixture_fingerprint,
        }
        encoded = json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    def _encode_cursor(self, offset: int, query_fingerprint: str) -> str:
        payload = json.dumps(
            {"offset": offset, "query_fingerprint": query_fingerprint},
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        return base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")

    def _decode_cursor(self, cursor: str, query_fingerprint: str) -> int:
        try:
            padding = "=" * (-len(cursor) % 4)
            payload = json.loads(base64.urlsafe_b64decode(cursor + padding))
            offset = payload["offset"]
            fingerprint = payload["query_fingerprint"]
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
            raise ConnectorError("INVALID_CURSOR", "cursor is malformed") from exc
        if fingerprint != query_fingerprint:
            raise ConnectorError(
                "CURSOR_SCOPE_MISMATCH",
                "cursor belongs to a different tenant, provider, fixture, or watermark",
            )
        if type(offset) is not int or offset < 0:
            raise ConnectorError("INVALID_CURSOR", "cursor offset is invalid")
        return offset

    def fetch_page(
        self,
        *,
        cursor: str | None = None,
        since: datetime | None = None,
        limit: int | None = None,
    ) -> ConnectorPage:
        if since is not None:
            _aware_datetime("since", since)
        page_limit = self.config.page_size if limit is None else min(limit, self.config.page_size)
        if type(page_limit) is not int or page_limit <= 0:
            raise ValueError("limit must be a positive integer; values above page_size are capped")
        query_fingerprint = self._query_fingerprint(since)
        offset = self._decode_cursor(cursor, query_fingerprint) if cursor else 0
        lower_bound = since - timedelta(seconds=self.config.overlap_seconds) if since else None

        unique: dict[str, CanonicalEventEnvelope] = {}
        for event in self._events:
            if event.tenant_id != self.config.tenant_id or event.provider != self.config.provider:
                continue
            existing = unique.get(event.idempotency_key)
            if existing is not None:
                if existing.to_dict() != event.to_dict():
                    raise ConnectorError(
                        "IDEMPOTENCY_CONFLICT",
                        "duplicate idempotency key has conflicting immutable content",
                    )
                continue
            if (
                lower_bound is not None
                and event.event_time is not None
                and event.event_time < lower_bound
            ):
                continue
            unique[event.idempotency_key] = event

        ordered = sorted(
            unique.values(),
            key=lambda event: (
                event.event_time or event.ingested_at,
                event.source_object_id,
                event.idempotency_key,
            ),
        )
        if offset > len(ordered):
            raise ConnectorError(
                "INVALID_CURSOR", "cursor offset exceeds available fixture records"
            )
        page_events = tuple(ordered[offset : offset + page_limit])
        end = offset + len(page_events)
        has_more = end < len(ordered)
        next_cursor = self._encode_cursor(end, query_fingerprint) if has_more else None
        trusted_times = [
            event.event_time
            for event in page_events
            if event.event_time is not None and event.event_time_quality == "trusted"
        ]
        watermark = max(trusted_times) if trusted_times else None
        return ConnectorPage(
            events=page_events,
            next_cursor=next_cursor,
            watermark=watermark,
            has_more=has_more,
        )
