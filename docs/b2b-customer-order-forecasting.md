# B2B customer/product order forecasting

This module adds a local, provider-neutral B2B event contract and a conservative customer/product forecasting baseline. It is not a CRM connector, sales automation tool, or order-placement system.

## Versioned event contract

`B2BOrderEvent` uses schema version `1.0` and preserves:
- Event ID/type, event time, ingestion time, and status.
- Customer/product and optional order identity.
- Quantity and explicit unit.
- Source ID and source version.
- Quote expiry and correction lineage.

Supported event types are inquiry, quotation, negotiation, confirmed order, cancellation, delivery, return, and correction. A negotiation requires a prior non-expired quotation. Confirmed orders anchor order lifecycle records; cancellation, delivery, and return events must reference an existing order line. Direct confirmed orders are permitted when upstream inquiry/quote history is unavailable.

Corrections are replacement snapshots. They preserve the original event time, carry a later ingestion time, and supersede the referenced event deterministically. Multiple corrections to one event resolve by ingestion time and event ID. A correction received after forecast origin cannot rewrite the historical view at that origin.

## Quantity and pipeline semantics

- Inquiry, quotation, and negotiation are pipeline signals, not realized demand.
- Confirmed order quantity is the booked order line.
- Cancellation reduces unfulfilled order quantity; a cancellation without quantity cancels the remaining quantity.
- Delivery reduces the remaining fulfillment quantity.
- Return quantity cannot exceed previously delivered net quantity.
- Partial delivery and partial return preserve the remaining balance.
- Quote status and expiry determine whether a pipeline signal remains active at forecast origin.
- Units must remain consistent within an order line. Invalid lifecycle transitions fail closed.

`summarize_order_lines` returns confirmed, cancelled, delivered, returned, net order, net delivered, and remaining-to-deliver quantities.

## Point-in-time forecasting

`effective_events_as_of(events, origin)` includes an event only when both `event_time <= origin` and `ingested_at <= origin`. Late-arriving records are excluded even when their event time is earlier. Corrections are applied only after they are available at the origin.

`forecast_customer_product_demand` estimates:
- Next-order probability within the requested horizon.
- Expected next-order timing.
- Expected product quantity where product history supports it.
- Product share of the customer's historical order incidence.
- History cohort, fallback level, abstention reason, active pipeline signals, and exact feature-event IDs.

The baseline uses a Beta-smoothed empirical conditional inter-arrival estimate. When product history is short but customer order cadence is sufficient, it scales the customer-level probability by the product's historical order-incidence share. It abstains when no comparable at-risk intervals or customer history support a probability. It does not convert inquiries or quotes into demand.

This is a deterministic baseline, not a claim of production calibration. Use chronological holdouts and the reported Brier score / expected calibration error before considering a fitted calibration layer.

## Evaluation

`evaluate_b2b_forecasts` runs rolling-origin holdouts. For each origin, features are built only from records available by that origin; future confirmed orders are used only as labels within the evaluation horizon. The evaluator asserts that referenced feature event IDs were visible at the origin.

Probability calibration, timing MAE, and next-confirmed-order quantity MAE/WAPE are reported separately, overall and by history cohort. The volume target is the first net confirmed order in the horizon, not the sum of all orders in the horizon. Abstention rate and calibration bins are also reported. Product-history cohorts are `established`, `short_history`, and `zero_history`.

## Example

```python
from datetime import UTC, datetime

from demand_forecast_kit import (
    B2BOrderEvent,
    forecast_customer_product_demand,
)

events = [
    B2BOrderEvent(
        event_id="order-001",
        event_type="confirmed_order",
        event_time=datetime(2026, 1, 1, tzinfo=UTC),
        ingested_at=datetime(2026, 1, 1, tzinfo=UTC),
        status="confirmed",
        customer_id="customer-001",
        product_id="product-001",
        order_id="order-001",
        quantity=12,
        unit="cases",
        source_id="erp-export",
        source_version="2026-01",
    ),
    # Add further confirmed orders and optional pipeline/lifecycle events.
]

forecast = forecast_customer_product_demand(
    events,
    "customer-001",
    "product-001",
    forecast_origin=datetime(2026, 1, 2, tzinfo=UTC),
    horizon_days=30,
)
```

## Evidence boundary

Public tests use synthetic identifiers and fixed event streams only. They validate software behavior, not real customer behavior, probability calibration, forecast accuracy, or commercial performance. Real-world use requires authorized customer event history, explicit unit semantics, source lineage, chronological holdouts, and cohort-level evaluation. No customer data is bundled in this repository.
