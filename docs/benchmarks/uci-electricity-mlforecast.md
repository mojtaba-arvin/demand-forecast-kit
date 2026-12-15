# UCI Electricity global-panel MLForecast comparison

**Related issue:** [#402](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/402)

## Purpose and evidence class

This is an independent cross-domain replication of global panel forecasting. It uses
370 electricity-client series from a distinct source population, not a second retail
population. Its results can test whether global MLForecast behavior repeats outside
the first retailer sample, but cannot establish retail SKU accuracy, stockout behavior,
inventory savings, or replenishment performance.

## Provenance

- Creator: Artur Trindade
- Citation: Trindade, A. (2015). *ElectricityLoadDiagrams20112014*. UCI Machine Learning Repository.
- DOI: https://doi.org/10.24432/C58C86
- Source: https://archive.ics.uci.edu/dataset/321/electricity
- License: CC BY 4.0
- Source file: official `LD2011_2014.txt.zip` archive; raw file SHA-256 is recorded in the output.
- The raw archive is downloaded during the workflow and is never committed.

## Preprocessing and cohort protocol

The source contains 15-minute kW observations. Each observation is divided by four
to convert to kWh and summed by client and Portuguese-local calendar day. Source DST
semantics and leading zeroes are preserved; timestamps are not reinterpreted as UTC.

Cohorts are frozen using only the first 365 calendar days:
- dense: at least 50% active days;
- intermittent: at least 5% but below 50%;
- very-intermittent: below 5%, with at least eight active days.

Within each cohort, series are selected deterministically by SHA-256 ordering.
The default selects up to 20 client series per cohort. Future observations cannot
change cohort membership or selection.

## Comparison

- Global candidate: one MLForecast + LightGBM model trained on the complete panel at
  each forecast origin.
- Per-series baselines: LightGBM and applicable StatsForecast models, plus Seasonal
  Naive as a reference.
- Shared protocol within this dataset: 365-day expanding initial history, 7-day
  forecast horizon, 90-day origin step, weekly seasonality, no future covariates.
- Primary outcomes: per-series mean MASE and WAPE across rolling origins.
- Secondary outcome: absolute mean signed bias.
- Rolling-origin folds are aggregated within client series before paired inference.
- Paired bootstrap confidence intervals and sign-flip p-values use client series as
  the independent cluster. Holm correction is applied across the predeclared
  model × cohort × primary-metric family within this dataset.

## Interpretation limits

This benchmark uses daily electricity consumption and a different time-series
population from retail transactions. Its frequency, horizon, activity profile and
business meaning differ from the UCI Online Retail experiment; scores are not pooled
or compared numerically across datasets. A positive result is cross-domain evidence
for global panel learning only. It is not a second retail validation population and
does not satisfy retail stockout, PO, receipt, lead-time or inventory evidence gates.

MLForecast remains optional and experimental. No production default, per-series
adapter contract, or existing LightGBM/StatsForecast behavior changes in this work.
