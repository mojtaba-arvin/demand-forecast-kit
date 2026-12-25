"""Advisory forecast-versus-actual monitoring with explicit point-in-time alignment."""

from __future__ import annotations

import hashlib
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from math import fsum, isfinite


def _timestamp(value: datetime, field: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field} must include timezone information")


def _identity(value: str, field: str) -> None:
    if not value.strip():
        raise ValueError(f"{field} must not be blank")


@dataclass(frozen=True, slots=True)
class ForecastObservation:
    """One immutable forecast point with its exact origin and target period."""

    forecast_id: str
    series_id: str
    forecast_origin: datetime
    target_start: datetime
    target_end: datetime
    horizon_step: int
    unit: str
    model_id: str
    model_version: str
    median: float
    lower: float | None = None
    upper: float | None = None
    seasonal_bucket: str = "all"

    def __post_init__(self) -> None:
        for name in (
            "forecast_id",
            "series_id",
            "unit",
            "model_id",
            "model_version",
            "seasonal_bucket",
        ):
            _identity(getattr(self, name), name)
        for name in ("forecast_origin", "target_start", "target_end"):
            _timestamp(getattr(self, name), name)
        if self.forecast_origin > self.target_start:
            raise ValueError("forecast_origin must not follow target_start")
        if self.target_start >= self.target_end:
            raise ValueError("target_start must be earlier than target_end")
        if type(self.horizon_step) is not int or self.horizon_step < 1:
            raise ValueError("horizon_step must be a positive integer")
        if not isfinite(self.median) or self.median < 0:
            raise ValueError("median must be finite and non-negative")
        if (self.lower is None) != (self.upper is None):
            raise ValueError("lower and upper interval bounds must be supplied together")
        if self.lower is not None and self.upper is not None:
            if not isfinite(self.lower) or not isfinite(self.upper) or self.lower < 0:
                raise ValueError("interval bounds must be finite and non-negative")
            if not self.lower <= self.median <= self.upper:
                raise ValueError("interval bounds must contain the median")


@dataclass(frozen=True, slots=True)
class ActualObservation:
    """An actual value linked to the exact forecast point it evaluates."""

    forecast_id: str
    series_id: str
    forecast_origin: datetime
    target_start: datetime
    target_end: datetime
    horizon_step: int
    unit: str
    value: float
    observed_at: datetime
    source_id: str

    def __post_init__(self) -> None:
        for name in ("forecast_id", "series_id", "unit", "source_id"):
            _identity(getattr(self, name), name)
        for name in ("forecast_origin", "target_start", "target_end", "observed_at"):
            _timestamp(getattr(self, name), name)
        if self.forecast_origin > self.target_start or self.target_start >= self.target_end:
            raise ValueError("actual timestamps do not describe a valid forecast target")
        if self.observed_at < self.target_end:
            raise ValueError("actuals cannot be observed before the target period ends")
        if type(self.horizon_step) is not int or self.horizon_step < 1:
            raise ValueError("horizon_step must be a positive integer")
        if not isfinite(self.value) or self.value < 0:
            raise ValueError("actual value must be finite and non-negative")


@dataclass(frozen=True, slots=True)
class MonitoringPolicy:
    """Versioned thresholds and windows; all alerts remain advisory."""

    version: str = "1"
    baseline_window_size: int = 28
    evaluation_window_size: int = 7
    minimum_samples: int = 5
    degradation_ratio: float = 1.5
    absolute_error_floor: float = 1.0
    demand_shift_ratio: float = 0.5
    absolute_demand_shift: float = 1.0
    expected_interval_coverage: float = 0.8
    coverage_tolerance: float = 0.1
    max_actual_delay: timedelta = timedelta(days=2)

    def __post_init__(self) -> None:
        _identity(self.version, "version")
        for name in ("baseline_window_size", "evaluation_window_size", "minimum_samples"):
            value = getattr(self, name)
            if type(value) is not int or value < 1:
                raise ValueError(f"{name} must be a positive integer")
        if self.baseline_window_size < self.minimum_samples:
            raise ValueError("baseline_window_size must be >= minimum_samples")
        if self.evaluation_window_size < self.minimum_samples:
            raise ValueError("evaluation_window_size must be >= minimum_samples")
        for name in ("degradation_ratio",):
            value = getattr(self, name)
            if not isfinite(value) or value <= 1:
                raise ValueError(f"{name} must be finite and greater than 1")
        for name in ("absolute_error_floor", "absolute_demand_shift"):
            value = getattr(self, name)
            if not isfinite(value) or value < 0:
                raise ValueError(f"{name} must be finite and non-negative")
        if not isfinite(self.demand_shift_ratio) or self.demand_shift_ratio <= 0:
            raise ValueError("demand_shift_ratio must be finite and positive")
        if not 0 < self.expected_interval_coverage < 1:
            raise ValueError("expected_interval_coverage must be in (0, 1)")
        if not 0 < self.coverage_tolerance < 1:
            raise ValueError("coverage_tolerance must be in (0, 1)")
        if self.max_actual_delay < timedelta(0):
            raise ValueError("max_actual_delay must be non-negative")


