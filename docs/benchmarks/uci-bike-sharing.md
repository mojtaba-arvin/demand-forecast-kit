# UCI Bike Sharing

This is a small, independent demand-forecasting dataset for exercising daily
aggregation and calendar/weather-aware operational demand pipelines. It is not
retail SKU sales, inventory, purchase-order or supplier lead-time evidence.

## Provenance

- Publisher: UCI Machine Learning Repository
- Dataset: Bike Sharing
- DOI: https://doi.org/10.24432/C5W894
- Canonical record: https://archive.ics.uci.edu/dataset/275/bike+sharing+dataset
- Archive: https://archive.ics.uci.edu/static/public/275/bike+sharing+dataset.zip
- License: CC BY 4.0 (verify the current publisher record and archive notice when
  retrieving a new copy).
- Contents: hourly and daily bike rental counts, with calendar, season and weather
  attributes; the hourly file is used by this adapter.

## Reproduction

Download and extract the canonical archive, then run the adapter from Python:

```python
from demand_forecast_kit.datasets import prepare_uci_bike_sharing

prepare_uci_bike_sharing(
    "data/bike-sharing/hour.csv",
    "artifacts/bike-sharing-daily.parquet",
)
```

The adapter requires `dteday` and `cnt`, validates parseable dates and finite,
non-negative counts, aggregates hourly rentals by day, and emits the common
`series_id,timestamp,demand` history contract. It does not silently treat
weather or calendar attributes as future-known covariates.

The raw archive is not committed. Record the archive SHA-256 and retrieval date
in any published benchmark report. The repository's existing dataset-independent
quality CI must not download this archive.

## Interpretation boundary

This source supports cross-domain demand-pipeline and forecasting smoke tests.
It cannot validate retail SKU forecast quality, intermittent-demand calibration,
inventory cost, stockout behavior or replenishment service levels. Keep those
claims gated by independently sourced retail evidence.
