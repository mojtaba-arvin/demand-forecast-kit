# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Synthetic tests for point-in-time feature snapshots."""

import json
from datetime import datetime, timedelta, timezone

import pytest
from jsonschema import Draft202012Validator

from demand_forecast_kit.feature_snapshots import (
    FeatureObservation,
    build_feature_snapshot,
    deserialize_feature_snapshot,
    serialize_feature_snapshot,
)

_ORIGIN = datetime(2026, 1, 1, tzinfo=timezone.utc)
_FINGERPRINT = "sha256:" + "a" * 64


def _observation(
    *,
    feature_id: str = "price",
    series_id: str = "sku-1:store-1",
    event_time: datetime | None = None,
    available_at: datetime | None = None,
    value: object = 12.5,
    value_status: str = "observed",
    missing_reason: str | None = None,
    forecast_model_id: str | None = None,
    forecast_model_version: str | None = None,
    unit: str = "EUR/each",
    source_fingerprint: str = _FINGERPRINT,
) -> FeatureObservation:
    return FeatureObservation(
        feature_id=feature_id,
        series_id=series_id,
        event_time=event_time or (_ORIGIN - timedelta(hours=1)),
        available_at=available_at or _ORIGIN,
        value=value,
        value_status=value_status,
        unit=unit,
        source_id="synthetic-source",
        source_fingerprint=source_fingerprint,
        transform_id="identity",
        transform_version="1.0",
        missing_reason=missing_reason,
        forecast_model_id=forecast_model_id,
        forecast_model_version=forecast_model_version,
    )


def test_snapshot_is_deterministic_and_orders_records() -> None:
    known_future = _observation(
        feature_id="promotion",
        event_time=_ORIGIN + timedelta(days=1),
        available_at=_ORIGIN - timedelta(days=3),
        value=True,
        value_status="known_future",
        unit="boolean",
    )
    observed = _observation(feature_id="price")
    first = build_feature_snapshot([known_future, observed], forecast_origin=_ORIGIN)
    second = build_feature_snapshot([observed, known_future], forecast_origin=_ORIGIN)

    assert first.snapshot_id.startswith("sha256:")
    assert first.snapshot_id == second.snapshot_id
    assert [item.feature_id for item in first.observations] == ["price", "promotion"]
    assert first.to_dict()["contract_version"] == "1.0"


def test_known_future_feature_is_accepted_when_available_at_origin() -> None:
    future = _observation(
        event_time=_ORIGIN + timedelta(days=2),
        available_at=_ORIGIN,
        value=0.15,
        value_status="known_future",
    )

    snapshot = build_feature_snapshot([future], forecast_origin=_ORIGIN)

    assert snapshot.observations[0].value_status == "known_future"
    assert snapshot.observations[0].event_time > snapshot.forecast_origin


def test_future_actual_cannot_be_mislabelled_as_observed() -> None:
    future_actual = _observation(event_time=_ORIGIN + timedelta(hours=1))

    with pytest.raises(ValueError, match="cannot be labelled observed"):
        build_feature_snapshot([future_actual], forecast_origin=_ORIGIN)


def test_late_arriving_or_corrected_observation_is_rejected() -> None:
    late = _observation(
        event_time=_ORIGIN - timedelta(days=2),
        available_at=_ORIGIN + timedelta(seconds=1),
    )

    with pytest.raises(ValueError, match="later than forecast_origin"):
        build_feature_snapshot([late], forecast_origin=_ORIGIN)


def test_known_future_values_must_be_available_by_origin() -> None:
    future = _observation(
        event_time=_ORIGIN + timedelta(days=1),
        available_at=_ORIGIN + timedelta(seconds=1),
        value_status="known_future",
    )

    with pytest.raises(ValueError, match="later than forecast_origin"):
        build_feature_snapshot([future], forecast_origin=_ORIGIN)


def test_forecasted_future_requires_model_identity() -> None:
    forecasted = _observation(
        event_time=_ORIGIN + timedelta(days=1),
        value_status="forecasted",
    )
    with pytest.raises(ValueError, match="forecast_model_id"):
        build_feature_snapshot([forecasted], forecast_origin=_ORIGIN)

    identified = _observation(
        event_time=_ORIGIN + timedelta(days=1),
        value_status="forecasted",
        forecast_model_id="weather-forecast",
        forecast_model_version="2026.1",
    )
    snapshot = build_feature_snapshot([identified], forecast_origin=_ORIGIN)
    assert snapshot.observations[0].forecast_model_version == "2026.1"


