from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from demand_forecast_kit.customer_demand import (
    B2BOrderEvent,
    effective_events_as_of,
    evaluate_b2b_forecasts,
    forecast_customer_product_demand,
    summarize_order_lines,
    validate_event_stream,
)

BASE = datetime(2026, 1, 1, tzinfo=UTC)


def event(
    event_id: str,
    event_type: str,
    day: int,
    *,
    customer_id: str = "customer-001",
    product_id: str = "product-001",
    status: str | None = None,
    quantity: float | None = None,
    unit: str | None = None,
    order_id: str | None = None,
    ingested_day: int | None = None,
    quote_expires_day: int | None = None,
    correction_of_event_id: str | None = None,
    replacement_event_type: str | None = None,
    replacement_status: str | None = None,
) -> B2BOrderEvent:
    defaults = {
        "inquiry": "open",
        "quotation": "open",
        "negotiation": "open",
        "confirmed_order": "confirmed",
        "cancellation": "partial",
        "delivery": "partial",
        "return": "partial",
        "correction": "corrected",
    }
    return B2BOrderEvent(
        event_id=event_id,
        event_type=event_type,  # type: ignore[arg-type]
        event_time=BASE + timedelta(days=day),
        ingested_at=BASE + timedelta(days=ingested_day if ingested_day is not None else day),
        status=status or defaults[event_type],
        customer_id=customer_id,
        product_id=product_id,
        source_id="synthetic-fixture",
        source_version="1",
        quantity=quantity,
        unit=unit,
        order_id=order_id,
        quote_expires_at=(
            BASE + timedelta(days=quote_expires_day)
            if quote_expires_day is not None
            else None
        ),
        correction_of_event_id=correction_of_event_id,
        replacement_event_type=replacement_event_type,
        replacement_status=replacement_status,
    )


def confirmed(event_id: str, day: int, quantity: float, order_id: str) -> B2BOrderEvent:
    return event(
        event_id,
        "confirmed_order",
        day,
        quantity=quantity,
        unit="cases",
        order_id=order_id,
    )


def test_order_ledger_reconciles_cancellation_partial_delivery_and_return() -> None:
    events = [
        confirmed("order", 1, 10.0, "order-1"),
        event(
            "cancel",
            "cancellation",
            2,
            quantity=2.0,
            unit="cases",
            order_id="order-1",
            status="partial",
        ),
        event(
            "delivery",
            "delivery",
            3,
            quantity=5.0,
            unit="cases",
            order_id="order-1",
            status="partial",
        ),
        event(
            "return",
            "return",
            4,
            quantity=1.0,
            unit="cases",
            order_id="order-1",
            status="partial",
        ),
    ]

    ledger = summarize_order_lines(events)[0]

    assert ledger.confirmed_quantity == 10.0
    assert ledger.cancelled_quantity == 2.0
    assert ledger.net_order_quantity == 8.0
    assert ledger.delivered_quantity == 5.0
    assert ledger.returned_quantity == 1.0
    assert ledger.net_delivered_quantity == 4.0
    assert ledger.remaining_to_deliver == 3.0


def test_order_ledger_rejects_overdelivery_and_return_before_delivery() -> None:
    with pytest.raises(ValueError, match="delivery quantity exceeds"):
        summarize_order_lines(
            [
                confirmed("order", 1, 5.0, "order-1"),
                event(
                    "delivery",
                    "delivery",
                    2,
                    quantity=6.0,
                    unit="cases",
                    order_id="order-1",
                    status="delivered",
                ),
            ]
        )
    with pytest.raises(ValueError, match="return quantity exceeds"):
        summarize_order_lines(
            [
                confirmed("order", 1, 5.0, "order-1"),
                event(
                    "return",
                    "return",
                    2,
                    quantity=1.0,
                    unit="cases",
                    order_id="order-1",
                    status="returned",
                ),
            ]
        )


def test_negotiation_requires_a_non_expired_prior_quotation() -> None:
    valid = [
        event("inquiry", "inquiry", 0),
        event("quote", "quotation", 1, quote_expires_day=5),
        event("negotiation", "negotiation", 2),
    ]
    assert [item.event_id for item in validate_event_stream(valid)] == [
        "inquiry",
        "quote",
        "negotiation",
    ]

    with pytest.raises(ValueError, match="prior quotation"):
        validate_event_stream([event("negotiation", "negotiation", 2)])


def test_quote_expiry_is_not_counted_as_active_pipeline_or_realized_demand() -> None:
    quote = event("quote", "quotation", 0, quote_expires_day=2)
    forecast = forecast_customer_product_demand(
        [quote],
        "customer-001",
        "product-001",
        forecast_origin=BASE + timedelta(days=3),
        horizon_days=30,
    )

    assert forecast.pipeline_signal_count == 0
    assert forecast.probability is None
    assert forecast.expected_quantity is None
    assert forecast.abstained is True


