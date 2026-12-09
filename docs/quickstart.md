# Quick start: use your own demand history

Demand Forecast Kit is BYOD-first: use an authorized CSV or Parquet file from your own system. Raw data stays on the machine where you run the commands unless you explicitly upload or transmit it yourself.

The supported first workflow is local forecasting and chronological backtesting. It does not require an account, hosted service, paid API, maintainer-provided dataset, or network download.

## 1. Install

Use Python 3.13 or newer. From a checkout of this repository:

```bash
python -m pip install -e .
```

The core install includes Polars and supports CSV and Parquet. Install optional extras only when the selected workflow needs them.

## 2. Prepare a local history

The canonical input columns are:

| Column | Meaning |
| --- | --- |
| `series_id` | Stable SKU, product-location, or other independently forecastable series identifier |
| `timestamp` | Observation date/time, normalized to one timezone |
| `demand` | Observed non-negative demand quantity in a consistent unit |

Each row represents one observation for one series and timestamp. Keep the original file unchanged. Do not silently fill missing periods, clip outliers, drop duplicate keys, or reinterpret returns as demand.

If your source uses different column names, use `DataColumns` in the Python API (shown below), or create an explicit, reviewed export with the canonical names. The CLI currently expects the canonical names.

## 3. Validate before forecasting

```python
from demand_forecast_kit.data import scan_history, validate_history

history = scan_history("sales.parquet").collect()
quality = validate_history(history)

print(
    {
        "rows": quality.row_count,
        "series": quality.series_count,
        "issues": list(quality.issues),
    }
)
if not quality.is_valid:
    raise ValueError("Fix or explicitly resolve the reported data defects before forecasting")
```

Validation reports structural defects; it does not repair source data or prove that the history is suitable for every workflow.

## 4. Qualify the exact backtest configuration

Qualification is configuration-specific. The minimum history requirement depends on the selected initial training window and forecast horizon; there is no universal row-count threshold.

```python
from demand_forecast_kit.backtesting import BacktestConfig, qualify_backtest_history

config = BacktestConfig(
    initial_train_size=56,
    horizon=14,
    step=7,
    season_length=7,
)
qualification = qualify_backtest_history(history, config)
print(qualification.to_dict())

if qualification.status == "not_qualified":
    raise ValueError("No series can support this configured backtest")
```

Possible outcomes are `qualified`, `partially_qualified`, and `not_qualified`. A partial result identifies which series cannot supply the requested training-plus-test window. Qualification preserves all observations and does not establish forecast quality.

## 5. Generate a local forecast

```bash
demand-forecast sales.parquet \
  --horizon 14 \
  --season-length 7 \
  --output artifacts/forecast.json \
  --state-dir .demand-forecast-kit
```

The command writes a forecast artifact and records run identity locally. It uses the Seasonal Naive reference adapter; it is a reproducible starting point, not a claim that this model is best for your data.

## 6. Run a chronological backtest

```bash
demand-forecast-evaluate sales.parquet \
  --initial-train-size 56 \
  --horizon 14 \
  --step 7 \
  --season-length 7 \
  --output artifacts/backtest.json \
  --state-dir .demand-forecast-kit
```

The evaluation command uses rolling forecast origins and stores the report with the dataset fingerprint and model/configuration identity. Compare models on the same chronological windows; do not use final holdout observations to select or tune a model.

## 7. Map non-canonical source columns in Python

```python
from demand_forecast_kit.data import DataColumns, scan_history

history = scan_history(
    "erp-export.csv",
    columns=DataColumns(
        series_id="item_warehouse",
        timestamp="posting_date",
        demand="sold_qty",
    ),
)
```

The mapping selects source fields; it does not infer unit conversions, timezone rules, missing periods, or the meaning of negative quantities. Resolve those semantics with the data owner before evaluation.

## What this workflow does not prove

A valid sales history can support forecasting and a configured backtest. By itself it does not prove on-hand inventory accuracy, stockout labels, purchase-order timing, physical receipt quantities, realized supplier lead times, or replenishment savings. See the [data capability and evidence matrix](data-capability-matrix.md) for the prerequisites and limits of each workflow.

Keep raw customer data, credentials, private file paths, and customer-level artifacts out of Git, CI artifacts, and issue comments. CI uses small synthetic fixtures; it does not need your operational data.
