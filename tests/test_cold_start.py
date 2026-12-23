from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

import pytest

from demand_forecast_kit.cold_start import ColdStartPolicy, ColdStartRouter
from demand_forecast_kit.contracts import QuantileForecast
from demand_forecast_kit.feature_snapshots import FeatureObservation, build_feature_snapshot

_ORIGIN = datetime(2026, 1, 1, tzinfo=UTC)
_FINGERPRINT = "sha256:" + "a" * 64


class StubAdapter:
    def __init__(self, model_id: str, model_version: str = "1.0") -> None:
        self._model_id = model_id
        self._model_version = model_version

    @property
    def model_id(self) -> str:
        return self._model_id

    @property
    def model_version(self) -> str:
        return self._model_version

    def predict(
        self,
        series_id: str,
        history: Sequence[float],
        *,
        horizon: int,
        quantile_levels: Sequence[float],
        seed: int,
    ) -> QuantileForecast:
        center = sum(history) / len(history)
        return QuantileForecast(
            series_id,
            {level: tuple(center for _ in range(horizon)) for level in quantile_levels},
        )


def make_router(
    *,
    policy: ColdStartPolicy | None = None,
    model_ids: tuple[str, ...] = ("seasonal-naive", "croston-optimized", "tsb"),
) -> ColdStartRouter:
    return ColdStartRouter(
        [StubAdapter(model_id) for model_id in model_ids],
        policy=policy or ColdStartPolicy(required_peer_feature_ids=("category",)),
    )


def make_snapshot(*, value_status: str = "observed"):
    kwargs: dict[str, object] = {}
    event_time = _ORIGIN - timedelta(days=1)
    if value_status == "forecasted":
        event_time = _ORIGIN + timedelta(days=1)
        kwargs = {"forecast_model_id": "metadata-forecast", "forecast_model_version": "1.0"}
    observation = FeatureObservation(
        feature_id="category",
        series_id="new-sku",
        event_time=event_time,
        available_at=_ORIGIN,
        value="beverage",
        value_status=value_status,
        unit="category",
        source_id="catalog",
        source_fingerprint=_FINGERPRINT,
        transform_id="identity",
        transform_version="1.0",
        **kwargs,
    )
    return build_feature_snapshot([observation], forecast_origin=_ORIGIN)


def test_zero_history_abstains_instead_of_fabricating_a_forecast() -> None:
    decision = make_router().select(
        "new-sku",
        [],
        forecast_origin=_ORIGIN,
        horizon=7,
    )

    assert decision.cohort == "zero_history"
    assert decision.abstained
    assert not decision.used_fallback
    assert decision.selected_model_id is None
    assert decision.uncertainty_method == "unavailable"
    assert "no forecast is produced" in decision.limitations[0]


def test_zero_history_peer_transfer_is_only_eligible_with_origin_safe_features_and_peers() -> None:
    snapshot = make_snapshot()
    decision = make_router().select(
        "new-sku",
        [],
        forecast_origin=_ORIGIN,
        horizon=7,
        feature_snapshot=snapshot,
        peer_population_count=10,
        peer_population_available_at=_ORIGIN,
    )

    assert decision.cohort == "zero_history"
    assert decision.peer_transfer_eligible
    assert decision.feature_snapshot_id == snapshot.snapshot_id
    assert decision.abstained
    assert decision.selected_model_id is None
    assert "no peer-transfer implementation is available" in decision.reason


def test_peer_population_requires_an_origin_availability_timestamp() -> None:
    with pytest.raises(ValueError, match="must be supplied together"):
        make_router().select(
            "new-sku",
            [],
            forecast_origin=_ORIGIN,
            horizon=7,
            feature_snapshot=make_snapshot(),
            peer_population_count=10,
        )
    with pytest.raises(ValueError, match="not available at forecast_origin"):
        make_router().select(
            "new-sku",
            [],
            forecast_origin=_ORIGIN,
            horizon=7,
            feature_snapshot=make_snapshot(),
            peer_population_count=10,
            peer_population_available_at=_ORIGIN + timedelta(seconds=1),
        )