def test_corrections_are_deterministic_and_point_in_time_safe() -> None:
    original = confirmed("order", 1, 8.0, "order-1")
    correction_1 = event(
        "correction-1",
        "correction",
        1,
        ingested_day=5,
        quantity=10.0,
        unit="cases",
        order_id="order-1",
        correction_of_event_id="order",
        replacement_event_type="confirmed_order",
        replacement_status="confirmed",
    )
    correction_2 = event(
        "correction-2",
        "correction",
        1,
        ingested_day=6,
        quantity=12.0,
        unit="cases",
        order_id="order-1",
        correction_of_event_id="order",
        replacement_event_type="confirmed_order",
        replacement_status="confirmed",
    )
    events = [original, correction_1, correction_2]

    before_correction = effective_events_as_of(events, BASE + timedelta(days=3))
    after_correction = effective_events_as_of(events, BASE + timedelta(days=7))

    assert len(before_correction) == 1
    assert before_correction[0].event_id == "order"
    assert before_correction[0].quantity == 8.0
    assert len(after_correction) == 1
    assert after_correction[0].event_id == "correction-2"
    assert after_correction[0].quantity == 12.0


def test_late_arriving_events_and_future_orders_never_enter_features() -> None:
    events = [
        confirmed("order-1", 0, 10.0, "order-1"),
        confirmed("order-2", 30, 12.0, "order-2"),
        confirmed("order-3", 60, 11.0, "order-3"),
        event(
            "late-order",
            "confirmed_order",
            70,
            quantity=100.0,
            unit="cases",
            order_id="late-order",
            ingested_day=80,
        ),
        confirmed("future-order", 85, 9.0, "future-order"),
        event("open-quote", "quotation", 74, quote_expires_day=90),
    ]
    origin = BASE + timedelta(days=75)

    forecast = forecast_customer_product_demand(
        events,
        "customer-001",
        "product-001",
        forecast_origin=origin,
        horizon_days=30,
    )

    assert forecast.history_count == 3
    assert forecast.probability == pytest.approx(0.75)
    assert forecast.expected_quantity == 11.0
    assert forecast.pipeline_signal_count == 1
    assert forecast.pipeline_event_ids == ("open-quote",)
    assert set(forecast.feature_event_ids) == {"order-1", "order-2", "order-3"}
    assert "late-order" not in forecast.feature_event_ids
    assert "future-order" not in forecast.feature_event_ids
    assert forecast.feature_max_event_time == (BASE + timedelta(days=60)).isoformat().replace(
        "+00:00", "Z"
    )


def test_short_product_history_uses_customer_cadence_and_product_mix_fallback() -> None:
    events = [
        confirmed("a-1", 0, 10.0, "a-1"),
        confirmed("a-2", 30, 12.0, "a-2"),
        confirmed("a-3", 60, 11.0, "a-3"),
        event(
            "b-1",
            "confirmed_order",
            60,
            customer_id="customer-001",
            product_id="product-002",
            quantity=5.0,
            unit="cases",
            order_id="b-1",
        ),
    ]
    forecast = forecast_customer_product_demand(
        events,
        "customer-001",
        "product-002",
        forecast_origin=BASE + timedelta(days=75),
        horizon_days=30,
    )

    assert forecast.history_count == 1
    assert forecast.customer_order_count == 3
    assert forecast.fallback_level == "customer_history"
    assert forecast.product_mix_share == pytest.approx(1.0 / 3.0)
    assert forecast.probability == pytest.approx(0.25)
    assert forecast.expected_quantity == 5.0
    assert forecast.abstained is False


def test_pipeline_only_customer_abstains_instead_of_counting_quote_as_demand() -> None:
    quote = event("quote", "quotation", 1, quote_expires_day=10)
    forecast = forecast_customer_product_demand(
        [quote],
        "customer-001",
        "product-001",
        forecast_origin=BASE + timedelta(days=2),
        horizon_days=30,
    )

    assert forecast.cohort == "zero_history"
    assert forecast.pipeline_signal_count == 1
    assert forecast.probability is None
    assert forecast.abstained is True
    assert "not realized demand" in forecast.reason


def test_rolling_origin_evaluation_reports_probability_timing_and_volume_separately() -> None:
    events = [
        confirmed("order-1", 0, 10.0, "order-1"),
        confirmed("order-2", 30, 12.0, "order-2"),
        confirmed("order-3", 60, 11.0, "order-3"),
        confirmed("future-1", 80, 13.0, "future-1"),
        confirmed("future-2", 100, 8.0, "future-2"),
    ]
    report = evaluate_b2b_forecasts(
        events,
        [BASE + timedelta(days=75), BASE + timedelta(days=90)],
        horizon_days=30,
    )

    assert report.origin_count == 2
    assert report.overall.sample_count == 2
    assert report.overall.scored_count == 2
    assert report.overall.brier_score is not None
    assert report.overall.expected_calibration_error is not None
    assert report.overall.timing_mae_days is not None
    assert report.overall.volume_mae is not None
    assert report.overall.volume_wape is not None
    assert "established" in report.by_cohort
    assert report.by_cohort["established"].sample_count == 2


def test_event_contract_rejects_duplicate_ids_and_naive_timestamps() -> None:
    order = confirmed("duplicate", 1, 5.0, "order-1")
    with pytest.raises(ValueError, match="unique"):
        validate_event_stream([order, order])
    with pytest.raises(ValueError, match="timezone-aware"):
        B2BOrderEvent(
            event_id="naive",
            event_type="inquiry",
            event_time=datetime(2026, 1, 1),
            ingested_at=datetime(2026, 1, 1),
            status="open",
            customer_id="customer-001",
            product_id="product-001",
            source_id="fixture",
            source_version="1",
        )
