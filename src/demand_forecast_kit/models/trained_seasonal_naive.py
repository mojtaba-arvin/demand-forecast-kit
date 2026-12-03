"""Loader-backed seasonal-naive adapter for immutable trained candidates."""

from __future__ import annotations

from collections.abc import Sequence

from demand_forecast_kit.contracts import QuantileForecast
from demand_forecast_kit.models.seasonal_naive import SeasonalNaiveAdapter


class TrainedSeasonalNaiveAdapter:
    """Seasonal-naive adapter whose version is tied to a registered candidate artifact."""

    def __init__(self, model_version: str, season_length: int) -> None:
        if not model_version.strip():
            raise ValueError("model_version must not be blank")
        self._model_version = model_version
        self._adapter = SeasonalNaiveAdapter(season_length=season_length)

    @property
    def model_id(self) -> str:
        return "seasonal-naive"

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
        seed: int = 0,
    ) -> QuantileForecast:
        return self._adapter.predict(
            series_id,
            history,
            horizon=horizon,
            quantile_levels=quantile_levels,
            seed=seed,
        )
