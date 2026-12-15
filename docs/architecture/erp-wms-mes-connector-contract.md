# ERP / WMS / MES connector contract

## Status and ownership

This is a target-owned contract specification, not a claim that a reusable shared connector framework is published. Provider-specific adapters remain optional and local until a shared repository exposes a versioned compatible API. This document defines data semantics before provider implementations.

## Contract principles

- Every record carries a tenant boundary, provider identity, source object identity, schema version, and provenance.
- Event time and ingestion time are separate, timezone-aware timestamps.
- Units, currency, timezone, and location identifiers are explicit; no silent unit conversion or ID inference.
- Source records are immutable observations. Corrections append a new version referencing the corrected source record; they do not overwrite history invisibly.
- Delivery is at-least-once. Consumers deduplicate using a stable idempotency key and support replay.
- No connector is allowed to perform autonomous writes in this phase.

## Canonical event envelope

| Field | Type | Required | Semantics |
|---|---|---:|---|
| `schema_version` | string | yes | Version of the canonical contract, initially `1.0.0`. |
| `tenant_id` | string | yes | Tenant boundary assigned by the owning integration, not inferred from payload. |
| `provider` | string | yes | ERP/WMS/MES provider identifier. |
| `source_object_type` | string | yes | Provider's original object/event type. |
| `source_object_id` | string | yes | Stable provider-native object ID. |
| `source_event_id` | string | conditional | Stable event ID when provider exposes one. |
| `event_type` | enum | yes | Canonical business event, never guessed from timestamp/name. |
| `event_time` | datetime | yes | When the business event occurred according to source semantics. |
| `ingested_at` | datetime | yes | When this system received the observation. |
| `source_timezone` | string | yes | IANA timezone or explicit UTC marker used by source. |
| `source_revision` | string | conditional | Provider revision/version/ETag where available. |
| `idempotency_key` | string | yes | Stable hash of tenant + provider + object/event identity + source revision. |
| `supersedes_event_id` | string | conditional | Prior event corrected by this observation. |
| `payload` | object | yes | Versioned domain payload. |
| `provenance` | object | yes | Source URI/reference, extraction job, connector version, mapping version, and content fingerprint. |

If the source does not expose a trustworthy event time, the connector must mark event-time quality as unknown and preserve the original source timestamp field; it must not silently substitute `ingested_at`.

## Canonical entities

### Product / SKU

Required: `tenant_id`, `sku_id`, `source_product_id`, `unit_of_measure`, `active_from`, `source_revision`.

Optional: GTIN, description, category, pack size, base-unit conversion, shelf-life days, handling class. Conversion factors must be explicit, positive, and versioned.

### Warehouse / Location

Required: `tenant_id`, `warehouse_id`, `source_location_id`, `timezone`, `active_from`.

Optional: parent location, location type, country/region, handling capabilities. A warehouse and a bin/location are different entity levels.

### Sales / Demand observation

Required: `tenant_id`, `event_time`, `sku_id`, `location_id`, `quantity`, `unit_of_measure`, `transaction_id`, `status`.

Optional: gross/net amount, currency, price, promotion ID, return/cancellation reference, channel. Returns and cancellations must be separate signed or typed events; they cannot be silently netted into gross demand. Sales are observed fulfilled transactions, not automatically unconstrained demand.

### Inventory snapshot

Required: `tenant_id`, `snapshot_time`, `sku_id`, `location_id`, `quantity_on_hand`, `unit_of_measure`, `source_revision`.

Optional but separately modeled: reserved, allocated, damaged, expired, blocked, quality-hold, and in-transit quantities. Snapshot semantics (physical count, book balance, available-to-promise) must be explicit. The same quantity cannot appear in multiple status buckets.

### Purchase order

Required: `tenant_id`, `po_id`, `source_po_id`, `supplier_id`, `sku_id`, `ordered_quantity`, `unit_of_measure`, `order_created_at`, `line_status`.

Optional: requested delivery time, confirmed delivery time, cancellation, line revision, price/currency. PO creation or requested delivery is not evidence of physical arrival.

### Shipment / Dispatch

Required: `tenant_id`, `shipment_id`, `po_line_id` or transfer-line reference, `dispatch_time`, `shipped_quantity`, `unit_of_measure`, `origin`, `destination`.

Optional: carrier, tracking ID, estimated arrival, transport lane. Dispatch time is not arrival time.

### Goods receipt recording

Required: `tenant_id`, `receipt_record_id`, `po_line_id` or shipment-line reference, `recorded_at`, `recorded_quantity`, `unit_of_measure`, `receipt_status`.

This records an ERP/WMS transaction. It does **not** by itself prove the physical arrival time or accepted quantity.

### Physical arrival and accepted receipt

Required when a source actually captures these facts: `tenant_id`, `arrival_event_id`, `shipment_id`, `physical_arrival_time`, `accepted_quantity`, `rejected_quantity`, `unit_of_measure`, `inspection_status`, `evidence_reference`.

If these facts are unavailable, they remain null/unknown. A connector must not derive physical arrival from goods-receipt recording time.

### Supplier / Lead-time observation

Required: `tenant_id`, `supplier_id`, `po_line_id`, `sku_id`, `order_created_at`, `physical_arrival_time`, `accepted_quantity`, `unit_of_measure`, `evidence_reference`.