@dataclass(frozen=True, slots=True)
class MonitoringAlert:
    """Deduplicated alert with evidence and explicit threshold provenance."""

    alert_id: str
    alert_type: str
    series_id: str
    model_id: str
    model_version: str
    unit: str
    horizon_step: int
    seasonal_bucket: str
    severity: str
    confidence: str
    threshold_version: str
    window_start: datetime
    window_end: datetime
    baseline_count: int
    evaluation_count: int
    baseline_value: float | None
    evaluation_value: float | None
    threshold_value: float | None
    evidence_forecast_ids: tuple[str, ...]
    evidence_source_ids: tuple[str, ...]
    limitations: tuple[str, ...]
    status: str
    first_detected_at: datetime
    last_updated_at: datetime
    acknowledged_at: datetime | None = None


def acknowledge_monitoring_alert(
    alert: MonitoringAlert, *, acknowledged_at: datetime
) -> MonitoringAlert:
    """Return an acknowledged copy of an active alert without mutating its history."""
    _timestamp(acknowledged_at, "acknowledged_at")
    if alert.status != "active":
        raise ValueError("only active alerts can be acknowledged")
    if acknowledged_at < alert.first_detected_at:
        raise ValueError("acknowledged_at cannot precede first_detected_at")
    return replace(alert, acknowledged_at=acknowledged_at)


@dataclass(frozen=True, slots=True)
class MonitoringReport:
    """One deterministic monitoring evaluation and its alert lifecycle changes."""

    matched_count: int
    pending_actual_forecast_ids: tuple[str, ...]
    missing_actual_forecast_ids: tuple[str, ...]
    late_actual_forecast_ids: tuple[str, ...]
    alerts: tuple[MonitoringAlert, ...]
    recovered_alert_ids: tuple[str, ...]
    limitations: tuple[str, ...]


def _forecast_key(item: ForecastObservation) -> tuple[object, ...]:
    return (
        item.forecast_id,
        item.series_id,
        item.forecast_origin,
        item.target_start,
        item.target_end,
        item.horizon_step,
        item.unit,
    )


def _group_key(item: ForecastObservation) -> tuple[str, str, str, str, int, str]:
    return (
        item.series_id,
        item.model_id,
        item.model_version,
        item.unit,
        item.horizon_step,
        item.seasonal_bucket,
    )


def _alert_key(
    alert_type: str,
    group: tuple[str, str, str, str, int, str],
) -> tuple[str, str, str, str, str, int, str]:
    return (alert_type, *group)


def _alert_id(key: tuple[object, ...]) -> str:
    raw = "|".join(str(value) for value in key)
    return "alert-" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]


def _confidence(sample_count: int, minimum: int) -> str:
    if sample_count >= minimum * 4:
        return "high"
    if sample_count >= minimum * 2:
        return "moderate"
    return "low"


def _severity(effect: float, threshold: float) -> str:
    return "high" if threshold > 0 and effect >= threshold * 2 else "medium"


def _mean(values: Iterable[float]) -> float:
    items = tuple(values)
    return fsum(items) / len(items)


