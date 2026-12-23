from __future__ import annotations

import argparse
import json
import math
from datetime import datetime
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker


def timestamp(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("timestamps must include an explicit timezone")
    return parsed


def validate_semantics(artifact: dict[str, Any]) -> None:
    origin = timestamp(artifact["forecast_origin"])
    cutoff = timestamp(artifact["training_cutoff"])
    generated = timestamp(artifact["generated_at"])
    if cutoff > origin or generated < origin:
        raise ValueError("forecast chronology is invalid")

    horizon = artifact["horizon"]
    periods = artifact["periods"]
    if len(periods) != horizon:
        raise ValueError("period count does not match horizon")
    previous_end = None
    for period in periods:
        start, end = timestamp(period["start"]), timestamp(period["end"])
        if start >= end or start < origin or (previous_end is not None and start < previous_end):
            raise ValueError("forecast period boundaries are invalid or overlap")
        previous_end = end

    levels = sorted((float(level), values) for level, values in artifact["quantiles"].items())
    if not any(level == 0.5 for level, _ in levels):
        raise ValueError("median quantile 0.5 is required")
    for level, values in levels:
        if not 0.0 < level < 1.0 or len(values) != horizon:
            raise ValueError("quantile level or horizon length is invalid")
        if any(not math.isfinite(value) or value < 0 for value in values):
            raise ValueError("quantile values must be finite and non-negative")
    for step in range(horizon):
        if any(
            left[1][step] > right[1][step]
            for left, right in zip(levels, levels[1:], strict=False)
        ):
            raise ValueError("quantile values cross at a forecast step")


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate a DFK forecast artifact independently.")
    parser.add_argument("artifact", type=Path)
    parser.add_argument("--expected-model-version")
    parser.add_argument("--expected-unit")
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[2]
    schema = json.loads(
        (root / "schemas" / "forecast-artifact-v1.schema.json").read_text(encoding="utf-8")
    )
    artifact = json.loads(args.artifact.read_text(encoding="utf-8"))
    Draft202012Validator(schema, format_checker=FormatChecker()).validate(artifact)
    validate_semantics(artifact)
    if args.expected_model_version and artifact["model_version"] != args.expected_model_version:
        raise ValueError("artifact model version is stale for this consumer")
    if args.expected_unit and artifact["unit"] != args.expected_unit:
        raise ValueError("artifact unit does not match this consumer")
    print(f"valid forecast artifact v1: {artifact['forecast_run_id']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
