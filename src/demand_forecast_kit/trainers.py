"""Deterministic, leakage-aware trainer for the seasonal-naive adapter."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from math import isfinite
from typing import Any

from demand_forecast_kit.lifecycle import (
    MAX_RETRAINING_HISTORY_ROWS,
    TrainingContext,
    TrainingResult,
)
from demand_forecast_kit.models.seasonal_naive import SeasonalNaiveAdapter

SEASONAL_NAIVE_MEDIA_TYPE = "application/vnd.demand-forecast-kit.seasonal-naive+json"


def _mae(
    history: Sequence[float],
    season_length: int,
    start: int,
    end: int,
    context: TrainingContext,
) -> float:
    adapter = SeasonalNaiveAdapter(season_length=season_length)
    errors: list[float] = []
    for index in range(start, end):
        context.checkpoint()
        prediction = adapter.predict(
            "training-validation",
            history[:index],
            horizon=1,
            quantile_levels=(0.5,),
            seed=0,
        )
        errors.append(abs(history[index] - prediction.quantiles[0.5][0]))
    return sum(errors) / len(errors)


def train_seasonal_naive(
    request: dict[str, Any], history: Sequence[float], context: TrainingContext
) -> TrainingResult:
    """Select a seasonal period on a calibration window and score once on a later holdout."""
    context.checkpoint()
    values = tuple(float(value) for value in history)
    if len(values) < 35:
        raise ValueError("seasonal-naive retraining requires at least 35 observations")
    if any(not isfinite(value) or value < 0 for value in values):
        raise ValueError("training history must contain finite non-negative demand")

    train_end = max(14, int(len(values) * 0.60))
    calibration_end = max(train_end + 7, int(len(values) * 0.80))
    if len(values) - calibration_end < 7:
        raise ValueError("training history must leave at least seven holdout observations")

    candidates = (1, 7, 14)
    calibration_scores = {
        period: _mae(values, period, train_end, calibration_end, context) for period in candidates
    }
    selected_period = min(candidates, key=lambda period: (calibration_scores[period], period))
    holdout_start = calibration_end
    candidate_mae = _mae(values, selected_period, holdout_start, len(values), context)
    baseline_mae = _mae(values, 7, holdout_start, len(values), context)
    sample_count = len(values) - holdout_start

    dataset_bytes = json.dumps(values, separators=(",", ":"), allow_nan=False).encode("utf-8")
    dataset_fingerprint = hashlib.sha256(dataset_bytes).hexdigest()
    training_cutoff = str(request.get("training_cutoff", "unknown"))
    context.checkpoint()
    resource_usage = context.resource_usage()
    evaluation = {
        "schema_version": 1,
        "resource_usage": resource_usage,
        "method": "expanding_window_one_step_prequential",
        "selection_window": {"start_index": train_end, "end_index_exclusive": calibration_end},
        "holdout_window": {"start_index": holdout_start, "end_index_exclusive": len(values)},
        "calibration_mae_by_season_length": {
            str(period): score for period, score in calibration_scores.items()
        },
        "candidate_holdout_mae": candidate_mae,
        "seasonal_naive_7_holdout_mae": baseline_mae,
        "holdout_sample_count": sample_count,
        "training_observation_count": len(values),
        "history_limit": MAX_RETRAINING_HISTORY_ROWS,
        "dataset_fingerprint": dataset_fingerprint,
        "training_cutoff": training_cutoff,
        "holdout_used_for_selection": False,
    }
    evaluation_report = json.dumps(
        evaluation, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    artifact = {
        "schema_version": 1,
        "model_id": "seasonal-naive",
        "season_length": selected_period,
        "dataset_fingerprint": dataset_fingerprint,
        "training_cutoff": training_cutoff,
        "trainer_version": "seasonal-naive-governed-v1",
    }
    artifact_bytes = json.dumps(
        artifact, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    model_version = f"candidate-{hashlib.sha256(artifact_bytes).hexdigest()[:16]}"
    artifact["model_version"] = model_version
    artifact_bytes = json.dumps(
        artifact, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    return TrainingResult(
        model_version=model_version,
        baseline_mae=candidate_mae,
        sample_count=sample_count,
        artifact_payload=artifact_bytes,
        evaluation_report=evaluation_report,
        media_type=SEASONAL_NAIVE_MEDIA_TYPE,
        metadata={
            "dataset_fingerprint": dataset_fingerprint,
            "training_cutoff": training_cutoff,
            "season_length": selected_period,
            "holdout_sample_count": sample_count,
            "training_observation_count": len(values),
            "history_limit": MAX_RETRAINING_HISTORY_ROWS,
            "trainer_version": "seasonal-naive-governed-v1",
            "resource_usage": resource_usage,
        },
    )
