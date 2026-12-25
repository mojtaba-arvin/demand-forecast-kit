from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from demand_forecast_kit import (
    ActualObservation,
    ForecastObservation,
    MonitoringPolicy,
    acknowledge_monitoring_alert,
    monitor_forecasts,
)


def _observations(
    *,
    count: int = 9,
    recent_actual: float = 20.0,
    include_intervals: bool = True,
    seasonal: bool = False,
) -> tuple[tuple[ForecastObservation, ...], tuple[ActualObservation, ...]]:
    start = datetime(2026, 1, 1, tzinfo=UTC)
    forecasts: list[ForecastObservation] = []
    actuals: list[ActualObservation] = []
    for index in range(count):
        target_start = start + timedelta(days=index)
        target_end = target_start + timedelta(days=1)
        forecast_origin = target_start - timedelta(days=1)
        actual_value = 10.0 if index < count - 3 else recent_actual
        if seasonal:
            actual_value = 10.0 if target_start.weekday() % 2 == 0 else 100.0
        forecast_value = 10.0 if not seasonal else actual_value
        forecast_id = f"forecast-{index}"
        bucket = f"weekday-{target_start.weekday()}" if seasonal else "all"
        forecast = ForecastObservation(
            forecast_id=forecast_id,
            series_id="sku-1",
            forecast_origin=forecast_origin,
            target_start=target_start,
            target_end=target_end,
            horizon_step=1,
            unit="each",
            model_id="seasonal-naive",
            model_version="1.0",
            median=forecast_value,
            lower=8.0 if include_intervals else None,
            upper=12.0 if include_intervals else None,
            seasonal_bucket=bucket,
        )
        forecasts.append(forecast)
        actuals.append(
            ActualObservation(
                forecast_id=forecast_id,
                series_id=forecast.series_id,
                forecast_origin=forecast.forecast_origin,
                target_start=forecast.target_start,
                target_end=forecast.target_end,
                horizon_step=forecast.horizon_step,
                unit=forecast.unit,
                value=actual_value,
                observed_at=target_end + timedelta(hours=1),
                source_id="actuals-v1",
            )
        )
    return tuple(forecasts), tuple(actuals)


def _policy(
    *,
    version: str = "test-v1",
    max_actual_delay: timedelta = timedelta(days=2),
) -> MonitoringPolicy:
    return MonitoringPolicy(
        version=version,
        baseline_window_size=6,
        evaluation_window_size=3,
        minimum_samples=3,
        max_actual_delay=max_actual_delay,
    )



def test_forecast_and_actual_contracts_reject_invalid_values() -> None:
    forecasts, actuals = _observations(count=1)
    forecast = forecasts[0]
    actual = actuals[0]

    with pytest.raises(ValueError, match="timezone information"):
        replace(forecast, forecast_origin=datetime(2026, 1, 1))
    with pytest.raises(ValueError, match="must not be blank"):
        replace(forecast, series_id=" ")
    with pytest.raises(ValueError, match="must not follow"):
        replace(forecast, forecast_origin=forecast.target_start + timedelta(hours=1))
    with pytest.raises(ValueError, match="earlier than target_end"):
        replace(forecast, target_start=forecast.target_end)
    with pytest.raises(ValueError, match="positive integer"):
        replace(forecast, horizon_step=0)
    with pytest.raises(ValueError, match="finite and non-negative"):
        replace(forecast, median=float("nan"))
    with pytest.raises(ValueError, match="supplied together"):
        replace(forecast, lower=None)
    with pytest.raises(ValueError, match="finite and non-negative"):
        replace(forecast, lower=-1.0)
    with pytest.raises(ValueError, match="contain the median"):
        replace(forecast, lower=11.0, upper=12.0)

    with pytest.raises(ValueError, match="valid forecast target"):
        replace(actual, target_start=actual.target_end)
    with pytest.raises(ValueError, match="before the target period ends"):
        replace(actual, observed_at=actual.target_end - timedelta(hours=1))
    with pytest.raises(ValueError, match="positive integer"):
        replace(actual, horizon_step=0)
    with pytest.raises(ValueError, match="finite and non-negative"):
        replace(actual, value=-1.0)


