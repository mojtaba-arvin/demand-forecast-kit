from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, FormatChecker

from demand_forecast_kit.forecast_artifacts import (
    CONTRACT_VERSION,
    deserialize_forecast_artifact,
    serialize_forecast_artifact,
    validate_forecast_artifact,
)

ROOT = Path(__file__).parents[1]
FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def artifact() -> dict:
    return {
        "contract_version": CONTRACT_VERSION,
        "forecast_run_id": "run-2026-12-23-001",
        "series_id": "sku-17:warehouse-2",
        "series_grain": "item-location",
        "target": "demand",
        "unit": "each",
        "forecast_origin": "2026-12-01T00:00:00Z",
        "training_cutoff": "2026-11-30T23:59:59Z",
        "generated_at": "2026-12-01T00:00:02Z",
        "horizon": 2,
        "frequency": "P1D",
        "timezone": "UTC",
        "periods": [
            {"start": "2026-12-01T00:00:00Z", "end": "2026-12-02T00:00:00Z"},
            {"start": "2026-12-02T00:00:00Z", "end": "2026-12-03T00:00:00Z"},
        ],
        "quantiles": {"0.1": [2, 3], "0.5": [4, 5], "0.9": [7, 9]},
        "model_id": "seasonal-naive",
        "model_version": "2.1.0",
        "feature_snapshot_id": "no-exogenous-features",
        "dataset_fingerprint": "sha256:" + "a" * 64,
        "evaluation_reference": None,
        "limitations": ["synthetic fixture; not empirical retail evidence"],
        "status": "complete",
    }


def _golden(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_artifact_round_trip_is_deterministic(artifact: dict) -> None:
    first = serialize_forecast_artifact(artifact)
    second = serialize_forecast_artifact(dict(reversed(list(artifact.items()))))

    assert first == second
    assert deserialize_forecast_artifact(first) == validate_forecast_artifact(artifact)


def test_point_forecast_uses_median_only(artifact: dict) -> None:
    artifact["quantiles"] = {"0.5": [4, 5]}

    restored = deserialize_forecast_artifact(serialize_forecast_artifact(artifact))

    assert restored["quantiles"] == {"0.5": [4.0, 5.0]}


def test_golden_fixtures_cover_all_supported_outcomes() -> None:
    schema = json.loads(
        (ROOT / "schemas" / "forecast-artifact-v1.schema.json").read_text(encoding="utf-8")
    )
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    names = {
        "forecast-artifact-v1-point.json",
        "forecast-artifact-v1-probabilistic.json",
        "forecast-artifact-v1-fallback.json",
        "forecast-artifact-v1-partial.json",
    }
    assert names.issubset({path.name for path in FIXTURES.glob("*.json")})
    for name in sorted(names):
        payload = _golden(name)
        validator.validate(payload)
        assert deserialize_forecast_artifact(serialize_forecast_artifact(payload)) == payload


def test_evaluation_reference_binds_dataset_and_model(artifact: dict) -> None:
    artifact["evaluation_reference"] = {
        "artifact_sha256": "sha256:" + "b" * 64,
        "schema_version": 2,
        "dataset_fingerprint": artifact["dataset_fingerprint"],
        "model_id": artifact["model_id"],
        "model_version": artifact["model_version"],
    }
    assert (
        validate_forecast_artifact(artifact)["evaluation_reference"]
        == artifact["evaluation_reference"]
    )

    artifact["evaluation_reference"]["dataset_fingerprint"] = "sha256:" + "c" * 64
    with pytest.raises(ValueError, match="same dataset fingerprint"):
        validate_forecast_artifact(artifact)

    artifact["evaluation_reference"]["dataset_fingerprint"] = artifact["dataset_fingerprint"]
    artifact["model_version"] = "2.2.0"
    with pytest.raises(ValueError, match="same model_version"):
        validate_forecast_artifact(artifact)


def test_fallback_and_partial_states_require_explanations(artifact: dict) -> None:
    artifact["status"] = "fallback"
    artifact["fallback_reason"] = "primary model unavailable"
    artifact["limitations"] = ["fallback model used; review before operational promotion"]
    assert validate_forecast_artifact(artifact)["status"] == "fallback"

    del artifact["fallback_reason"]
    with pytest.raises(ValueError, match="fallback_reason"):
        validate_forecast_artifact(artifact)

    artifact["status"] = "partial"
    artifact["limitations"] = []
    with pytest.raises(ValueError, match="at least one limitation"):
        validate_forecast_artifact(artifact)


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("contract_version", "2.0", "major version"),
        ("forecast_run_id", " ", "forecast_run_id"),
        ("unit", "cases per day", "unit"),
        ("training_cutoff", "2026-12-01T00:00:00", "explicit timezone"),
        ("dataset_fingerprint", "sha256:abc", "dataset_fingerprint"),
        ("horizon", 0, "positive integer"),
        ("model_version", "1.0", "stale model version"),
    ],
)
def test_invalid_artifact_metadata_is_rejected(
    artifact: dict, field: str, value: object, message: str
) -> None:
    artifact[field] = value
    expected = "2.1.0" if field == "model_version" else None

    with pytest.raises(ValueError, match=message):
        validate_forecast_artifact(artifact, expected_model_version=expected)


