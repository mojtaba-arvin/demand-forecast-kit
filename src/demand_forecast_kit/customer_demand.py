"""Point-in-time B2B customer/product order forecasting.

Pipeline signals are kept separate from confirmed orders. The deterministic
baseline abstains when customer history cannot support a probability estimate;
it does not claim production calibration or causal pipeline conversion.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from math import fsum, isfinite
from statistics import median
from typing import Literal, cast

B2B_EVENT_SCHEMA_VERSION = "1.0"
B2B_FORECAST_SCHEMA_VERSION = "1.0"
B2B_MODEL_VERSION = "1.0"

B2BEventType = Literal[
    "inquiry",
    "quotation",
    "negotiation",
    "confirmed_order",
    "cancellation",
    "delivery",
    "return",
    "correction",
]
_PIPELINE_TYPES = {"inquiry", "quotation", "negotiation"}
_ORDER_TYPES = {"confirmed_order", "cancellation", "delivery", "return"}
_EVENT_TYPES = _PIPELINE_TYPES | _ORDER_TYPES | {"correction"}
_ORDER_STATUSES = {
    "inquiry": {"open", "qualified", "rejected", "closed"},
    "quotation": {"open", "accepted", "rejected", "expired"},
    "negotiation": {"open", "accepted", "rejected"},
    "confirmed_order": {"confirmed"},
    "cancellation": {"partial", "cancelled"},
    "delivery": {"partial", "delivered"},
    "return": {"partial", "returned"},
    "correction": {"corrected"},
}


def _timestamp(value: datetime, field: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field} must be a timezone-aware datetime")
    return value.astimezone(UTC)


def _parse_origin(value: datetime | str) -> datetime:
    if isinstance(value, datetime):
        return _timestamp(value, "forecast_origin")
    if not isinstance(value, str) or not value.strip():
        raise ValueError("forecast_origin must be a timezone-aware ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError("forecast_origin must be a valid ISO-8601 timestamp") from error
    return _timestamp(parsed, "forecast_origin")


def _format_timestamp(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _nonblank(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-blank string")
    return value.strip()


@dataclass(frozen=True, slots=True)
class B2BOrderEvent:
    """Versioned source event with event-time and ingestion-time lineage."""

    event_id: str
    event_type: B2BEventType
    event_time: datetime
    ingested_at: datetime
    status: str
    customer_id: str
    product_id: str
    source_id: str
    source_version: str
    quantity: float | None = None
    unit: str | None = None
    order_id: str | None = None
    quote_expires_at: datetime | None = None
    correction_of_event_id: str | None = None
    replacement_event_type: str | None = None
    replacement_status: str | None = None

    def __post_init__(self) -> None:
        for field in (
            "event_id",
            "customer_id",
            "product_id",
            "source_id",
            "source_version",
            "status",
        ):
            object.__setattr__(self, field, _nonblank(getattr(self, field), field))
        if self.event_type not in _EVENT_TYPES:
            raise ValueError(f"unsupported B2B event type: {self.event_type!r}")
        if self.status not in _ORDER_STATUSES[self.event_type]:
            raise ValueError(f"unsupported status {self.status!r} for {self.event_type}")
        event_time = _timestamp(self.event_time, "event_time")
        ingested_at = _timestamp(self.ingested_at, "ingested_at")
        if ingested_at < event_time:
            raise ValueError("ingested_at cannot precede event_time")
        object.__setattr__(self, "event_time", event_time)
        object.__setattr__(self, "ingested_at", ingested_at)

        if self.quantity is not None:
            try:
                quantity = float(self.quantity)
            except (TypeError, ValueError) as error:
                raise ValueError("quantity must be finite and positive when supplied") from error
            if isinstance(self.quantity, bool) or not isfinite(quantity) or quantity <= 0.0:
                raise ValueError("quantity must be finite and positive when supplied")
            object.__setattr__(self, "quantity", quantity)
            if self.unit is None:
                raise ValueError("quantity requires an explicit unit")
        if self.unit is not None:
            object.__setattr__(self, "unit", _nonblank(self.unit, "unit"))
        if self.event_type in _ORDER_TYPES and not self.order_id:
            raise ValueError(f"{self.event_type} requires order_id")
        if self.order_id is not None:
            object.__setattr__(self, "order_id", _nonblank(self.order_id, "order_id"))
        if self.event_type in {"confirmed_order", "delivery", "return"} and self.quantity is None:
            raise ValueError(f"{self.event_type} requires a positive quantity")
        if self.event_type == "quotation":
            if self.quote_expires_at is not None:
                expiry = _timestamp(self.quote_expires_at, "quote_expires_at")
                object.__setattr__(self, "quote_expires_at", expiry)
                if self.status == "expired" and expiry > event_time:
                    raise ValueError("expired quotation must expire at or before event_time")
                if self.status in {"open", "accepted"} and expiry <= event_time:
                    raise ValueError("open quotation must expire after event_time")
            elif self.status == "expired":
                raise ValueError("expired quotation requires quote_expires_at")
        elif self.quote_expires_at is not None:
            raise ValueError("quote_expires_at is only valid for quotation events")

        if self.event_type == "correction":
            object.__setattr__(
                self,
                "correction_of_event_id",
                _nonblank(self.correction_of_event_id, "correction_of_event_id"),
            )
            if self.replacement_event_type is not None:
                object.__setattr__(
                    self,
                    "replacement_event_type",
                    _nonblank(self.replacement_event_type, "replacement_event_type"),
                )
            if self.replacement_status is not None:
                object.__setattr__(
                    self,
                    "replacement_status",
                    _nonblank(self.replacement_status, "replacement_status"),
                )
            if self.replacement_event_type not in (_EVENT_TYPES - {"correction"}):
                raise ValueError("correction requires a valid replacement_event_type")
            allowed = _ORDER_STATUSES[self.replacement_event_type]
            if self.replacement_status not in allowed:
                raise ValueError("correction requires a valid replacement_status")
            if self.replacement_event_type in _ORDER_TYPES and not self.order_id:
                raise ValueError("order-event corrections require order_id")
        elif any(
            value is not None
            for value in (
                self.correction_of_event_id,
                self.replacement_event_type,
                self.replacement_status,
            )
        ):
            raise ValueError("correction fields are only valid for correction events")

    def to_dict(self) -> dict[str, object]:
        """Return a deterministic JSON-compatible source record."""
        return {
            "schema_version": B2B_EVENT_SCHEMA_VERSION,
            "event_id": self.event_id,
            "event_type": self.event_type,
            "event_time": _format_timestamp(self.event_time),
            "ingested_at": _format_timestamp(self.ingested_at),
            "status": self.status,
            "customer_id": self.customer_id,
            "product_id": self.product_id,
            "source_id": self.source_id,
            "source_version": self.source_version,
            "quantity": self.quantity,
            "unit": self.unit,
            "order_id": self.order_id,
            "quote_expires_at": (
                _format_timestamp(self.quote_expires_at)
                if self.quote_expires_at is not None
                else None
            ),
            "correction_of_event_id": self.correction_of_event_id,
            "replacement_event_type": self.replacement_event_type,
            "replacement_status": self.replacement_status,
        }


@dataclass(frozen=True, slots=True)
class OrderLineLedger:
    """Deterministic order, cancellation, fulfillment, and return reconciliation."""

    customer_id: str
    product_id: str
    order_id: str
    order_time: datetime
    unit: str
    confirmed_quantity: float
    cancelled_quantity: float
    delivered_quantity: float
    returned_quantity: float
    net_order_quantity: float
    net_delivered_quantity: float
    remaining_to_deliver: float


@dataclass(frozen=True, slots=True)
class B2BCustomerForecast:
    """Auditable next-order forecast for one customer/product at one origin."""

    schema_version: str
    model_version: str
    customer_id: str
    product_id: str
    forecast_origin: str
    horizon_days: int
    probability: float | None
    expected_next_order_at: str | None
    expected_quantity: float | None
    unit: str | None
    product_mix_share: float | None
    history_count: int
    customer_order_count: int
    cohort: str
    fallback_level: str | None
    abstained: bool
    reason: str
    pipeline_signal_count: int
    pipeline_event_ids: tuple[str, ...]
    feature_event_ids: tuple[str, ...]
    feature_max_event_time: str | None
    feature_max_ingested_at: str | None


@dataclass(frozen=True, slots=True)
class CalibrationBin:
    lower_bound: float
    upper_bound: float
    count: int
    mean_probability: float
    observed_rate: float


@dataclass(frozen=True, slots=True)
class B2BForecastMetrics:
    sample_count: int
    scored_count: int
    positive_count: int
    abstained_count: int
    abstention_rate: float
    brier_score: float | None
    expected_calibration_error: float | None
    timing_mae_days: float | None
    volume_mae: float | None
    volume_wape: float | None
    calibration_bins: tuple[CalibrationBin, ...]


@dataclass(frozen=True, slots=True)
class B2BEvaluationReport:
    schema_version: str
    model_version: str
    horizon_days: int
    origin_count: int
    overall: B2BForecastMetrics
    by_cohort: Mapping[str, B2BForecastMetrics]


def _apply_corrections(events: Sequence[B2BOrderEvent]) -> tuple[B2BOrderEvent, ...]:
    active = {event.event_id: event for event in events if event.event_type != "correction"}
    aliases: dict[str, str] = {}
    corrections = sorted(
        (event for event in events if event.event_type == "correction"),
        key=lambda item: (item.ingested_at, item.event_id),
    )
    for correction in corrections:
        assert correction.correction_of_event_id is not None
        target_id = aliases.get(
            correction.correction_of_event_id, correction.correction_of_event_id
        )
        target = active.get(target_id)
        if target is None:
            raise ValueError(
                f"correction {correction.event_id} references an unavailable target event"
            )
        if (
            target.customer_id != correction.customer_id
            or target.product_id != correction.product_id
        ):
            raise ValueError("correction cannot change customer_id or product_id")
        if target.event_time != correction.event_time:
            raise ValueError("correction event_time must preserve the original event_time")
        replacement = replace(
            target,
            event_id=correction.event_id,
            event_type=cast(B2BEventType, correction.replacement_event_type),
            event_time=target.event_time,
            ingested_at=correction.ingested_at,
            status=cast(str, correction.replacement_status),
            quantity=correction.quantity if correction.quantity is not None else target.quantity,
            unit=correction.unit if correction.unit is not None else target.unit,
            order_id=correction.order_id if correction.order_id is not None else target.order_id,
            quote_expires_at=(
                correction.quote_expires_at
                if correction.quote_expires_at is not None
                else target.quote_expires_at
            ),
            source_id=correction.source_id,
            source_version=correction.source_version,
            correction_of_event_id=None,
            replacement_event_type=None,
            replacement_status=None,
        )
        del active[target_id]
        active[correction.event_id] = replacement
        for original_id, current_id in tuple(aliases.items()):
            if current_id == target_id:
                aliases[original_id] = correction.event_id
        aliases[correction.correction_of_event_id] = correction.event_id
    return tuple(
        sorted(active.values(), key=lambda item: (item.event_time, item.ingested_at, item.event_id))
    )


def _order_ledgers(events: Sequence[B2BOrderEvent]) -> tuple[OrderLineLedger, ...]:
    confirmed: dict[tuple[str, str, str], B2BOrderEvent] = {}
    lifecycle: dict[tuple[str, str, str], list[B2BOrderEvent]] = defaultdict(list)
    for event in events:
        if event.event_type == "confirmed_order":
            key = (event.customer_id, event.product_id, str(event.order_id))
            if key in confirmed:
                raise ValueError("duplicate confirmed order line; use a correction event")
            confirmed[key] = event
            lifecycle[key].append(event)
        elif event.event_type in {"cancellation", "delivery", "return"}:
            key = (event.customer_id, event.product_id, str(event.order_id))
            lifecycle[key].append(event)

    ledgers: list[OrderLineLedger] = []
    for key, order in confirmed.items():
        events_for_order = sorted(
            lifecycle[key], key=lambda item: (item.event_time, item.ingested_at, item.event_id)
        )
        confirmed_quantity = float(order.quantity or 0.0)
        remaining = confirmed_quantity
        delivered = 0.0
        cancelled = 0.0
        returned = 0.0
        lifecycle_events = sorted(
            (item for item in events_for_order if item.event_type != "confirmed_order"),
            key=lambda item: (item.event_time, item.ingested_at, item.event_id),
        )
        for event in lifecycle_events:
            if event.event_time < order.event_time:
                raise ValueError("order lifecycle event cannot precede confirmed_order")
            if event.quantity is not None and event.unit != order.unit:
                raise ValueError("order lifecycle quantities must use the confirmed-order unit")
            if event.event_type == "cancellation":
                quantity = remaining if event.quantity is None else float(event.quantity)
                if quantity > remaining + 1e-9:
                    raise ValueError("cancellation quantity exceeds unfulfilled order quantity")
                if event.status == "cancelled" and abs(quantity - remaining) > 1e-9:
                    raise ValueError("cancelled status must cancel the full remaining quantity")
                if event.status == "partial" and quantity >= remaining - 1e-9:
                    raise ValueError(
                        "partial cancellation must leave a positive remaining quantity"
                    )
                remaining -= quantity
                cancelled += quantity
            elif event.event_type == "delivery":
                quantity = float(event.quantity or 0.0)
                if quantity > remaining + 1e-9:
                    raise ValueError("delivery quantity exceeds remaining order quantity")
                if event.status == "delivered" and abs(quantity - remaining) > 1e-9:
                    raise ValueError("delivered status must fulfill the full remaining quantity")
                if event.status == "partial" and quantity >= remaining - 1e-9:
                    raise ValueError("partial delivery must leave a positive remaining quantity")
                remaining -= quantity
                delivered += quantity
            elif event.event_type == "return":
                quantity = float(event.quantity or 0.0)
                if quantity > delivered - returned + 1e-9:
                    raise ValueError("return quantity exceeds previously delivered quantity")
                if event.status == "returned" and abs(quantity - (delivered - returned)) > 1e-9:
                    raise ValueError("returned status must return all previously delivered units")
                if event.status == "partial" and quantity >= delivered - returned - 1e-9:
                    raise ValueError("partial return must leave a positive net delivered quantity")
                returned += quantity
        if not isfinite(remaining) or remaining < -1e-9:
            raise ValueError("order lifecycle produced an invalid remaining quantity")
        ledgers.append(
            OrderLineLedger(
                customer_id=order.customer_id,
                product_id=order.product_id,
                order_id=str(order.order_id),
                order_time=order.event_time,
                unit=str(order.unit),
                confirmed_quantity=confirmed_quantity,
                cancelled_quantity=cancelled,
                delivered_quantity=delivered,
                returned_quantity=returned,
                net_order_quantity=max(0.0, confirmed_quantity - cancelled),
                net_delivered_quantity=max(0.0, delivered - returned),
                remaining_to_deliver=max(0.0, remaining),
            )
        )
    for event in events:
        if event.event_type in {"cancellation", "delivery", "return"}:
            key = (event.customer_id, event.product_id, str(event.order_id))
            if key not in confirmed:
                raise ValueError(f"{event.event_type} requires a prior confirmed_order")
    return tuple(
        sorted(ledgers, key=lambda item: (item.order_time, item.order_id, item.product_id))
    )


def validate_event_stream(events: Sequence[B2BOrderEvent]) -> tuple[B2BOrderEvent, ...]:
    """Validate identities, corrections, order transitions, and quantity conservation."""
    if not events:
        return ()
    ids = [event.event_id for event in events]
    if len(set(ids)) != len(ids):
        raise ValueError("event_id values must be unique")
    by_id = {event.event_id: event for event in events}
    for event in events:
        if event.event_type == "correction":
            assert event.correction_of_event_id is not None
            target = by_id.get(event.correction_of_event_id)
            if target is None or target.event_type == "correction":
                raise ValueError("correction must reference an existing non-correction event")
            if target.ingested_at > event.ingested_at:
                raise ValueError("correction cannot be ingested before its target event")
            if target.event_time != event.event_time:
                raise ValueError("correction event_time must preserve the original event_time")
            if target.customer_id != event.customer_id or target.product_id != event.product_id:
                raise ValueError("correction cannot change customer_id or product_id")
    effective = _apply_corrections(events)
    quotes: dict[tuple[str, str], list[B2BOrderEvent]] = defaultdict(list)
    for event in effective:
        if event.event_type == "quotation":
            quotes[(event.customer_id, event.product_id)].append(event)
        elif event.event_type == "negotiation":
            eligible_quotes = [
                quote
                for quote in quotes[(event.customer_id, event.product_id)]
                if quote.status in {"open", "accepted"}
                and (quote.quote_expires_at is None or quote.quote_expires_at > event.event_time)
            ]
            if not eligible_quotes:
                raise ValueError("negotiation requires a non-expired prior quotation")
    _order_ledgers(effective)
    return effective


def effective_events_as_of(
    events: Sequence[B2BOrderEvent], forecast_origin: datetime | str
) -> tuple[B2BOrderEvent, ...]:
    """Return only records known by origin; late-arriving events and corrections stay out."""
    origin = _parse_origin(forecast_origin)
    visible = tuple(
        event for event in events if event.event_time <= origin and event.ingested_at <= origin
    )
    return validate_event_stream(visible)


def summarize_order_lines(events: Sequence[B2BOrderEvent]) -> tuple[OrderLineLedger, ...]:
    """Return net confirmed, cancelled, delivered, returned, and outstanding quantities."""
    effective = validate_event_stream(events)
    return _order_ledgers(effective)


@dataclass(frozen=True, slots=True)
class _OrderRecord:
    customer_id: str
    product_id: str
    order_id: str
    order_time: datetime
    quantity: float
    unit: str


def _confirmed_order_records(
    events: Sequence[B2BOrderEvent], customer_id: str, product_id: str
) -> tuple[_OrderRecord, ...]:
    ledgers = _order_ledgers(events)
    units = {
        (event.customer_id, event.product_id, str(event.order_id)): str(event.unit)
        for event in events
        if event.event_type == "confirmed_order"
    }
    return tuple(
        _OrderRecord(
            customer_id=item.customer_id,
            product_id=item.product_id,
            order_id=item.order_id,
            order_time=item.order_time,
            quantity=item.net_order_quantity,
            unit=units[(item.customer_id, item.product_id, item.order_id)],
        )
        for item in ledgers
        if item.customer_id == customer_id
        and item.product_id == product_id
        and item.net_order_quantity > 0.0
    )


def _customer_order_dates(
    events: Sequence[B2BOrderEvent], customer_id: str
) -> tuple[tuple[str, datetime], ...]:
    by_order: dict[str, datetime] = {}
    for ledger in _order_ledgers(events):
        if ledger.customer_id == customer_id and ledger.net_order_quantity > 0.0:
            current = by_order.get(ledger.order_id)
            if current is None or ledger.order_time < current:
                by_order[ledger.order_id] = ledger.order_time
    return tuple(sorted(by_order.items(), key=lambda item: (item[1], item[0])))


def _intervals(dates: Sequence[datetime]) -> tuple[float, ...]:
    ordered = sorted(dates)
    return tuple(
        (right - left).total_seconds() / 86400.0
        for left, right in zip(ordered, ordered[1:], strict=False)
    )


def _conditional_probability(
    intervals: Sequence[float], age_days: float, horizon_days: int
) -> float | None:
    at_risk = [interval for interval in intervals if interval > age_days]
    if not at_risk:
        return None
    successes = sum(interval <= age_days + horizon_days for interval in at_risk)
    return (successes + 1.0) / (len(at_risk) + 2.0)


def _expected_next_time(
    origin: datetime, intervals: Sequence[float], age_days: float
) -> datetime | None:
    remaining = [max(0.0, interval - age_days) for interval in intervals if interval > age_days]
    if not remaining:
        return None
    return origin + timedelta(days=median(remaining))


def _active_pipeline_events(
    events: Sequence[B2BOrderEvent],
    customer_id: str,
    product_id: str,
    origin: datetime,
) -> tuple[B2BOrderEvent, ...]:
    active: list[B2BOrderEvent] = []
    for event in events:
        if (
            event.customer_id != customer_id
            or event.product_id != product_id
            or event.event_type not in _PIPELINE_TYPES
        ):
            continue
        if event.status not in {"open", "qualified", "accepted"}:
            continue
        if event.event_type == "quotation" and (
            event.quote_expires_at is not None and event.quote_expires_at <= origin
        ):
            continue
        active.append(event)
    return tuple(active)


def forecast_customer_product_demand(
    events: Sequence[B2BOrderEvent],
    customer_id: str,
    product_id: str,
    *,
    forecast_origin: datetime | str,
    horizon_days: int,
    min_history_orders: int = 3,
) -> B2BCustomerForecast:
    """Forecast next-order probability, timing, and volume without pipeline leakage."""
    customer_id = _nonblank(customer_id, "customer_id")
    product_id = _nonblank(product_id, "product_id")
    origin = _parse_origin(forecast_origin)
    if type(horizon_days) is not int or horizon_days < 1:
        raise ValueError("horizon_days must be a positive integer")
    if type(min_history_orders) is not int or min_history_orders < 3:
        raise ValueError("min_history_orders must be an integer of at least three")

    visible = effective_events_as_of(events, origin)
    pipeline = _active_pipeline_events(visible, customer_id, product_id, origin)
    product_orders = _confirmed_order_records(visible, customer_id, product_id)
    customer_dates = _customer_order_dates(visible, customer_id)
    customer_order_ids = {order_id for order_id, _ in customer_dates}
    product_order_ids = {item.order_id for item in product_orders}
    product_mix_share = (
        len(product_order_ids & customer_order_ids) / len(customer_order_ids)
        if customer_order_ids
        else None
    )

    history_count = len(product_orders)
    customer_order_count = len(customer_dates)
    cohort = (
        "established"
        if history_count >= min_history_orders
        else "short_history"
        if history_count > 0
        else "zero_history"
    )
    fallback_level: str | None = None
    probability: float | None = None
    expected_next: datetime | None = None
    expected_quantity: float | None = (
        median(item.quantity for item in product_orders) if product_orders else None
    )
    unit = product_orders[-1].unit if product_orders else None
    reason = "insufficient point-in-time customer/product order history; abstain"
    abstained = True

    if history_count >= min_history_orders:
        order_dates = [item.order_time for item in product_orders]
        intervals = _intervals(order_dates)
        age_days = max(0.0, (origin - order_dates[-1]).total_seconds() / 86400.0)
        probability = _conditional_probability(intervals, age_days, horizon_days)
        expected_next = _expected_next_time(origin, intervals, age_days)
        if probability is not None:
            abstained = False
            reason = "customer/product renewal history supports an empirical baseline"
        else:
            reason = (
                "no comparable historical intervals remain at risk at forecast_origin; "
                "abstain from next-order probability"
            )
    elif customer_order_count >= min_history_orders and product_mix_share:
        customer_order_times = [order_time for _, order_time in customer_dates]
        intervals = _intervals(customer_order_times)
        age_days = max(0.0, (origin - customer_order_times[-1]).total_seconds() / 86400.0)
        customer_probability = _conditional_probability(intervals, age_days, horizon_days)
        expected_next = _expected_next_time(origin, intervals, age_days)
        if customer_probability is not None:
            probability = min(1.0, customer_probability * product_mix_share)
            fallback_level = "customer_history"
            abstained = False
            reason = (
                "product history is short; probability and timing use customer-level "
                "order cadence scaled by historical product mix"
            )

    feature_events = tuple(
        event
        for event in visible
        if event.customer_id == customer_id
        and event.product_id == product_id
        and event.event_type in {"confirmed_order", "cancellation"}
    )
    feature_event_ids = tuple(item.event_id for item in feature_events)
    pipeline_ids = tuple(item.event_id for item in pipeline)
    if not product_orders and pipeline:
        reason = (
            "pipeline signals are present but are not realized demand; "
            "no confirmed-order history supports a probability estimate"
        )
    if expected_quantity is None:
        reason += "; volume forecast unavailable without product order quantities"

    return B2BCustomerForecast(
        schema_version=B2B_FORECAST_SCHEMA_VERSION,
        model_version=B2B_MODEL_VERSION,
        customer_id=customer_id,
        product_id=product_id,
        forecast_origin=_format_timestamp(origin),
        horizon_days=horizon_days,
        probability=probability,
        expected_next_order_at=(
            _format_timestamp(expected_next) if expected_next is not None else None
        ),
        expected_quantity=expected_quantity,
        unit=unit,
        product_mix_share=product_mix_share,
        history_count=history_count,
        customer_order_count=customer_order_count,
        cohort=cohort,
        fallback_level=fallback_level,
        abstained=abstained,
        reason=reason,
        pipeline_signal_count=len(pipeline),
        pipeline_event_ids=pipeline_ids,
        feature_event_ids=feature_event_ids,
        feature_max_event_time=(
            max(_format_timestamp(item.event_time) for item in feature_events)
            if feature_events
            else None
        ),
        feature_max_ingested_at=(
            max(_format_timestamp(item.ingested_at) for item in feature_events)
            if feature_events
            else None
        ),
    )


def _metric_set(
    forecasts: Sequence[tuple[B2BCustomerForecast, int, float, datetime | None]],
) -> B2BForecastMetrics:
    sample_count = len(forecasts)
    abstained_count = sum(forecast.abstained for forecast, _, _, _ in forecasts)
    scored = [
        (forecast, outcome, volume, actual_time)
        for forecast, outcome, volume, actual_time in forecasts
        if forecast.probability is not None
    ]
    brier = (
        fsum((float(forecast.probability) - outcome) ** 2 for forecast, outcome, _, _ in scored)
        / len(scored)
        if scored
        else None
    )
    bins: list[CalibrationBin] = []
    for index in range(5):
        lower = index / 5.0
        upper = (index + 1) / 5.0
        items = [
            (forecast, outcome)
            for forecast, outcome, _, _ in scored
            if lower <= float(forecast.probability) < upper
            or (index == 4 and float(forecast.probability) == 1.0)
        ]
        if items:
            bins.append(
                CalibrationBin(
                    lower_bound=lower,
                    upper_bound=upper,
                    count=len(items),
                    mean_probability=fsum(float(item[0].probability) for item in items)
                    / len(items),
                    observed_rate=sum(item[1] for item in items) / len(items),
                )
            )
    ece = (
        fsum(
            item.count / len(scored) * abs(item.mean_probability - item.observed_rate)
            for item in bins
        )
        if scored
        else None
    )
    timing_errors = [
        abs((forecast_time - actual_time).total_seconds() / 86400.0)
        for forecast, outcome, _, actual_time in forecasts
        if outcome == 1 and forecast.expected_next_order_at is not None and actual_time is not None
        for forecast_time in [
            datetime.fromisoformat(forecast.expected_next_order_at.replace("Z", "+00:00"))
        ]
    ]
    volume_scored = [
        (forecast, volume)
        for forecast, outcome, volume, _ in forecasts
        if outcome == 1 and forecast.expected_quantity is not None
    ]
    volume_errors = [
        abs(float(forecast.expected_quantity) - volume) for forecast, volume in volume_scored
    ]
    actual_volume = fsum(volume for _, volume in volume_scored)
    volume_wape = (
        fsum(volume_errors) / actual_volume if actual_volume > 0.0 and volume_errors else None
    )
    return B2BForecastMetrics(
        sample_count=sample_count,
        scored_count=len(scored),
        positive_count=sum(outcome for _, outcome, _, _ in forecasts),
        abstained_count=abstained_count,
        abstention_rate=abstained_count / sample_count if sample_count else 0.0,
        brier_score=brier,
        expected_calibration_error=ece,
        timing_mae_days=fsum(timing_errors) / len(timing_errors) if timing_errors else None,
        volume_mae=fsum(volume_errors) / len(volume_errors) if volume_errors else None,
        volume_wape=volume_wape,
        calibration_bins=tuple(bins),
    )


def evaluate_b2b_forecasts(
    events: Sequence[B2BOrderEvent],
    forecast_origins: Sequence[datetime | str],
    *,
    horizon_days: int,
    min_history_orders: int = 3,
) -> B2BEvaluationReport:
    """Run rolling-origin holdouts; future events are labels only, never features."""
    if type(horizon_days) is not int or horizon_days < 1:
        raise ValueError("horizon_days must be a positive integer")
    origins = tuple(sorted({_parse_origin(item) for item in forecast_origins}))
    if not origins:
        raise ValueError("at least one forecast origin is required")
    samples: list[tuple[B2BCustomerForecast, int, float, datetime | None]] = []
    by_cohort: dict[str, list[tuple[B2BCustomerForecast, int, float, datetime | None]]] = (
        defaultdict(list)
    )

    for origin in origins:
        visible = effective_events_as_of(events, origin)
        keys = sorted(
            {
                (event.customer_id, event.product_id)
                for event in visible
                if event.event_type in _PIPELINE_TYPES | {"confirmed_order"}
            }
        )
        evaluation_end = origin + timedelta(days=horizon_days)
        label_events = effective_events_as_of(events, evaluation_end)
        for customer_id, product_id in keys:
            forecast = forecast_customer_product_demand(
                events,
                customer_id,
                product_id,
                forecast_origin=origin,
                horizon_days=horizon_days,
                min_history_orders=min_history_orders,
            )
            future_orders = tuple(
                item
                for item in _confirmed_order_records(label_events, customer_id, product_id)
                if origin < item.order_time <= evaluation_end
            )
            next_order = min(
                future_orders,
                key=lambda item: (item.order_time, item.order_id),
                default=None,
            )
            actual_time = next_order.order_time if next_order is not None else None
            actual_volume = next_order.quantity if next_order is not None else 0.0
            outcome = int(next_order is not None)
            sample = (forecast, outcome, actual_volume, actual_time)
            samples.append(sample)
            by_cohort[forecast.cohort].append(sample)

            feature_lookup = {
                item.event_id: item
                for item in visible
                if item.event_id in forecast.feature_event_ids
            }
            if len(feature_lookup) != len(forecast.feature_event_ids):
                raise ValueError("forecast references a feature event unavailable at origin")
            if any(
                item.event_time > origin or item.ingested_at > origin
                for item in feature_lookup.values()
            ):
                raise ValueError("future or late-arriving event leaked into forecast features")

    return B2BEvaluationReport(
        schema_version=B2B_FORECAST_SCHEMA_VERSION,
        model_version=B2B_MODEL_VERSION,
        horizon_days=horizon_days,
        origin_count=len(origins),
        overall=_metric_set(samples),
        by_cohort={cohort: _metric_set(items) for cohort, items in sorted(by_cohort.items())},
    )