def test_monitoring_policy_rejects_invalid_windows_and_thresholds() -> None:
    with pytest.raises(ValueError, match="must not be blank"):
        MonitoringPolicy(version=" ")
    with pytest.raises(ValueError, match="positive integer"):
        MonitoringPolicy(baseline_window_size=0)
    with pytest.raises(ValueError, match="baseline_window_size"):
        MonitoringPolicy(baseline_window_size=2, minimum_samples=3)
    with pytest.raises(ValueError, match="evaluation_window_size"):
        MonitoringPolicy(evaluation_window_size=2, minimum_samples=3)
    with pytest.raises(ValueError, match="greater than 1"):
        MonitoringPolicy(degradation_ratio=1.0)
    with pytest.raises(ValueError, match="non-negative"):
        MonitoringPolicy(absolute_error_floor=-1.0)
    with pytest.raises(ValueError, match="demand_shift_ratio"):
        MonitoringPolicy(demand_shift_ratio=0.0)
    with pytest.raises(ValueError, match="expected_interval_coverage"):
        MonitoringPolicy(expected_interval_coverage=1.0)
    with pytest.raises(ValueError, match="coverage_tolerance"):
        MonitoringPolicy(coverage_tolerance=1.0)
    with pytest.raises(ValueError, match="max_actual_delay"):
        MonitoringPolicy(max_actual_delay=timedelta(days=-1))


def test_monitoring_rejects_naive_as_of_timestamp() -> None:
    with pytest.raises(ValueError, match="timezone information"):
        monitor_forecasts(
            (),
            (),
            policy=MonitoringPolicy(),
            as_of=datetime(2026, 1, 1),
        )


def test_overlapping_origins_for_one_target_are_counted_once() -> None:
    forecasts, actuals = _observations(count=1, include_intervals=False)
    earlier = forecasts[0]
    later = replace(
        earlier,
        forecast_id="forecast-later-origin",
        forecast_origin=earlier.target_start - timedelta(hours=12),
    )
    earlier_actual = actuals[0]
    later_actual = replace(
        earlier_actual,
        forecast_id=later.forecast_id,
        forecast_origin=later.forecast_origin,
    )
    policy = MonitoringPolicy(
        baseline_window_size=3,
        evaluation_window_size=3,
        minimum_samples=3,
    )
    for ordered in ((later, earlier), (earlier, later)):
        report = monitor_forecasts(
            ordered,
            (later_actual, earlier_actual),
            policy=policy,
            as_of=earlier.target_end + timedelta(days=3),
        )
        assert report.matched_count == 2
        assert report.alerts == ()


def test_medium_and_high_confidence_levels_are_exposed() -> None:
    medium_forecasts, medium_actuals = _observations(recent_actual=11.5)
    medium = monitor_forecasts(
        medium_forecasts,
        medium_actuals,
        policy=_policy(),
        as_of=datetime(2026, 2, 1, tzinfo=UTC),
    )
    assert any(alert.severity == "medium" for alert in medium.alerts)

    moderate_forecasts, moderate_actuals = _observations(count=12)
    moderate = monitor_forecasts(
        moderate_forecasts,
        moderate_actuals,
        policy=MonitoringPolicy(
            baseline_window_size=6,
            evaluation_window_size=6,
            minimum_samples=3,
        ),
        as_of=datetime(2026, 2, 1, tzinfo=UTC),
    )
    assert any(alert.confidence == "moderate" for alert in moderate.alerts)

    high_forecasts, high_actuals = _observations(count=18)
    high = monitor_forecasts(
        high_forecasts,
        high_actuals,
        policy=MonitoringPolicy(
            baseline_window_size=6,
            evaluation_window_size=12,
            minimum_samples=3,
        ),
        as_of=datetime(2026, 2, 1, tzinfo=UTC),
    )
    assert any(alert.confidence == "high" for alert in high.alerts)

def test_monitor_detects_error_bias_regime_and_interval_coverage_drift() -> None:
    forecasts, actuals = _observations()
    report = monitor_forecasts(
        forecasts,
        actuals,
        policy=_policy(),
        as_of=datetime(2026, 2, 1, tzinfo=UTC),
    )

    kinds = {alert.alert_type for alert in report.alerts}
    assert kinds == {
        "forecast_error_drift",
        "residual_bias_drift",
        "demand_regime_change",
        "interval_coverage_drift",
    }
    assert all(alert.threshold_version == "test-v1" for alert in report.alerts)
    assert all(alert.evidence_forecast_ids for alert in report.alerts)
    assert all(alert.evidence_source_ids == ("actuals-v1",) for alert in report.alerts)
    assert report.matched_count == 9
    assert report.limitations