def test_consumer_expected_unit_mismatch_is_rejected(artifact: dict) -> None:
    with pytest.raises(ValueError, match="unit mismatch"):
        validate_forecast_artifact(artifact, expected_unit="kg")


def test_missing_lineage_is_rejected(artifact: dict) -> None:
    del artifact["feature_snapshot_id"]

    with pytest.raises(ValueError, match="missing required"):
        validate_forecast_artifact(artifact)


def test_unknown_fields_are_rejected(artifact: dict) -> None:
    artifact["unreviewed_field"] = True

    with pytest.raises(ValueError, match="unknown artifact fields"):
        validate_forecast_artifact(artifact)


def test_training_cutoff_cannot_follow_forecast_origin(artifact: dict) -> None:
    artifact["training_cutoff"] = "2026-12-02T00:00:00Z"

    with pytest.raises(ValueError, match="training_cutoff"):
        validate_forecast_artifact(artifact)


def test_period_boundaries_must_have_positive_duration(artifact: dict) -> None:
    artifact["periods"][0]["end"] = artifact["periods"][0]["start"]

    with pytest.raises(ValueError, match="earlier than end"):
        validate_forecast_artifact(artifact)


def test_periods_must_match_horizon_and_not_overlap(artifact: dict) -> None:
    artifact["periods"][1]["start"] = "2026-12-01T12:00:00Z"

    with pytest.raises(ValueError, match="non-overlapping"):
        validate_forecast_artifact(artifact)


def test_quantiles_require_median_and_must_be_monotone_and_finite(artifact: dict) -> None:
    del artifact["quantiles"]["0.5"]
    with pytest.raises(ValueError, match="0.5 median"):
        validate_forecast_artifact(artifact)

    artifact["quantiles"] = {"0.1": [2, 3], "0.5": [4, 5], "0.9": [1, 9]}
    with pytest.raises(ValueError, match="non-decreasing"):
        validate_forecast_artifact(artifact)

    artifact["quantiles"]["0.9"] = [float("nan"), 9]
    with pytest.raises(ValueError, match="finite"):
        validate_forecast_artifact(artifact)


def test_duplicate_json_keys_and_non_finite_constants_are_rejected(artifact: dict) -> None:
    payload = serialize_forecast_artifact(artifact)
    duplicate = payload[:-1] + ',"horizon":2}'

    with pytest.raises(ValueError, match="duplicate JSON object key"):
        deserialize_forecast_artifact(duplicate)
    with pytest.raises(ValueError, match="non-finite"):
        deserialize_forecast_artifact(payload.replace('"horizon":2', '"horizon":NaN'))


def test_consumer_example_validates_without_importing_demand_forecast_kit() -> None:
    script = ROOT / "examples" / "forecast-artifact-consumer" / "validate.py"
    fixture = FIXTURES / "forecast-artifact-v1-probabilistic.json"
    result = subprocess.run(
        [
            sys.executable,
            str(script),
            str(fixture),
            "--expected-model-version",
            "2.1.0",
            "--expected-unit",
            "each",
        ],
        check=False,
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": ""},
    )

    assert result.returncode == 0, result.stderr
    assert "valid forecast artifact v1" in result.stdout
