# Forecast artifact contract v1

The portable interchange envelope is defined by
[`schemas/forecast-artifact-v1.schema.json`](../schemas/forecast-artifact-v1.schema.json)
and implemented by the standard-library-only public module
`demand_forecast_kit.forecast_artifacts`.

## Contract guarantees

- `contract_version` is exactly `1.0`; unknown major and minor versions fail closed.
- `forecast_run_id` is a stable caller-owned identity. Series ID and grain,
  target, compact unit code, model ID/version, feature snapshot identity, and
  a SHA-256 dataset fingerprint are mandatory.
- `feature_snapshot_id` binds the content-derived identity from the
  [point-in-time feature snapshot contract](feature-snapshots.md); use
  `no-exogenous-features` only when no exogenous features were used.
- Forecast origin, training cutoff, and generation time are separate
  timezone-aware ISO-8601 timestamps. Training cutoff cannot follow the
  forecast origin; generation time cannot precede it.
- Horizon, frequency, timezone, and one non-overlapping start/end period per
  step are explicit. Periods cannot begin before the forecast origin.
- Quantile levels are finite and strictly between zero and one; every series
  has one value per horizon step, values are finite/non-negative and cannot
  cross at any step. The 0.5 median is mandatory. A point-only forecast is
  represented by the median-only quantile map.
- An optional evaluation reference binds the report artifact SHA-256, report
  schema version, dataset fingerprint, model ID, and model version. The
  validator rejects a report produced for another dataset or model version.
- `status` distinguishes `complete`, `partial`, `fallback`. Partial/fallback outputs require explicit
  limitations; fallback outputs also require a reason.
- Canonical JSON sorts object keys, uses compact separators, preserves Unicode,
  and rejects NaN/Infinity and duplicate object keys when decoding.

The validator rejects missing/unknown fields and can compare the artifact's
model version with an expected consumer-side version. The JSON Schema describes
the structural contract; cross-field invariants are enforced by the Python
validator and independently demonstrated by the consumer example.

## Producer

```python
from demand_forecast_kit.forecast_artifacts import serialize_forecast_artifact

payload = serialize_forecast_artifact(
    {
        "contract_version": "1.0",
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
        "limitations": [],
        "status": "complete",
    }
)
```

Use a stable caller-owned `forecast_run_id`; do not derive it from a mutable
file path or timestamp alone. Fingerprints bind the exact source dataset, not
a human-readable dataset name.

## Independent consumer

A consumer can use the public codec without importing model adapters, training
code, data readers, or any DFK runtime service:

```python
from demand_forecast_kit.forecast_artifacts import deserialize_forecast_artifact

artifact = deserialize_forecast_artifact(
    payload,
    expected_model_version="2.1.0",
    expected_unit="each",
)
```

For a fully independent consumer with no DFK import at all, run the conformance
example against the published schema:

```bash
python -m pip install "jsonschema>=4.25,<5"
python examples/forecast-artifact-consumer/validate.py \
  tests/fixtures/forecast-artifact-v1-probabilistic.json \
  --expected-model-version 2.1.0 --expected-unit each
```

The example checks the JSON Schema and the cross-field chronology, period,
horizon, and quantile-order invariants. Golden fixtures cover point-only,
probabilistic, fallback, partial, and evaluation-reference cases.

## Compatibility policy

Version 1.x is additive only when the schema and validator are deliberately
updated together. This initial implementation accepts exactly 1.0 and rejects
unknown minor versions rather than silently accepting fields it does not
understand. Any incompatible field meaning or removal requires a new major
version and a separate compatibility implementation. No transport, API,
database, or Data-to-Decision runtime dependency is introduced.