def test_peer_transfer_requires_explicit_feature_policy() -> None:
    router = ColdStartRouter([StubAdapter("seasonal-naive")])
    decision = router.select(
        "new-sku",
        [],
        forecast_origin=_ORIGIN,
        horizon=7,
        feature_snapshot=make_snapshot(),
        peer_population_count=10,
        peer_population_available_at=_ORIGIN,
    )
    assert not decision.peer_transfer_eligible
    assert decision.abstained


def test_peer_snapshot_must_describe_the_target_series() -> None:
    observation = FeatureObservation(
        feature_id="category",
        series_id="different-sku",
        event_time=_ORIGIN - timedelta(days=1),
        available_at=_ORIGIN,
        value="beverage",
        value_status="observed",
        unit="category",
        source_id="catalog",
        source_fingerprint=_FINGERPRINT,
    )
    snapshot = build_feature_snapshot([observation], forecast_origin=_ORIGIN)
    with pytest.raises(ValueError, match="must describe the target series"):
        make_router().select(
            "new-sku",
            [],
            forecast_origin=_ORIGIN,
            horizon=7,
            feature_snapshot=snapshot,
            peer_population_count=10,
            peer_population_available_at=_ORIGIN,
        )


def test_empty_peer_population_is_out_of_domain_and_abstains() -> None:
    decision = make_router().select(
        "new-sku",
        [],
        forecast_origin=_ORIGIN,
        horizon=7,
        feature_snapshot=make_snapshot(),
        peer_population_count=0,
        peer_population_available_at=_ORIGIN,
    )

    assert decision.cohort == "out_of_domain"
    assert decision.abstained
    assert not decision.peer_transfer_eligible


def test_short_history_uses_explicit_uncalibrated_baseline() -> None:
    decision = make_router().select(
        "sku-short",
        [2.0, 3.0, 2.0],
        forecast_origin=_ORIGIN,
        horizon=7,
    )

    assert decision.cohort == "short_history"
    assert decision.selected_model_id == "seasonal-naive"
    assert decision.selected_model_version == "1.0"
    assert decision.used_fallback
    assert not decision.abstained
    assert decision.uncertainty_method == "uncalibrated_baseline"
    assert decision.minimum_history_observations == 28


def test_sparse_series_uses_baseline_without_claiming_calibration() -> None:
    decision = make_router().select(
        "sku-sparse",
        [0.0] * 27 + [4.0],
        forecast_origin=_ORIGIN,
        horizon=7,
    )

    assert decision.cohort == "sparse"
    assert decision.nonzero_observations == 1
    assert decision.selected_model_id == "seasonal-naive"
    assert decision.uncertainty_method == "uncalibrated_baseline"


def test_intermittent_series_prefers_croston_when_conformal_history_is_sufficient() -> None:
    decision = make_router().select(
        "sku-intermittent",
        [0.0] * 27 + [2.0, 0.0, 3.0, 0.0, 4.0],
        forecast_origin=_ORIGIN,
        horizon=7,
    )

    assert decision.cohort == "intermittent"
    assert decision.nonzero_rate == pytest.approx(3 / 32)
    assert decision.selected_model_id == "croston-optimized"
    assert decision.minimum_history_observations == 28
    assert decision.uncertainty_method == "conformal_intervals"


def test_intermittent_series_uses_tsb_when_croston_is_unavailable() -> None:
    decision = make_router(model_ids=("tsb",)).select(
        "sku-intermittent",
        [0.0] * 27 + [2.0, 0.0, 3.0, 0.0, 4.0],
        forecast_origin=_ORIGIN,
        horizon=7,
    )

    assert decision.cohort == "intermittent"
    assert decision.selected_model_id == "tsb"
    assert decision.uncertainty_method == "conformal_intervals"


