# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Versioned, deterministic point-in-time feature snapshots."""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import cast

CONTRACT_VERSION = "1.0"
_FINGERPRINT = re.compile(r"^sha256:[0-9a-f]{64}$")
_STATUSES = {"observed", "known_future", "forecasted", "missing"}
_SNAPSHOT_FIELDS = {"contract_version", "snapshot_id", "forecast_origin", "observations"}
_OBSERVATION_FIELDS = {
    "feature_id",
    "series_id",
    "event_time",
    "available_at",
    "value",
    "value_status",
    "unit",
    "source_id",
    "source_fingerprint",
    "transform_id",
    "transform_version",
    "missing_reason",
    "forecast_model_id",
    "forecast_model_version",
}


@dataclass(frozen=True, slots=True)
class FeatureObservation:
    """One feature value with event-time, availability-time, and source lineage."""

    feature_id: str
    series_id: str
    event_time: datetime
    available_at: datetime
    value: object
    value_status: str
    unit: str
    source_id: str
    source_fingerprint: str
    transform_id: str = "identity"
    transform_version: str = "1.0"
    missing_reason: str | None = None
    forecast_model_id: str | None = None
    forecast_model_version: str | None = None


@dataclass(frozen=True, slots=True)
class FeatureSnapshot:
    """Immutable point-in-time feature collection with a content-derived identity."""

    snapshot_id: str
    forecast_origin: datetime
    observations: tuple[FeatureObservation, ...]

    def to_dict(self) -> dict[str, object]:
        """Return a detached, JSON-compatible representation."""
        return {
            "contract_version": CONTRACT_VERSION,
            "snapshot_id": self.snapshot_id,
            "forecast_origin": _format_timestamp(self.forecast_origin),
            "observations": [
                _observation_to_dict(item) for item in self.observations
            ],
        }


def _timestamp(value: object, field: str) -> datetime:
    if not isinstance(value, datetime):
        raise ValueError(f"{field} must be a timezone-aware datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field} must include an explicit timezone")
    return value.astimezone(timezone.utc)


def _parse_timestamp(value: object, field: str) -> datetime:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{field} must be an ISO-8601 timestamp with timezone")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} must be a valid ISO-8601 timestamp") from exc
    return _timestamp(parsed, field)


