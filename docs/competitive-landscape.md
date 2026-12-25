# Competitive Landscape

## Purpose and limits

This is a directional comparison of adjacent Python forecasting and data-workflow tools. It is not an exhaustive feature audit, benchmark, ranking, procurement recommendation, or claim of superiority. The products below overlap with parts of the forecasting workflow but do not necessarily target the same end-to-end operational use case.

## Adjacent tools

| Tool | Public category and overlap | Demand Forecast Kit distinction | First-party reference |
|---|---|---|---|
| Nixtla StatsForecast | High-performance statistical time-series forecasting, including common univariate forecasting models. | StatsForecast is a model library that can be used as an adapter. Demand Forecast Kit focuses on a reproducible demand-forecasting workflow that also covers evaluation, calibration, artifacts, and forecast-centric inventory planning. | [StatsForecast documentation](https://nixtlaverse.nixtla.io/statsforecast/) |
| Unit8 Darts | Python time-series forecasting library with a broad collection of forecasting models and utilities. | Darts is a general time-series toolkit. Demand Forecast Kit is focused on demand planning, SKU/location series, operational evaluation, and inventory/replenishment context. | [Darts documentation](https://unit8co.github.io/darts/) |
| Kedro | Framework for building reproducible data-science and machine-learning pipelines. | Kedro addresses pipeline organization and execution. Demand Forecast Kit provides domain-specific forecasting and planning capabilities rather than a general workflow framework. | [Kedro](https://kedro.org/) |

## Positioning

The product distinction is the combination of:

- Demand-oriented forecasting for SKU/location series.
- Probabilistic outputs and explicit uncertainty.
- Rolling-origin evaluation and calibration.
- Reproducible forecast artifacts and run evidence.
- Inventory and replenishment decision support.
- Replaceable model adapters and a Python-first integration surface.

These are product-positioning distinctions, not proof that the product matches every feature of the tools above or performs better on a particular dataset.

## Research follow-up

Compare concrete workflows with target users: data preparation, model selection, rolling-origin evaluation, calibration, forecast review, and inventory-policy evaluation. Use current first-party documentation for any future feature-level comparison because model coverage, APIs, licensing, and packaging can change.
