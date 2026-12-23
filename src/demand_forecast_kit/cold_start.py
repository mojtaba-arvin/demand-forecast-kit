"""Deterministic cold-start and sparse-series fallback qualification."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from math import isfinite
from typing import Literal

from demand_forecast_kit.feature_snapshots import FeatureSnapshot
from demand_forecast_kit.models.base import ForecastAdapter

ColdStartCohort = Literal[
    "zero_history",
    "short_history",
    "intermittent",
    "sparse",
    "out_of_domain",
    "eligible",
]
UncertaintyMethod = Literal[
    "conformal_intervals",
    "uncalibrated_baseline",
    "unavailable",
    "standard_routing",
]


@dataclass(frozen=True, slots=True)
class ColdStartPolicy:
    """Versioned, configurable thresholds; defaults are software policy, not fitted claims."""

    version: str = "1.0"
    min_history_observations: int = 28
    min_nonzero_observations: int = 3
    max_intermittent_nonzero_rate: float = 0.2
    min_peer_population: int = 5
    required_peer_feature_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.version.strip():
            raise ValueError("policy version must not be blank")
        for name, value in (
            ("min_history_observations", self.min_history_observations),
            ("min_nonzero_observations", self.min_nonzero_observations),
            ("min_peer_population", self.min_peer_population),
        ):
            if type(value) is not int or value < 1:
                raise ValueError(f"{name} must be a positive integer")
        if (
            not isfinite(self.max_intermittent_nonzero_rate)
            or not 0.0 < self.max_intermittent_nonzero_rate < 1.0
        ):
            raise ValueError("max_intermittent_nonzero_rate must be between zero and one")
        if (
            len(set(self.required_peer_feature_ids)) != len(self.required_peer_feature_ids)
            or any(not item.strip() for item in self.required_peer_feature_ids)
        ):
            raise ValueError("required_peer_feature_ids must be unique non-blank feature IDs")


@dataclass(frozen=True, slots=True)
class ColdStartDecision:
    """Auditable model/fallback choice for a series at one forecast origin."""

    series_id: str
    forecast_origin: str
    policy_version: str
    cohort: ColdStartCohort
    selected_model_id: str | None
    selected_model_version: str | None
    used_fallback: bool
    abstained: bool
    reason: str
    history_observations: int
    nonzero_observations: int
    nonzero_rate: float
    minimum_history_observations: int
    peer_population_count: int | None
    peer_population_available_at: str | None
    peer_transfer_eligible: bool
    feature_snapshot_id: str | None
    uncertainty_method: UncertaintyMethod
    limitations: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        """Return a deterministic JSON-compatible decision record."""
        return {
            "series_id": self.series_id,
            "forecast_origin": self.forecast_origin,
            "policy_version": self.policy_version,
            "cohort": self.cohort,
            "selected_model_id": self.selected_model_id,
            "selected_model_version": self.selected_model_version,
            "used_fallback": self.used_fallback,
            "abstained": self.abstained,
            "reason": self.reason,
            "history_observations": self.history_observations,
            "nonzero_observations": self.nonzero_observations,
            "nonzero_rate": self.nonzero_rate,
            "minimum_history_observations": self.minimum_history_observations,
            "peer_population_count": self.peer_population_count,
            "peer_population_available_at": self.peer_population_available_at,
            "peer_transfer_eligible": self.peer_transfer_eligible,
            "feature_snapshot_id": self.feature_snapshot_id,
            "uncertainty_method": self.uncertainty_method,
            "limitations": list(self.limitations),
        }


def _parse_origin(value: datetime | str) -> datetime:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str) and value.strip():
        try:
            parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("forecast_origin must be a timezone-aware ISO-8601 timestamp") from exc
    else:
        raise ValueError("forecast_origin must be a timezone-aware ISO-8601 timestamp")
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("forecast_origin must include an explicit timezone")
    return parsed.astimezone(UTC)


class ColdStartRouter:
    """Classify sparse cohorts and select an explicit, evidence-bounded fallback.

    Normal-history series are left to the existing ModelRouter. Peer transfer is
    not implemented here: the module only gates point-in-time eligibility and
    abstains rather than fabricating a forecast for zero-history series.
    """

    def __init__(
        self,
        adapters: Sequence[ForecastAdapter],
        *,
        policy: ColdStartPolicy | None = None,
    ) -> None:
        if not adapters:
            raise ValueError("at least one forecasting adapter is required")
        registry: dict[str, ForecastAdapter] = {}
        for adapter in adapters:
            model_id = adapter.model_id.strip()
            model_version = adapter.model_version.strip()
            if not model_id or not model_version:
                raise ValueError("every adapter must provide non-blank model_id and model_version")
            if model_id in registry:
                raise ValueError(f"duplicate model_id: {model_id}")
            registry[model_id] = adapter
        self._adapters = registry
        self.policy = policy or ColdStartPolicy()

    def select(
        self,
        series_id: str,
        history: Sequence[float],
        *,
        forecast_origin: datetime | str,
        horizon: int,
        feature_snapshot: FeatureSnapshot | None = None,
        peer_population_count: int | None = None,
        peer_population_available_at: datetime | str | None = None,
    ) -> ColdStartDecision:
        """Return a deterministic fallback decision without changing model policy."""
        if not series_id.strip():
            raise ValueError("series_id must not be blank")
        if type(horizon) is not int or horizon < 1:
            raise ValueError("horizon must be a positive integer")
        if peer_population_count is not None and (
            type(peer_population_count) is not int or peer_population_count < 0
        ):
            raise ValueError("peer_population_count must be a non-negative integer")
        if (peer_population_count is None) != (peer_population_available_at is None):
            raise ValueError(
                "peer_population_count and its availability timestamp must be supplied together"
            )

        origin = _parse_origin(forecast_origin)
        peer_population_origin = (
            _parse_origin(peer_population_available_at)
            if peer_population_available_at is not None
            else None
        )
        if peer_population_origin is not None and peer_population_origin > origin:
            raise ValueError("peer population was not available at forecast_origin")
        values = tuple(float(value) for value in history)
        if any(not isfinite(value) or value < 0.0 for value in values):
            raise ValueError("history values must be finite and non-negative")
        nonzero_count = sum(value > 0.0 for value in values)
        nonzero_rate = nonzero_count / len(values) if values else 0.0

        snapshot_id: str | None = None
        peer_features_available = False
        if feature_snapshot is not None:
            snapshot_origin = feature_snapshot.forecast_origin
            if _parse_origin(snapshot_origin) != origin:
                raise ValueError("feature snapshot forecast_origin must match the requested origin")
            if any(
                _parse_origin(observation.available_at) > origin
                for observation in feature_snapshot.observations
            ):
                raise ValueError(
                    "feature snapshot contains information unavailable at forecast_origin"
                )
            snapshot_id = feature_snapshot.snapshot_id
            if any(
                observation.series_id != series_id
                for observation in feature_snapshot.observations
            ):
                raise ValueError("peer feature snapshot must describe the target series")
            usable_feature_ids = {
                observation.feature_id
                for observation in feature_snapshot.observations
                if observation.value_status in {"observed", "known_future"}
                and observation.value is not None
            }
            peer_features_available = bool(self.policy.required_peer_feature_ids) and set(
                self.policy.required_peer_feature_ids
            ).issubset(usable_feature_ids)

        peer_transfer_eligible = (
            peer_features_available
            and peer_population_count is not None
            and peer_population_count >= self.policy.min_peer_population
            and peer_population_origin is not None
        )

        if not values:
            cohort: ColdStartCohort = (
                "out_of_domain"
                if peer_population_count is not None
                and peer_population_count < self.policy.min_peer_population
                else "zero_history"
            )
        elif len(values) < self.policy.min_history_observations:
            cohort = "short_history"
        elif nonzero_count < self.policy.min_nonzero_observations:
            cohort = "sparse"
        elif nonzero_rate <= self.policy.max_intermittent_nonzero_rate:
            cohort = "intermittent"
        else:
            cohort = "eligible"

        selected: ForecastAdapter | None = None
        used_fallback = False
        abstained = False
        uncertainty_method: UncertaintyMethod = "standard_routing"
        minimum_history = self.policy.min_history_observations
        limitations: list[str] = []

        if cohort == "eligible":
            reason = (
                "series meets configured history and activity thresholds; "
                "delegate to standard model routing"
            )
        elif cohort in {"zero_history", "out_of_domain"}:
            abstained = True
            uncertainty_method = "unavailable"
            if peer_transfer_eligible:
                reason = (
                    "origin-safe peer features and a sufficient peer population are available, "
                    "but no peer-transfer implementation is available; abstain rather than "
                    "fabricate a forecast"
                )
            elif cohort == "out_of_domain":
                reason = "no compatible peer population meets the configured minimum; abstain"
            else:
                reason = (
                    "no observed history is available and peer transfer is not qualified; abstain"
                )
            limitations.append("no forecast is produced for this cohort")
        elif cohort in {"short_history", "sparse"}:
            selected = self._adapters.get("seasonal-naive")
            used_fallback = selected is not None
            abstained = selected is None
            uncertainty_method = (
                "uncalibrated_baseline" if selected is not None else "unavailable"
            )
            reason = (
                "history or non-zero activity is below the configured minimum; "
                "use the seasonal-naive baseline only as an explicitly uncalibrated fallback"
                if selected is not None
                else (
                    "history or non-zero activity is below the configured minimum and "
                    "no baseline adapter is registered; abstain"
                )
            )
            limitations.append("seasonal-naive marginal intervals are not calibrated")
        else:
            minimum_history = max(self.policy.min_history_observations, 2 * horizon + 1)
            if len(values) >= minimum_history:
                selected = self._adapters.get("croston-optimized") or self._adapters.get("tsb")
            if selected is not None:
                uncertainty_method = "conformal_intervals"
                reason = (
                    "intermittent history meets the configured and conformal-window minimum; "
                    "use a Croston/TSB adapter"
                )
            else:
                selected = self._adapters.get("seasonal-naive")
                uncertainty_method = (
                    "uncalibrated_baseline" if selected is not None else "unavailable"
                )
                reason = (
                    "intermittent history is insufficient for conformal Croston/TSB intervals "
                    "or no intermittent adapter is registered; use an uncalibrated "
                    "seasonal-naive fallback"
                    if selected is not None
                    else "intermittent history lacks a suitable registered adapter; abstain"
                )
                if selected is not None:
                    limitations.append("seasonal-naive marginal intervals are not calibrated")
            used_fallback = selected is not None
            abstained = selected is None

        if selected is not None:
            limitations.append(
                "selection is a deterministic fallback rule, not evidence of model superiority"
            )

        return ColdStartDecision(
            series_id=series_id,
            forecast_origin=origin.isoformat(),
            policy_version=self.policy.version,
            cohort=cohort,
            selected_model_id=selected.model_id if selected is not None else None,
            selected_model_version=selected.model_version if selected is not None else None,
            used_fallback=used_fallback,
            abstained=abstained,
            reason=reason,
            history_observations=len(values),
            nonzero_observations=nonzero_count,
            nonzero_rate=nonzero_rate,
            minimum_history_observations=minimum_history,
            peer_population_count=peer_population_count,
            peer_population_available_at=(
                peer_population_origin.isoformat()
                if peer_population_origin is not None
                else None
            ),
            peer_transfer_eligible=peer_transfer_eligible,
            feature_snapshot_id=snapshot_id,
            uncertainty_method=uncertainty_method,
            limitations=tuple(limitations),
        )
