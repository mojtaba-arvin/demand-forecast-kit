# Forecast-versus-actual monitoring

The dependency-free `demand_forecast_kit.monitoring` module evaluates completed
forecast points against their actual outcomes. It is an advisory library
primitive: it does not page operators, retrain models, activate model versions,
or change replenishment policies.

## Exact alignment contract

Each `ForecastObservation` has an immutable forecast ID, series, model ID and
version, forecast origin, target period, horizon step, and unit. An
`ActualObservation` must reference that forecast ID and repeat the exact
series, origin, target period, horizon step, and unit. Orphan, duplicate, or
misaligned actuals fail closed instead of being joined by a loose SKU/date
match.

Actual values must be observed no earlier than the target period end. The
monitor distinguishes:
- pending actuals, before target end plus the configured grace period;
- missing actuals, still absent after that grace period;
- late actuals, received after the grace period.

## Versioned policy and windows

`MonitoringPolicy` versions every threshold set. It defines separate
historical baseline and recent evaluation windows, minimum sample counts,
forecast-error degradation, residual-bias and demand-regime thresholds,
interval-coverage tolerance, and actual-arrival grace period.

The evaluator groups evidence by series, model ID/version, unit, horizon step,
and caller-supplied `seasonal_bucket`. Supply a meaningful calendar bucket
(for example, weekday or fiscal period) to compare like seasonal periods.
The default `all` bucket does not perform seasonal adjustment.

Within each group, only the latest forecast origin for a repeated target period
and horizon step is used, so one realized actual is not counted repeatedly
because several forecast origins overlap. Groups without enough baseline and
evaluation observations emit no drift decision.

Signals are kept distinct:
- forecast-error drift compares recent and baseline absolute error;
- residual-bias drift detects persistent signed under/over-forecasting;
- demand-regime change compares recent actual demand with the same seasonal
  baseline;
- interval-coverage drift compares observed interval inclusion with the
  configured nominal coverage.

Confidence is a low/moderate/high sample-size heuristic, not a p-value or
statistical confidence interval. Alerts include the threshold version,
baseline/evaluation counts and values, evidence forecast IDs and actual-source
IDs, model identity, severity, and limitations. Missing-actual alerts naturally
have no actual-source ID until a source record arrives.

## Alert lifecycle

Alert IDs are deterministic for the signal and its series/model/unit/horizon
identity. Pass the previous report's active alerts to the next call to
deduplicate repeated alerts and preserve their first-detected timestamp and
acknowledgement. Use `acknowledge_monitoring_alert` to record operator
acknowledgement without mutating the original immutable alert. A signal is
marked recovered only after a sufficient clean comparison window; insufficient
new evidence keeps an existing alert active.

Threshold revisions update the threshold version on the same alert identity.
Consumers should persist the returned alert state if they need lifecycle
continuity across process restarts.

## Example

```python
from datetime import UTC, datetime, timedelta

from demand_forecast_kit import (
    ActualObservation,
    ForecastObservation,
    MonitoringPolicy,
    monitor_forecasts,
)

forecast = ForecastObservation(
    forecast_id="run-001:sku-17:step-1",
    series_id="sku-17",
    forecast_origin=datetime(2026, 12, 1, tzinfo=UTC),
    target_start=datetime(2026, 12, 2, tzinfo=UTC),
    target_end=datetime(2026, 12, 3, tzinfo=UTC),
    horizon_step=1,
    unit="each",
    model_id="seasonal-naive",
    model_version="1.0",
    median=12.0,
    lower=8.0,
    upper=16.0,
    seasonal_bucket="weekday-2",
)
actual = ActualObservation(
    forecast_id=forecast.forecast_id,
    series_id=forecast.series_id,
    forecast_origin=forecast.forecast_origin,
    target_start=forecast.target_start,
    target_end=forecast.target_end,
    horizon_step=forecast.horizon_step,
    unit=forecast.unit,
    value=18.0,
    observed_at=forecast.target_end + timedelta(hours=2),
    source_id="daily-sales-ledger-v1",
)

policy = MonitoringPolicy(
    version="2026-12-v1",
    baseline_window_size=28,
    evaluation_window_size=7,
    minimum_samples=5,
    max_actual_delay=timedelta(days=2),
)
report = monitor_forecasts(
    [forecast],
    [actual],
    policy=policy,
    as_of=datetime(2026, 12, 5, tzinfo=UTC),
)
print(report.alerts)
```

The example shows the point contract only; a drift comparison requires the
configured minimum baseline and evaluation sample counts. Synthetic tests
validate deterministic behavior and lifecycle plumbing, not production
forecast quality or business impact.
