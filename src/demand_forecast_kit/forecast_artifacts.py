"""Portable, versioned forecast artifact contract and deterministic JSON codec."""

from __future__ import annotations

import json
import math
import re
from collections.abc import Mapping
from datetime import datetime
from typing import cast

CONTRACT_VERSION = "1.0"
_FINGERPRINT_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
_UNIT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._*/^()%-]*$")


def _as_mapping(value: object, field: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise ValueError(f"{field} must be an object")
    mapping = cast(Mapping[object, object], value)
    if any(not isinstance(key, str) for key in mapping):
        raise ValueError(f"{field} object keys must be strings")
    return cast(Mapping[str, object], mapping)


def _timestamp(value: object, field: str) -> datetime:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{field} must be an ISO-8601 timestamp with an explicit timezone")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} must be a valid ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must include an explicit timezone")
    return parsed


def _nonblank(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value


def _fingerprint(value: object, field: str) -> str:
    if not isinstance(value, str) or not _FINGERPRINT_RE.fullmatch(value):
        raise ValueError(f"{field} must use sha256:<64 lowercase hex characters>")
    return value


def validate_forecast_artifact(
    artifact: object,
    *,
    expected_model_version: str | None = None,
    expected_unit: str | None = None,
) -> dict[str, object]:
    """Validate a v1 artifact and return a detached JSON-compatible dictionary.

    The payload is deliberately transport-neutral. A consumer can call this
    function without loading model adapters, data readers, or DFK internals.
    """
    data = dict(_as_mapping(artifact, "artifact"))
    required = {
        "contract_version",
        "forecast_run_id",
        "series_id",
        "series_grain",
        "target",
        "unit",
        "forecast_origin",
        "training_cutoff",
        "generated_at",
        "horizon",
        "frequency",
        "timezone",
        "periods",
        "quantiles",
        "model_id",
        "model_version",
        "feature_snapshot_id",
        "dataset_fingerprint",
        "evaluation_reference",
        "limitations",
        "status",
    }
    missing = required - data.keys()
    extra = data.keys() - required - {"fallback_reason"}
    if missing:
        raise ValueError(f"missing required artifact fields: {', '.join(sorted(missing))}")
    if extra:
        raise ValueError(f"unknown artifact fields: {', '.join(sorted(extra))}")

    version = _nonblank(data["contract_version"], "contract_version")
    if version.split(".", 1)[0] != CONTRACT_VERSION.split(".", 1)[0]:
        raise ValueError(f"unsupported contract major version: {version}")
    if version != CONTRACT_VERSION:
        raise ValueError(f"unsupported contract version: {version}")

    for field in (
        "forecast_run_id",
        "series_id",
        "series_grain",
        "target",
        "unit",
        "frequency",
        "timezone",
        "model_id",
        "model_version",
        "feature_snapshot_id",
    ):
        _nonblank(data[field], field)
    unit = _nonblank(data["unit"], "unit")
    model_version = _nonblank(data["model_version"], "model_version")
    if not _UNIT_RE.fullmatch(unit):
        raise ValueError("unit must be a compact UCUM-style or domain-specific unit code")
    if expected_unit is not None and unit != expected_unit:
        raise ValueError("unit mismatch: artifact unit does not match expected_unit")
    if expected_model_version is not None and model_version != expected_model_version:
        raise ValueError("stale model version does not match expected_model_version")

    status = _nonblank(data["status"], "status")
    if status not in {"complete", "partial", "fallback"}:
        raise ValueError("status must be complete, partial, or fallback")
    limitations_value = data["limitations"]
    if not isinstance(limitations_value, list):
        raise ValueError("limitations must be a list of non-empty strings")
    limitations = cast(list[object], limitations_value)
    if any(not isinstance(item, str) or not item.strip() for item in limitations):
        raise ValueError("limitations must be a list of non-empty strings")
    limitation_strings = [cast(str, item) for item in limitations]
    if status in {"partial", "fallback"} and not limitation_strings:
        raise ValueError(f"{status} artifacts must declare at least one limitation")
    if status == "fallback":
        _nonblank(data.get("fallback_reason"), "fallback_reason")
    elif "fallback_reason" in data:
        raise ValueError("fallback_reason is only valid when status is fallback")

    origin = _timestamp(data["forecast_origin"], "forecast_origin")
    cutoff = _timestamp(data["training_cutoff"], "training_cutoff")
    generated = _timestamp(data["generated_at"], "generated_at")
    if cutoff > origin:
        raise ValueError("training_cutoff must not be later than forecast_origin")
    if generated < origin:
        raise ValueError("generated_at must not be earlier than forecast_origin")

    horizon_value = data["horizon"]
    if type(horizon_value) is not int or horizon_value < 1:
        raise ValueError("horizon must be a positive integer")
    horizon = horizon_value

    periods_value = data["periods"]
    if not isinstance(periods_value, list):
        raise ValueError("periods must contain exactly one boundary pair per horizon step")
    period_items = cast(list[object], periods_value)
    if len(period_items) != horizon:
        raise ValueError("periods must contain exactly one boundary pair per horizon step")
    previous_end: datetime | None = None
    normalized_periods: list[dict[str, str]] = []
    for index, period_value in enumerate(period_items):
        period = _as_mapping(period_value, f"periods[{index}]")
        if set(period) != {"start", "end"}:
            raise ValueError(f"periods[{index}] must contain only start and end")
        start_text = _nonblank(period["start"], f"periods[{index}].start")
        end_text = _nonblank(period["end"], f"periods[{index}].end")
        start = _timestamp(start_text, f"periods[{index}].start")
        end = _timestamp(end_text, f"periods[{index}].end")
        if start >= end:
            raise ValueError(f"periods[{index}] start must be earlier than end")
        if start < origin:
            raise ValueError(f"periods[{index}] starts before forecast_origin")
        if previous_end is not None and start < previous_end:
            raise ValueError("forecast periods must be ordered and non-overlapping")
        previous_end = end
        normalized_periods.append({"start": start_text, "end": end_text})

    quantiles = _as_mapping(data["quantiles"], "quantiles")
    if not quantiles:
        raise ValueError("quantiles must be a non-empty mapping")
    normalized: dict[float, list[float]] = {}
    for raw_level, raw_values in quantiles.items():
        try:
            level = float(raw_level)
        except (TypeError, ValueError) as exc:
            raise ValueError("quantile keys must be numeric levels") from exc
        if not math.isfinite(level) or not 0.0 < level < 1.0 or level in normalized:
            raise ValueError(
                "quantile levels must be unique finite values strictly between 0 and 1"
            )
        if not isinstance(raw_values, (list, tuple)):
            raise ValueError("each quantile must contain exactly horizon values")
        values_input = cast(list[object] | tuple[object, ...], raw_values)
        if len(values_input) != horizon:
            raise ValueError("each quantile must contain exactly horizon values")
        values: list[float] = []
        for value in values_input:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError("forecast values must be finite non-negative numbers")
            numeric = float(value)
            if not math.isfinite(numeric) or numeric < 0:
                raise ValueError("forecast values must be finite and non-negative")
            values.append(numeric)
        normalized[level] = values
    if 0.5 not in normalized:
        raise ValueError(
            "quantiles must include the 0.5 median; point forecasts use median-only output"
        )
    levels = sorted(normalized)
    for step in range(horizon):
        if any(
            normalized[left][step] > normalized[right][step]
            for left, right in zip(levels, levels[1:], strict=False)
        ):
            raise ValueError("quantile values must be non-decreasing at every horizon step")

    dataset_fingerprint = _fingerprint(data["dataset_fingerprint"], "dataset_fingerprint")
    reference_value = data["evaluation_reference"]
    if reference_value is not None:
        reference = _as_mapping(reference_value, "evaluation_reference")
        expected_fields = {
            "artifact_sha256",
            "schema_version",
            "dataset_fingerprint",
            "model_id",
            "model_version",
        }
        if set(reference) != expected_fields:
            raise ValueError(
                "evaluation_reference must contain the complete immutable report identity"
            )
        _fingerprint(reference["artifact_sha256"], "evaluation_reference.artifact_sha256")
        _fingerprint(reference["dataset_fingerprint"], "evaluation_reference.dataset_fingerprint")
        schema_version = reference["schema_version"]
        if type(schema_version) is not int or schema_version < 1:
            raise ValueError("evaluation_reference.schema_version must be a positive integer")
        reference_model_id = _nonblank(reference["model_id"], "evaluation_reference.model_id")
        reference_model_version = _nonblank(
            reference["model_version"], "evaluation_reference.model_version"
        )
        artifact_model_id = _nonblank(data["model_id"], "model_id")
        if reference["dataset_fingerprint"] != dataset_fingerprint:
            raise ValueError("evaluation reference must use the same dataset fingerprint")
        if reference_model_id != artifact_model_id:
            raise ValueError("evaluation reference must use the same model_id")
        if reference_model_version != model_version:
            raise ValueError("evaluation reference must use the same model_version")

    data["quantiles"] = {format(level, ".15g"): normalized[level] for level in levels}
    data["periods"] = normalized_periods
    data["limitations"] = limitation_strings
    return data


def serialize_forecast_artifact(
    artifact: object,
    *,
    expected_model_version: str | None = None,
    expected_unit: str | None = None,
) -> str:
    """Validate and serialize an artifact using canonical UTF-8 JSON semantics."""
    validated = validate_forecast_artifact(
        artifact, expected_model_version=expected_model_version, expected_unit=expected_unit
    )
    return json.dumps(
        validated, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )


def deserialize_forecast_artifact(
    payload: str | bytes,
    *,
    expected_model_version: str | None = None,
    expected_unit: str | None = None,
) -> dict[str, object]:
    """Parse strict JSON, reject duplicate keys/non-finite constants, and validate v1."""

    def unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate JSON object key: {key}")
            result[key] = value
        return result

    try:
        parsed: object = json.loads(
            payload,
            object_pairs_hook=unique_object,
            parse_constant=lambda value: (_ for _ in ()).throw(
                ValueError(f"non-finite JSON number is not allowed: {value}")
            ),
        )
    except (json.JSONDecodeError, UnicodeDecodeError, TypeError) as exc:
        raise ValueError("artifact payload must be valid JSON") from exc
    return validate_forecast_artifact(
        parsed, expected_model_version=expected_model_version, expected_unit=expected_unit
    )