A realized supplier lead time is only calculable when both trustworthy order-created and physical-arrival timestamps are present and semantically compatible. Partial receipt is line-level and quantity-aware; a first partial arrival and final accepted completion are distinct observations.

## Event type distinctions

The canonical event enum must preserve at least:

- `purchase_order.created`
- `purchase_order.confirmed`
- `purchase_order.line_cancelled`
- `shipment.dispatched`
- `shipment.estimated_arrival_updated`
- `goods_receipt.recorded`
- `goods_receipt.corrected`
- `shipment.physically_arrived`
- `goods_receipt.quantity_accepted`
- `goods_receipt.quantity_rejected`
- `inventory.snapshot_recorded`
- `inventory.adjusted`
- `sales.transaction_completed`
- `sales.transaction_returned`
- `sales.transaction_cancelled`
- `supplier.lead_time_observed`

These events are not interchangeable. In particular, PO confirmation, shipment dispatch, ERP receipt recording, physical arrival, and accepted quantity must never be collapsed into one generic "delivery" event.

## Connector interface

A provider adapter must implement:

1. Capability discovery: supported entities/events, history depth, source timestamp quality, and incremental cursor semantics.
2. Configuration validation: endpoint, tenant scope, requested entities, and provider-specific options without logging secrets.
3. Authentication injection: caller-supplied secret/token provider; credentials never appear in configuration dumps, logs, or artifacts.
4. Batch extraction: bounded page size, explicit pagination cursor, deterministic ordering, and checkpoint.
5. Incremental extraction: stable watermark plus overlap window; deduplicate by idempotency key.
6. Rate limiting: respect provider limits and retry-after metadata; bounded exponential backoff with jitter.
7. Cancellation and timeout: cooperative cancellation, per-request timeout, and bounded total operation time.
8. Health and diagnostics: structured provider errors, last successful cursor, lag, retry count, and source data-quality warnings.
9. Mapping and validation: reject malformed identities, timestamps, units, and impossible quantities; preserve rejected raw reference and reason.
10. Replay and correction: reprocess source revisions idempotently; correction events link to superseded records.

## Test matrix

- Missing tenant/source IDs; duplicate source event; duplicate delivery; same event with new source revision.
- Event time missing, timezone absent, ambiguous local time, event time later than ingestion time, and daylight-saving transition.
- Unknown unit/currency; incompatible unit conversion; negative quantity where forbidden; over-receipt and partial receipt.
- PO created but not dispatched; dispatched but not received; receipt recorded without physical arrival; physical arrival with partial acceptance.
- Pagination interruption, repeated page, expired cursor, provider 429/5xx, retry-after, timeout, cancellation, and replay.
- Tenant A credentials cannot read or write Tenant B data; secrets are redacted from errors/logs.
- Schema additive change, required-field removal, unknown enum, and provider mapping revision.

## Reference fixture adapter

The first target-owned implementation is an in-memory, read-only reference adapter:

- `CanonicalEventEnvelope` validates the versioned event envelope, timezone-aware ingestion/event timestamps, explicit trusted/unknown event-time quality, source timezone, provenance, immutable JSON payload, stable idempotency key, event-specific required payload fields, non-negative quantity fields, and correction references.
- `ReferenceFixtureConnector` exposes capability metadata and deterministic paginated extraction. Its opaque cursor is bound to tenant, provider, fixture fingerprint, and incremental watermark; a cursor cannot be reused across tenants/providers or changed fixtures.
- Incremental reads apply the configured overlap window. Duplicate delivery is deduplicated by idempotency key; a duplicate key with conflicting immutable content is rejected. Source revisions create distinct identities and can link to superseded events.
- Unknown source event time remains null with the raw source timestamp preserved. Ingestion time is never substituted for business event time; it is used only for deterministic ordering of unknown-time records.
- Event-specific required payload fields, non-negative quantity fields, timezone-aware ISO business timestamps, and correction references are validated. A realized supplier lead-time observation requires both order-created and physical-arrival timestamps plus accepted quantity and evidence reference. Dispatch, goods-receipt recording, physical arrival, and accepted receipt remain distinct canonical event types.

The fixture adapter deliberately has no network calls, credentials, write methods, provider-specific API mapping, rate limiting, retries, timeout/cancellation handling, or live health probes. It is contract/test infrastructure, not a production ERP/WMS/MES connector. Those capabilities must be implemented and contract-tested by each future provider adapter before operational use.

## Schema compatibility and migration

- Schema versions use semantic versioning. Patch revisions may clarify documentation or validation without changing accepted payload meaning; minor revisions may add optional fields or new event types; breaking required-field, identity, timestamp, or event-semantic changes require a new major schema version.
- Consumers must preserve unknown optional payload fields and raw source references. Unknown schema versions and unknown canonical event types are rejected rather than silently coerced.
- Provider mapping versions are independent from canonical schema versions and are recorded in provenance.
- A breaking migration requires an explicit dual-read/dual-write or backfill plan, a bounded compatibility window, fixtures for old and new versions, and a documented rollback. Historical source events are never silently reinterpreted in place.
- Idempotency identity is stable within a schema/mapping contract; any intentional identity change requires a migration note and replay/deduplication plan.

## Non-goals

No production credentials, live provider accounts, autonomous write-back, WMS dispatch, or customer data access is required to complete the contract. No claim is made that an ERP goods-receipt timestamp is physical arrival. The in-memory reference fixture is implemented and tested; live provider adapters and operational retry/rate-limit behavior remain separate, provider-specific work.