def test_intermittent_series_falls_back_when_conformal_window_is_too_short() -> None:
    policy = ColdStartPolicy(
        min_history_observations=5,
        max_intermittent_nonzero_rate=0.25,
    )
    decision = make_router(policy=policy).select(
        "sku-intermittent",
        [0.0] * 7 + [2.0, 0.0, 3.0, 0.0, 4.0],
        forecast_origin=_ORIGIN,
        horizon=6,
    )

    assert decision.cohort == "intermittent"
    assert decision.minimum_history_observations == 13
    assert decision.selected_model_id == "seasonal-naive"
    assert decision.uncertainty_method == "uncalibrated_baseline"


def test_missing_intermittent_adapters_use_baseline_or_abstain() -> None:
    decision = make_router(model_ids=("seasonal-naive",)).select(
        "sku-intermittent",
        [0.0] * 27 + [2.0, 0.0, 3.0, 0.0, 4.0],
        forecast_origin=_ORIGIN,
        horizon=7,
    )
    assert decision.selected_model_id == "seasonal-naive"
    assert decision.used_fallback

    no_baseline = make_router(model_ids=("unrelated",)).select(
        "sku-intermittent",
        [0.0] * 27 + [2.0, 0.0, 3.0, 0.0, 4.0],
        forecast_origin=_ORIGIN,
        horizon=7,
    )
    assert no_baseline.abstained
    assert no_baseline.selected_model_id is None


def test_eligible_series_is_left_to_existing_model_router() -> None:
    decision = make_router().select(
        "sku-established",
        [float(index % 5 + 1) for index in range(28)],
        forecast_origin=_ORIGIN,
        horizon=7,
    )

    assert decision.cohort == "eligible"
    assert decision.selected_model_id is None
    assert not decision.used_fallback
    assert not decision.abstained
    assert decision.uncertainty_method == "standard_routing"


def test_peer_transfer_rejects_mismatched_snapshot_origin() -> None:
    with pytest.raises(ValueError, match="must match"):
        make_router().select(
            "new-sku",
            [],
            forecast_origin=_ORIGIN + timedelta(days=1),
            horizon=7,
            feature_snapshot=make_snapshot(),
            peer_population_count=10,
            peer_population_available_at=_ORIGIN,
        )


def test_forecasted_metadata_is_not_eligible_for_peer_transfer() -> None:
    decision = make_router().select(
        "new-sku",
        [],
        forecast_origin=_ORIGIN,
        horizon=7,
        feature_snapshot=make_snapshot(value_status="forecasted"),
        peer_population_count=10,
        peer_population_available_at=_ORIGIN,
    )

    assert not decision.peer_transfer_eligible
    assert decision.abstained


def test_decision_is_json_compatible_and_deterministic() -> None:
    router = make_router()
    first = router.select("sku-short", [1.0, 0.0], forecast_origin=_ORIGIN, horizon=3)
    second = router.select("sku-short", [1.0, 0.0], forecast_origin=_ORIGIN, horizon=3)

    assert first.to_dict() == second.to_dict()
    assert json.dumps(first.to_dict(), sort_keys=True) == json.dumps(
        second.to_dict(), sort_keys=True
    )


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"min_history_observations": 0}, "positive integer"),
        ({"min_nonzero_observations": 0}, "positive integer"),
        ({"min_peer_population": 0}, "positive integer"),
        ({"max_intermittent_nonzero_rate": 1.0}, "between zero and one"),
        ({"required_peer_feature_ids": ("",)}, "unique non-blank"),
        ({"required_peer_feature_ids": ("category", "category")}, "unique non-blank"),
    ],
)
def test_policy_rejects_invalid_thresholds(kwargs: dict[str, object], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        ColdStartPolicy(**kwargs)  # type: ignore[arg-type]


def test_router_rejects_invalid_history_and_duplicate_models() -> None:
    with pytest.raises(ValueError, match="finite and non-negative"):
        make_router().select(
            "sku-invalid",
            [1.0, float("nan")],
            forecast_origin=_ORIGIN,
            horizon=3,
        )
    with pytest.raises(ValueError, match="duplicate model_id"):
        make_router(model_ids=("seasonal-naive", "seasonal-naive"))
