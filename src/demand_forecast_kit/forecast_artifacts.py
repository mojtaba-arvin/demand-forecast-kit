"""Portable, versioned forecast artifact contract and deterministic JSON codec."""

from __future__ import annotations

import json
import math
import re
from collections.abc import Mapping
from datetime import datetime
from typing import Any

CONTRACT_VERSION = "1.0"
_FINGERPRINT_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
_UNIT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._*/^()%-]*$")


def _timestamp(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{field} must be an ISO-8601 timestamp with an explicit timezone")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} must be a valid ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must include an explicit timezone")
    return parsed


def _nonblank(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value


def _fingerprint(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _FINGERPRINT_RE.fullmatch(value):
        raise ValueError(f"{field} must use sha256:<64 lowercase hex characters>")
    return value


def validate_forecast_artifact(
    artifact: Mapping[str, Any],
    *,
    expected_model_version: str | None = None,
    expected_unit: str | None = None,
) -> dict[str, Any]:
    """Validate a v1 artifact and return a detached JSON-compatible dictionary.

    The payload is deliberately transport-neutral. A consumer can call this
    function without loading model adapters, data readers, or DFK internals.
    """
    if not isinstance(artifact, Mapping):
        raise ValueError("artifact must be a mapping")
    data = dict(artifact)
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
    if not _UNIT_RE.fullmatch(data["unit"]):
        raise ValueError("unit must be a compact UCUM-style or domain-specific unit code")
    if expected_unit is not None and data["unit"] != expected_unit:
        raise ValueError("unit mismatch: artifact unit does not match expected_unit")
    if expected_model_version is not None and data["model_version"] != expected_model_version:
        raise ValueError("stale model version does not match expected_model_version")

    status = data["status"]
    if not isinstance(status, str) or status not in {"complete", "partial", "fallback"}:
        raise ValueError("status must be complete, partial, or fallback")
    limitations = data["limitations"]
    if not isinstance(limitations, list) or any(
        not isinstance(item, str) or not item.strip() for item in limitations
    ):
        raise ValueError("limitations must be a list of non-empty strings")
    if status in {"partial", "fallback"} and not limitations:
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

    horizon = data["horizon"]
    if type(horizon) is not int or horizon < 1:
        raise ValueError("horizon must be a positive integer")

    periods = data["periods"]
    if not isinstance(periods, list) or len(periods) != horizon:
        raise ValueError("periods must contain exactly one boundary pair per horizon step")
    previous_end: datetime | None = None
    for index, period in enumerate(periods):
        if not isinstance(period, Mapping) or set(period) != {"start", "end"}:
            raise ValueError(f"periods[{index}] must contain only start and end")
        start = _timestamp(period["start"], f"periods[{index}].start")
        end = _timestamp(period["end"], f"periods[{index}].end")
        if start >= end:
            raise ValueError(f"periods[{index}] start must be earlier than end")
        if start < origin:
            raise ValueError(f"periods[{index}] starts before forecast_origin")
        if previous_end is not None and start < previous_end:
            raise ValueError("forecast periods must be ordered and non-overlapping")
        previous_end = end

    quantiles = data["quantiles"]
    if not isinstance(quantiles, Mapping) or not quantiles:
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
        if not isinstance(raw_values, (list, tuple)) or len(raw_values) != horizon:
            raise ValueError("each quantile must contain exactly horizon values")
        values: list[float] = []
        for value in raw_values:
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
    reference = data["evaluation_reference"]
    if reference is not None:
        if not isinstance(reference, Mapping):
            raise ValueError("evaluation_reference must be an object or null")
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
        if type(reference["schema_version"]) is not int or reference["schema_version"] < 1:
            raise ValueError("evaluation_reference.schema_version must be a positive integer")
        _nonblank(reference["model_id"], "evaluation_reference.model_id")
        _nonblank(reference["model_version"], "evaluation_reference.model_version")
        if reference["dataset_fingerprint"] != dataset_fingerprint:
            raise ValueError("evaluation reference must use the same dataset fingerprint")
        if reference["model_id"] != data["model_id"]:
            raise ValueError("evaluation reference must use the same model_id")
        if reference["model_version"] != data["model_version"]:
            raise ValueError("evaluation reference must use the same model_version")

    data["quantiles"] = {format(level, ".15g"): normalized[level] for level in levels}
    data["periods"] = [{"start": period["start"], "end": period["end"]} for period in periods]
    data["limitations"] = list(limitations)
    return data


def serialize_forecast_artifact(
    artifact: Mapping[str, Any],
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
) -> dict[str, Any]:
    """Parse strict JSON, reject duplicate keys/non-finite constants, and validate v1."""

    def unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate JSON object key: {key}")
            result[key] = value
        return result

    try:
        parsed = json.loads(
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