def _format_timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _nonblank(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value


def _observation_to_dict(item: FeatureObservation) -> dict[str, object]:
    return {
        "feature_id": item.feature_id,
        "series_id": item.series_id,
        "event_time": _format_timestamp(item.event_time),
        "available_at": _format_timestamp(item.available_at),
        "value": item.value,
        "value_status": item.value_status,
        "unit": item.unit,
        "source_id": item.source_id,
        "source_fingerprint": item.source_fingerprint,
        "transform_id": item.transform_id,
        "transform_version": item.transform_version,
        "missing_reason": item.missing_reason,
        "forecast_model_id": item.forecast_model_id,
        "forecast_model_version": item.forecast_model_version,
    }


def _normalize_observation(
    item: FeatureObservation,
    *,
    forecast_origin: datetime,
) -> FeatureObservation:
    feature_id = _nonblank(item.feature_id, "feature_id")
    series_id = _nonblank(item.series_id, "series_id")
    unit = _nonblank(item.unit, "unit")
    source_id = _nonblank(item.source_id, "source_id")
    source_fingerprint = _nonblank(item.source_fingerprint, "source_fingerprint")
    transform_id = _nonblank(item.transform_id, "transform_id")
    transform_version = _nonblank(item.transform_version, "transform_version")
    if not _FINGERPRINT.fullmatch(source_fingerprint):
        raise ValueError("source_fingerprint must use sha256:<64 lowercase hex characters>")
    value_status = _nonblank(item.value_status, "value_status")
    if value_status not in _STATUSES:
        raise ValueError(f"unsupported value_status: {value_status!r}")

    event_time = _timestamp(item.event_time, "event_time")
    available_at = _timestamp(item.available_at, "available_at")
    if available_at > forecast_origin:
        raise ValueError("feature available_at is later than forecast_origin")
    is_future = event_time > forecast_origin

    if value_status == "observed" and is_future:
        raise ValueError("future-event values cannot be labelled observed")
    if value_status in {"known_future", "forecasted"} and not is_future:
        raise ValueError(f"{item.value_status} values require event_time after forecast_origin")
    if value_status == "observed" and available_at < event_time:
        raise ValueError("observed feature available_at cannot precede event_time")

    if value_status == "missing":
        if item.value is not None:
            raise ValueError("missing feature values must use value=null")
        if not isinstance(item.missing_reason, str) or not item.missing_reason.strip():
            raise ValueError("missing feature values require an explicit missing_reason")
    else:
        if item.value is None:
            raise ValueError("non-missing feature values must contain a value")
        if type(item.value) not in (str, int, float, bool):
            raise ValueError("feature values must be JSON scalar strings, numbers, or booleans")
        if isinstance(item.value, float) and not math.isfinite(item.value):
            raise ValueError("numeric feature values must be finite")
        if isinstance(item.value, str) and not item.value.strip():
            raise ValueError("blank feature values must be represented as explicit missingness")
        if item.missing_reason is not None:
            raise ValueError("missing_reason is only valid for missing feature values")

    forecast_model_id: str | None = None
    forecast_model_version: str | None = None
    if value_status == "forecasted":
        forecast_model_id = _nonblank(item.forecast_model_id, "forecast_model_id")
        forecast_model_version = _nonblank(
            item.forecast_model_version, "forecast_model_version"
        )
    elif item.forecast_model_id is not None or item.forecast_model_version is not None:
        raise ValueError("forecast model identity is only valid for forecasted values")

    return FeatureObservation(
        feature_id=feature_id,
        series_id=series_id,
        event_time=event_time,
        available_at=available_at,
        value=item.value,
        value_status=value_status,
        unit=unit,
        source_id=source_id,
        source_fingerprint=source_fingerprint,
        transform_id=transform_id,
        transform_version=transform_version,
        missing_reason=item.missing_reason,
        forecast_model_id=(
            forecast_model_id if value_status == "forecasted" else None
        ),
        forecast_model_version=(
            forecast_model_version if value_status == "forecasted" else None
        ),
    )


def build_feature_snapshot(
    observations: Sequence[FeatureObservation],
    *,
    forecast_origin: datetime,
) -> FeatureSnapshot:
    """Build a reproducible snapshot using only information available at origin.

    Historical observations must have event_time and available_at no later than
    the origin. Known-future values must have been available by the origin.
    Forecasted future values require explicit model identity. Late-arriving
    records, future actuals, and ambiguous implicit imputations are rejected.
    """
    origin = _timestamp(forecast_origin, "forecast_origin")
    if not observations:
        raise ValueError("feature snapshot must contain at least one observation")

    normalized = tuple(
        _normalize_observation(item, forecast_origin=origin) for item in observations
    )
    keys = [
        (item.series_id, item.feature_id, item.event_time)
        for item in normalized
    ]
    if len(set(keys)) != len(keys):
        raise ValueError("feature snapshot contains duplicate series/feature/event-time keys")

    ordered = tuple(
        sorted(
            normalized,
            key=lambda item: (
                item.series_id,
                item.feature_id,
                item.event_time,
                item.source_id,
            ),
        )
    )
    payload: dict[str, object] = {
        "contract_version": CONTRACT_VERSION,
        "forecast_origin": _format_timestamp(origin),
        "observations": [_observation_to_dict(item) for item in ordered],
    }
    canonical = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    snapshot_id = "sha256:" + hashlib.sha256(canonical).hexdigest()
    return FeatureSnapshot(
        snapshot_id=snapshot_id,
        forecast_origin=origin,
        observations=ordered,
    )


def serialize_feature_snapshot(snapshot: FeatureSnapshot) -> str:
    """Serialize a snapshot as deterministic canonical JSON."""
    return json.dumps(
        snapshot.to_dict(),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def deserialize_feature_snapshot(payload: str | Mapping[str, object]) -> FeatureSnapshot:
    """Validate a serialized snapshot and verify its content-derived identity."""
    if isinstance(payload, str):
        try:
            decoded = json.loads(payload)
        except json.JSONDecodeError as exc:
            raise ValueError("feature snapshot must be valid JSON") from exc
    else:
        decoded = payload
    if not isinstance(decoded, Mapping):
        raise ValueError("feature snapshot must be a JSON object")
    data = cast(Mapping[str, object], decoded)
    if set(data) != _SNAPSHOT_FIELDS:
        raise ValueError("feature snapshot must contain exactly the v1 contract fields")
    if data["contract_version"] != CONTRACT_VERSION:
        raise ValueError(f"unsupported feature snapshot version: {data['contract_version']!r}")
    expected_id = data["snapshot_id"]
    if not isinstance(expected_id, str) or not _FINGERPRINT.fullmatch(expected_id):
        raise ValueError("snapshot_id must use sha256:<64 lowercase hex characters>")
    raw_observations = data["observations"]
    if not isinstance(raw_observations, list):
        raise ValueError("observations must be a list")
    observations: list[FeatureObservation] = []
    for index, raw in enumerate(raw_observations):
        if not isinstance(raw, Mapping) or set(raw) != _OBSERVATION_FIELDS:
            raise ValueError(f"observations[{index}] must contain exactly the v1 feature fields")
        row = cast(Mapping[str, object], raw)
        observations.append(
            FeatureObservation(
                feature_id=cast(str, row["feature_id"]),
                series_id=cast(str, row["series_id"]),
                event_time=_parse_timestamp(row["event_time"], f"observations[{index}].event_time"),
                available_at=_parse_timestamp(
                    row["available_at"], f"observations[{index}].available_at"
                ),
                value=row["value"],
                value_status=cast(str, row["value_status"]),
                unit=cast(str, row["unit"]),
                source_id=cast(str, row["source_id"]),
                source_fingerprint=cast(str, row["source_fingerprint"]),
                transform_id=cast(str, row["transform_id"]),
                transform_version=cast(str, row["transform_version"]),
                missing_reason=cast(str | None, row["missing_reason"]),
                forecast_model_id=cast(str | None, row["forecast_model_id"]),
                forecast_model_version=cast(str | None, row["forecast_model_version"]),
            )
        )
    snapshot = build_feature_snapshot(
        observations,
        forecast_origin=_parse_timestamp(data["forecast_origin"], "forecast_origin"),
    )
    if snapshot.snapshot_id != expected_id:
        raise ValueError("feature snapshot content does not match snapshot_id")
    return snapshot