def test_forecast_actual_alignment_rejects_origin_horizon_and_unit_mismatch() -> None:
    forecasts, actuals = _observations()
    policy = _policy()

    with pytest.raises(ValueError, match="not aligned"):
        monitor_forecasts(
            forecasts,
            (replace(actuals[0], horizon_step=2), *actuals[1:]),
            policy=policy,
            as_of=datetime(2026, 2, 1, tzinfo=UTC),
        )
    with pytest.raises(ValueError, match="not aligned"):
        monitor_forecasts(
            forecasts,
            (replace(actuals[0], unit="kg"), *actuals[1:]),
            policy=policy,
            as_of=datetime(2026, 2, 1, tzinfo=UTC),
        )
    with pytest.raises(ValueError, match="not aligned"):
        monitor_forecasts(
            forecasts,
            (
                replace(
                    actuals[0],
                    forecast_origin=actuals[0].forecast_origin + timedelta(hours=1),
                ),
                *actuals[1:],
            ),
            policy=policy,
            as_of=datetime(2026, 2, 1, tzinfo=UTC),
        )


def test_pending_missing_and_late_actuals_are_distinguished() -> None:
    forecasts, actuals = _observations(count=3, include_intervals=False)
    first, second, third = forecasts
    first_actual = actuals[0]
    timely_actual = replace(actuals[2], observed_at=third.target_end + timedelta(hours=1))
    report = monitor_forecasts(
        forecasts,
        (first_actual, timely_actual),
        policy=MonitoringPolicy(
            baseline_window_size=3,
            evaluation_window_size=3,
            minimum_samples=3,
            max_actual_delay=timedelta(days=2),
        ),
        as_of=third.target_end + timedelta(days=5),
    )

    assert report.matched_count == 2
    assert report.missing_actual_forecast_ids == (second.forecast_id,)
    assert report.pending_actual_forecast_ids == ()
    assert report.late_actual_forecast_ids == ()
    assert any(alert.alert_type == "missing_actuals" for alert in report.alerts)


def test_missing_actual_can_be_recovered_when_the_late_record_arrives() -> None:
    forecasts, actuals = _observations(count=1, include_intervals=False)
    forecast = forecasts[0]
    policy = MonitoringPolicy(
        baseline_window_size=3,
        evaluation_window_size=3,
        minimum_samples=3,
        max_actual_delay=timedelta(days=2),
    )
    due_time = forecast.target_end + timedelta(days=2)
    missing = monitor_forecasts(
        forecasts,
        (),
        policy=policy,
        as_of=due_time + timedelta(hours=1),
    )
    assert missing.missing_actual_forecast_ids == (forecast.forecast_id,)
    resolved = monitor_forecasts(
        forecasts,
        actuals,
        policy=policy,
        as_of=due_time + timedelta(hours=2),
        previous_alerts=missing.alerts,
    )
    assert resolved.recovered_alert_ids == tuple(item.alert_id for item in missing.alerts)
    assert all(item.status == "recovered" for item in resolved.alerts)


def test_actuals_remain_pending_inside_the_grace_period() -> None:
    forecasts, _ = _observations(count=1, include_intervals=False)
    forecast = forecasts[0]
    report = monitor_forecasts(
        forecasts,
        (),
        policy=MonitoringPolicy(
            baseline_window_size=3,
            evaluation_window_size=3,
            minimum_samples=3,
            max_actual_delay=timedelta(days=2),
        ),
        as_of=forecast.target_end + timedelta(days=1),
    )
    assert report.pending_actual_forecast_ids == (forecast.forecast_id,)
    assert report.missing_actual_forecast_ids == ()
    assert report.alerts == ()


def test_late_actual_is_reported_separately_from_missing_actual() -> None:
    forecasts, actuals = _observations(count=3, include_intervals=False)
    late_actual = replace(
        actuals[0],
        observed_at=forecasts[0].target_end + timedelta(days=4),
    )
    report = monitor_forecasts(
        forecasts,
        (late_actual, actuals[1], actuals[2]),
        policy=MonitoringPolicy(
            baseline_window_size=3,
            evaluation_window_size=3,
            minimum_samples=3,
            max_actual_delay=timedelta(days=2),
        ),
        as_of=forecasts[-1].target_end + timedelta(days=5),
    )
    assert report.late_actual_forecast_ids == (forecasts[0].forecast_id,)
    assert report.missing_actual_forecast_ids == ()
    assert any(alert.alert_type == "late_actuals" for alert in report.alerts)


