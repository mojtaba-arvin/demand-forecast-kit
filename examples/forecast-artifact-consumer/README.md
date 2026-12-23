# Independent forecast artifact consumer

This example validates a forecast artifact without importing any
Demand Forecast Kit module. It uses only Python's standard library and
the published JSON Schema.

From the repository root:

```bash
python -m pip install "jsonschema>=4.25,<5"
python examples/forecast-artifact-consumer/validate.py \
  tests/fixtures/forecast-artifact-v1-probabilistic.json \
  --expected-model-version 2.1.0 --expected-unit each
```

The example checks the structural JSON Schema and the cross-field chronology,
period-boundary, horizon, and quantile-order invariants. Consumers should pin
the expected model version when they have an approved model inventory.