def test_missingness_is_explicit_and_never_silently_imputed() -> None:
    missing = _observation(
        feature_id="weather",
        value=None,
        value_status="missing",
        missing_reason="provider_not_configured",
    )
    snapshot = build_feature_snapshot([missing], forecast_origin=_ORIGIN)

    assert snapshot.observations[0].value is None
    assert snapshot.observations[0].missing_reason == "provider_not_configured"
    invalid = _observation(value=None, value_status="observed")
    with pytest.raises(ValueError, match="must contain a value"):
        build_feature_snapshot([invalid], forecast_origin=_ORIGIN)


def test_missing_value_requires_reason_and_null_value() -> None:
    without_reason = _observation(value=None, value_status="missing")
    with pytest.raises(ValueError, match="explicit missing_reason"):
        build_feature_snapshot([without_reason], forecast_origin=_ORIGIN)
    with_value = _observation(value=1.0, value_status="missing", missing_reason="not_reported")
    with pytest.raises(ValueError, match="value=null"):
        build_feature_snapshot([with_value], forecast_origin=_ORIGIN)


def test_duplicate_series_feature_event_key_is_rejected() -> None:
    first = _observation()
    duplicate = _observation(value=13.0, source_fingerprint="sha256:" + "b" * 64)

    with pytest.raises(ValueError, match="duplicate series/feature/event-time"):
        build_feature_snapshot([first, duplicate], forecast_origin=_ORIGIN)


def test_snapshot_requires_observations_and_timezone_aware_origin() -> None:
    with pytest.raises(ValueError, match="at least one observation"):
        build_feature_snapshot([], forecast_origin=_ORIGIN)
    with pytest.raises(ValueError, match="explicit timezone"):
        build_feature_snapshot([_observation()], forecast_origin=datetime(2026, 1, 1))


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"unit": ""}, "unit must be a non-empty string"),
        ({"source_fingerprint": "sha256:ABC"}, "source_fingerprint must use sha256"),
        ({"value": float("nan")}, "must be finite"),
        ({"value": ""}, "blank feature values"),
    ],
)
def test_invalid_value_units_and_provenance_are_rejected(
    kwargs: dict[str, object], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        build_feature_snapshot([_observation(**kwargs)], forecast_origin=_ORIGIN)


def test_snapshot_serialization_round_trip_and_tamper_detection() -> None:
    snapshot = build_feature_snapshot([_observation()], forecast_origin=_ORIGIN)
    encoded = serialize_feature_snapshot(snapshot)
    decoded = deserialize_feature_snapshot(encoded)

    assert decoded == snapshot
    assert serialize_feature_snapshot(decoded) == encoded

    tampered = json.loads(encoded)
    tampered["observations"][0]["value"] = 99.0
    with pytest.raises(ValueError, match="does not match snapshot_id"):
        deserialize_feature_snapshot(tampered)


def test_snapshot_schema_accepts_valid_payload_and_rejects_bad_shape() -> None:
    snapshot = build_feature_snapshot([_observation()], forecast_origin=_ORIGIN)
    payload = snapshot.to_dict()
    schema_path = "schemas/feature-snapshot-v1.schema.json"
    with open(schema_path, encoding="utf-8") as schema_file:
        schema = json.load(schema_file)
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(payload)

    invalid = dict(payload)
    invalid["unexpected"] = True
    assert not Draft202012Validator(schema).is_valid(invalid)


def test_timezone_offsets_are_canonicalized_to_utc() -> None:
    offset = timezone(timedelta(hours=2))
    origin_offset = _ORIGIN.astimezone(offset)
    observation_offset = _observation(
        event_time=(_ORIGIN - timedelta(hours=1)).astimezone(offset),
        available_at=origin_offset,
    )
    utc_observation = _observation()
    first = build_feature_snapshot([observation_offset], forecast_origin=origin_offset)
    second = build_feature_snapshot([utc_observation], forecast_origin=_ORIGIN)

    assert first.snapshot_id == second.snapshot_id