def test_repeated_alerts_are_deduplicated_and_acknowledgement_is_preserved() -> None:
    forecasts, actuals = _observations()
    now = datetime(2026, 2, 1, tzinfo=UTC)
    first = monitor_forecasts(forecasts, actuals, policy=_policy(), as_of=now)
    alert = first.alerts[0]
    with pytest.raises(ValueError, match="cannot precede"):
        acknowledge_monitoring_alert(
            alert,
            acknowledged_at=alert.first_detected_at - timedelta(seconds=1),
        )
    acknowledged = acknowledge_monitoring_alert(alert, acknowledged_at=now + timedelta(minutes=1))
    repeated = monitor_forecasts(
        forecasts,
        actuals,
        policy=_policy(version="test-v2"),
        as_of=now + timedelta(days=1),
        previous_alerts=(acknowledged,),
    )
    same_type = [item for item in repeated.alerts if item.alert_type == alert.alert_type]
    assert len(same_type) == 1
    assert same_type[0].alert_id == alert.alert_id
    assert same_type[0].first_detected_at == alert.first_detected_at
    assert same_type[0].acknowledged_at == acknowledged.acknowledged_at
    assert same_type[0].threshold_version == "test-v2"


def test_recovery_is_recorded_only_after_a_fully_evaluated_clean_window() -> None:
    shifted_forecasts, shifted_actuals = _observations()
    now = datetime(2026, 2, 1, tzinfo=UTC)
    shifted = monitor_forecasts(shifted_forecasts, shifted_actuals, policy=_policy(), as_of=now)
    normal_forecasts, normal_actuals = _observations(recent_actual=10.0)
    recovered = monitor_forecasts(
        normal_forecasts,
        normal_actuals,
        policy=_policy(),
        as_of=now + timedelta(days=1),
        previous_alerts=shifted.alerts,
    )

    assert set(recovered.recovered_alert_ids) == {item.alert_id for item in shifted.alerts}
    assert all(item.status == "recovered" for item in recovered.alerts)


def test_insufficient_evidence_does_not_clear_an_existing_alert() -> None:
    forecasts, actuals = _observations()
    now = datetime(2026, 2, 1, tzinfo=UTC)
    first = monitor_forecasts(forecasts, actuals, policy=_policy(), as_of=now)
    short_forecasts, short_actuals = _observations(count=4, recent_actual=10.0)
    second = monitor_forecasts(
        short_forecasts,
        short_actuals,
        policy=_policy(),
        as_of=now + timedelta(days=1),
        previous_alerts=first.alerts,
    )
    assert {item.alert_id for item in second.alerts} == {item.alert_id for item in first.alerts}
    assert all(item.status == "active" for item in second.alerts)
    assert second.recovered_alert_ids == ()


def test_seasonal_buckets_prevent_normal_weekly_pattern_from_being_misread_as_drift() -> None:
    forecasts, actuals = _observations(count=63, include_intervals=False, seasonal=True)
    report = monitor_forecasts(
        forecasts,
        actuals,
        policy=MonitoringPolicy(
            baseline_window_size=6,
            evaluation_window_size=3,
            minimum_samples=3,
        ),
        as_of=datetime(2026, 4, 1, tzinfo=UTC),
    )
    assert report.alerts == ()


def test_duplicate_forecasts_and_actuals_are_rejected() -> None:
    forecasts, actuals = _observations()
    with pytest.raises(ValueError, match="forecast_id values must be unique"):
        monitor_forecasts(
            (*forecasts, forecasts[0]),
            actuals,
            policy=_policy(),
            as_of=datetime(2026, 2, 1, tzinfo=UTC),
        )
    with pytest.raises(ValueError, match="duplicate actual"):
        monitor_forecasts(
            forecasts,
            (*actuals, actuals[0]),
            policy=_policy(),
            as_of=datetime(2026, 2, 1, tzinfo=UTC),
        )


def test_orphan_actual_and_future_observation_are_rejected() -> None:
    forecasts, actuals = _observations()
    with pytest.raises(ValueError, match="unknown forecast_id"):
        monitor_forecasts(
            forecasts,
            (replace(actuals[0], forecast_id="unknown"), *actuals[1:]),
            policy=_policy(),
            as_of=datetime(2026, 2, 1, tzinfo=UTC),
        )
    with pytest.raises(ValueError, match="later than as_of"):
        monitor_forecasts(
            forecasts,
            (replace(actuals[0], observed_at=datetime(2026, 3, 1, tzinfo=UTC)), *actuals[1:]),
            policy=_policy(),
            as_of=datetime(2026, 2, 1, tzinfo=UTC),
        )


def test_only_active_alerts_can_be_acknowledged() -> None:
    forecasts, actuals = _observations()
    report = monitor_forecasts(
        forecasts,
        actuals,
        policy=_policy(),
        as_of=datetime(2026, 2, 1, tzinfo=UTC),
    )
    alert = replace(report.alerts[0], status="recovered")
    with pytest.raises(ValueError, match="only active alerts"):
        acknowledge_monitoring_alert(
            alert,
            acknowledged_at=datetime(2026, 2, 2, tzinfo=UTC),
        )