def monitor_forecasts(
    forecasts: Iterable[ForecastObservation],
    actuals: Iterable[ActualObservation],
    *,
    policy: MonitoringPolicy,
    as_of: datetime,
    previous_alerts: Iterable[MonitoringAlert] = (),
) -> MonitoringReport:
    """Compare exact forecast points with actuals and emit advisory drift alerts.

    Actuals must reference a forecast_id and repeat its series, origin, target
    period, horizon step, and unit. This prevents accidental joins across
    origins, horizons, series, or units. A seasonal_bucket is supplied by the
    caller (for example weekday or fiscal-period) so ordinary seasonality can
    be compared with like periods rather than mistaken for drift.
    """
    _timestamp(as_of, "as_of")
    forecast_items = tuple(forecasts)
    actual_items = tuple(actuals)
    previous_items = tuple(previous_alerts)
    if len({item.forecast_id for item in forecast_items}) != len(forecast_items):
        raise ValueError("forecast_id values must be unique within one monitoring batch")
    forecast_by_id = {item.forecast_id: item for item in forecast_items}
    actual_by_id: dict[str, ActualObservation] = {}
    for actual in actual_items:
        forecast = forecast_by_id.get(actual.forecast_id)
        if forecast is None:
            raise ValueError(f"actual references unknown forecast_id: {actual.forecast_id}")
        if _forecast_key(forecast) != (
            actual.forecast_id,
            actual.series_id,
            actual.forecast_origin,
            actual.target_start,
            actual.target_end,
            actual.horizon_step,
            actual.unit,
        ):
            raise ValueError(f"actual is not aligned to forecast identity: {actual.forecast_id}")
        if actual.forecast_id in actual_by_id:
            raise ValueError(f"duplicate actual for forecast_id: {actual.forecast_id}")
        if actual.observed_at > as_of:
            raise ValueError("actual observed_at cannot be later than as_of")
        actual_by_id[actual.forecast_id] = actual

    pending: list[str] = []
    missing: list[str] = []
    completeness_evaluated_groups: set[tuple[str, str, str, str, int, str]] = set()
    late: list[str] = []
    matched: list[tuple[ForecastObservation, ActualObservation]] = []
    due_by_id: dict[str, ForecastObservation] = {}
    for forecast in forecast_items:
        actual = actual_by_id.get(forecast.forecast_id)
        due_at = forecast.target_end + policy.max_actual_delay
        if as_of >= due_at:
            completeness_evaluated_groups.add(_group_key(forecast))
        if actual is None:
            if as_of < due_at:
                pending.append(forecast.forecast_id)
            else:
                missing.append(forecast.forecast_id)
                due_by_id[forecast.forecast_id] = forecast
            continue
        matched.append((forecast, actual))
        if actual.observed_at > due_at:
            late.append(forecast.forecast_id)
            due_by_id[forecast.forecast_id] = forecast

    grouped: dict[
        tuple[str, str, str, str, int, str],
        list[tuple[ForecastObservation, ActualObservation]],
    ] = defaultdict(list)
    for forecast, actual in matched:
        grouped[_group_key(forecast)].append((forecast, actual))

    previous_by_key = {
        _alert_key(
            item.alert_type,
            (
                item.series_id,
                item.model_id,
                item.model_version,
                item.unit,
                item.horizon_step,
                item.seasonal_bucket,
            ),
        ): item
        for item in previous_items
        if item.status == "active"
    }
    active: dict[tuple[str, str, str, str, str, int, str], MonitoringAlert] = {}
    evaluated_groups: set[tuple[str, str, str, str, int, str]] = set()
    limitations = (
        "Monitoring is advisory and does not retrain models or activate replenishment policies.",
        "Confidence labels are sample-size heuristics, not statistical confidence intervals.",
        "Seasonal adjustment depends on caller-supplied seasonal_bucket semantics.",
        "Only the latest forecast per target period and horizon step is used "
        "in each comparison group.",
    )

    def add_alert(
        alert_type: str,
        group: tuple[str, str, str, str, int, str],
        *,
        severity: str,
        confidence: str,
        window_start: datetime,
        window_end: datetime,
        baseline_count: int,
        evaluation_count: int,
        baseline_value: float | None,
        evaluation_value: float | None,
        threshold_value: float | None,
        evidence: tuple[str, ...],
        evidence_source_ids: tuple[str, ...] = (),
        alert_limitations: tuple[str, ...] = (),
    ) -> None:
        key = _alert_key(alert_type, group)
        prior = previous_by_key.get(key)
        alert = MonitoringAlert(
            alert_id=prior.alert_id if prior is not None else _alert_id(key),
            alert_type=alert_type,
            series_id=group[0],
            model_id=group[1],
            model_version=group[2],
            unit=group[3],
            horizon_step=group[4],
            seasonal_bucket=group[5],
            severity=severity,
            confidence=confidence,
            threshold_version=policy.version,
            window_start=window_start,
            window_end=window_end,
            baseline_count=baseline_count,
            evaluation_count=evaluation_count,
            baseline_value=baseline_value,
            evaluation_value=evaluation_value,
            threshold_value=threshold_value,
            evidence_forecast_ids=evidence,
            evidence_source_ids=evidence_source_ids,
            limitations=limitations + alert_limitations,
            status="active",
            first_detected_at=prior.first_detected_at if prior is not None else as_of,
            last_updated_at=as_of,
            acknowledged_at=prior.acknowledged_at if prior is not None else None,
        )
        active[key] = alert

    for group, values in grouped.items():
        # Overlapping forecast origins may reference the same realized target.
        # Keep the latest origin for each target period within a horizon bucket.
        by_target: dict[
            tuple[datetime, datetime], tuple[ForecastObservation, ActualObservation]
        ] = {}
        for pair in values:
            forecast, _ = pair
            target_key = (forecast.target_start, forecast.target_end)
            current = by_target.get(target_key)
            if current is None or forecast.forecast_origin > current[0].forecast_origin:
                by_target[target_key] = pair
        ordered = sorted(
            by_target.values(),
            key=lambda pair: (pair[0].target_end, pair[0].forecast_origin),
        )
        required = policy.baseline_window_size + policy.evaluation_window_size
        if len(ordered) < required:
            continue
        baseline = ordered[-required : -policy.evaluation_window_size]
        recent = ordered[-policy.evaluation_window_size :]
        if len(baseline) < policy.minimum_samples or len(recent) < policy.minimum_samples:
            continue
        evaluated_groups.add(group)
        baseline_errors = [abs(actual.value - forecast.median) for forecast, actual in baseline]
        recent_errors = [abs(actual.value - forecast.median) for forecast, actual in recent]
        baseline_mae = _mean(baseline_errors)
        recent_mae = _mean(recent_errors)
        error_threshold = max(
            baseline_mae * policy.degradation_ratio,
            baseline_mae + policy.absolute_error_floor,
        )
        evidence_ids = tuple(forecast.forecast_id for forecast, _ in recent)
        recent_source_ids = tuple(sorted({actual.source_id for _, actual in recent}))
        window_start = recent[0][0].target_start
        window_end = recent[-1][0].target_end
        confidence = _confidence(len(recent), policy.minimum_samples)
        if recent_mae > error_threshold:
            add_alert(
                "forecast_error_drift",
                group,
                severity=_severity(recent_mae - baseline_mae, error_threshold - baseline_mae),
                confidence=confidence,
                window_start=window_start,
                window_end=window_end,
                baseline_count=len(baseline),
                evaluation_count=len(recent),
                baseline_value=baseline_mae,
                evaluation_value=recent_mae,
                threshold_value=error_threshold,
                evidence=evidence_ids,
                evidence_source_ids=recent_source_ids,
            )

        baseline_bias = _mean(actual.value - forecast.median for forecast, actual in baseline)
        recent_bias = _mean(actual.value - forecast.median for forecast, actual in recent)
        bias_threshold = max(policy.absolute_error_floor, baseline_mae * 0.5)
        if abs(recent_bias) > bias_threshold:
            add_alert(
                "residual_bias_drift",
                group,
                severity=_severity(abs(recent_bias), bias_threshold),
                confidence=confidence,
                window_start=window_start,
                window_end=window_end,
                baseline_count=len(baseline),
                evaluation_count=len(recent),
                baseline_value=baseline_bias,
                evaluation_value=recent_bias,
                threshold_value=bias_threshold,
                evidence=evidence_ids,
                evidence_source_ids=recent_source_ids,
            )

        baseline_demand = _mean(actual.value for _, actual in baseline)
        recent_demand = _mean(actual.value for _, actual in recent)
        demand_threshold = max(
            policy.absolute_demand_shift,
            abs(baseline_demand) * policy.demand_shift_ratio,
        )
        if abs(recent_demand - baseline_demand) > demand_threshold:
            add_alert(
                "demand_regime_change",
                group,
                severity=_severity(abs(recent_demand - baseline_demand), demand_threshold),
                confidence=confidence,
                window_start=window_start,
                window_end=window_end,
                baseline_count=len(baseline),
                evaluation_count=len(recent),
                baseline_value=baseline_demand,
                evaluation_value=recent_demand,
                threshold_value=demand_threshold,
                evidence=evidence_ids,
                evidence_source_ids=recent_source_ids,
                alert_limitations=(
                    "Regime-change signal is descriptive, not a causal explanation.",
                ),
            )

        interval_pairs = [
            (forecast, actual)
            for forecast, actual in recent
            if forecast.lower is not None and forecast.upper is not None
        ]
        if len(interval_pairs) >= policy.minimum_samples:
            coverage_values: list[float] = []
            for forecast, actual in interval_pairs:
                lower = forecast.lower
                upper = forecast.upper
                assert lower is not None and upper is not None
                coverage_values.append(1.0 if lower <= actual.value <= upper else 0.0)
            coverage = _mean(coverage_values)
            minimum_coverage = policy.expected_interval_coverage - policy.coverage_tolerance
            if coverage < minimum_coverage:
                add_alert(
                    "interval_coverage_drift",
                    group,
                    severity="high" if coverage < minimum_coverage / 2 else "medium",
                    confidence=_confidence(len(interval_pairs), policy.minimum_samples),
                    window_start=window_start,
                    window_end=window_end,
                    baseline_count=len(baseline),
                    evaluation_count=len(interval_pairs),
                    baseline_value=policy.expected_interval_coverage,
                    evaluation_value=coverage,
                    threshold_value=minimum_coverage,
                    evidence=tuple(forecast.forecast_id for forecast, _ in interval_pairs),
                    evidence_source_ids=tuple(
                        sorted({actual.source_id for _, actual in interval_pairs})
                    ),
                )

    due_groups: dict[tuple[str, str, str, str, int, str], list[ForecastObservation]] = defaultdict(
        list
    )
    for forecast in (due_by_id[item] for item in (*missing, *late)):
        due_groups[_group_key(forecast)].append(forecast)
    for group, values in due_groups.items():
        missing_values = [item for item in values if item.forecast_id in missing]
        late_values = [item for item in values if item.forecast_id in late]
        for alert_type, selected in (
            ("missing_actuals", missing_values),
            ("late_actuals", late_values),
        ):
            if not selected:
                continue
            ordered_due = sorted(selected, key=lambda item: (item.target_end, item.forecast_origin))
            add_alert(
                alert_type,
                group,
                severity="high" if len(selected) >= policy.minimum_samples * 2 else "medium",
                confidence=_confidence(len(selected), policy.minimum_samples),
                window_start=ordered_due[0].target_start,
                window_end=ordered_due[-1].target_end,
                baseline_count=0,
                evaluation_count=len(selected),
                baseline_value=None,
                evaluation_value=float(len(selected)),
                threshold_value=float(policy.minimum_samples),
                evidence=tuple(item.forecast_id for item in ordered_due),
                evidence_source_ids=tuple(
                    sorted(
                        {
                            actual_by_id[item.forecast_id].source_id
                            for item in ordered_due
                            if item.forecast_id in actual_by_id
                        }
                    )
                ),
                alert_limitations=(
                    "Actual completeness is evaluated against target_end plus max_actual_delay.",
                ),
            )

    recovered: list[str] = []
    alerts = list(active.values())
    for key, prior in previous_by_key.items():
        if key in active:
            continue
        group = (key[1], key[2], key[3], key[4], key[5], key[6])
        if prior.alert_type in {"missing_actuals", "late_actuals"}:
            can_recover = group in completeness_evaluated_groups and group not in due_groups
        else:
            can_recover = group in evaluated_groups and group not in due_groups
        if not can_recover:
            # Insufficient new evidence is not evidence of recovery.
            alerts.append(prior)
            active[key] = prior
            continue
        recovered.append(prior.alert_id)
        alerts.append(replace(prior, status="recovered", last_updated_at=as_of))
    alerts.sort(
        key=lambda item: (item.alert_type, item.series_id, item.model_id, item.horizon_step)
    )
    return MonitoringReport(
        matched_count=len(matched),
        pending_actual_forecast_ids=tuple(sorted(pending)),
        missing_actual_forecast_ids=tuple(sorted(missing)),
        late_actual_forecast_ids=tuple(sorted(late)),
        alerts=tuple(alerts),
        recovered_alert_ids=tuple(sorted(recovered)),
        limitations=limitations,
    )
