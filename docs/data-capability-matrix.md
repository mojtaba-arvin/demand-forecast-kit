# Data capability and evidence matrix

This matrix separates what a local dataset can technically support from what the project is allowed to claim from that dataset. It is intentionally capability-scoped: a history can be suitable for one operation and insufficient for another.

## Capability matrix

| Workflow | Minimum evidence supplied by the user | Qualification / validation | What it does not establish |
| --- | --- | --- | --- |
| Canonical history validation | Stable series identifier, timestamp, non-negative finite demand | Required-column/type checks, nulls, duplicate series/timestamp keys, negative/non-finite demand, blank identifiers | Whether missing dates mean zero sales, closed days, or missing extracts; forecast quality |
| Forecast generation | Valid history for the selected model and forecast horizon; consistent demand units and timestamp semantics | Canonical validation plus model-specific input constraints | That the model is accurate, calibrated, or superior to another model |
| Rolling-origin backtest | History long enough for the explicit initial training window and horizon; chronological timestamps | `qualify_backtest_history(history, BacktestConfig)` reports qualified / partially qualified / not qualified per series; backtest reports rolling-origin metrics and exact dataset fingerprint | Future production performance, inventory savings, or supplier performance |
| Lead-time demand calibration | Same-series, same-model out-of-sample residual paths aligned to the intended lead-time horizon | Existing calibration code applies forecast-origin filters and reports prequential coverage diagnostics | Supplier's realized delivery-time distribution unless actual PO/receipt events are observed |
| Inventory position / order recommendation | Forecast distribution over the full lead-time horizon, current on-hand, committed inbound, backorders/reservations, pack size, and explicit underage/overage costs | Decision inputs and policy assumptions must be explicit; do not sum marginal daily quantiles as if they were cumulative lead-time demand | Empirical stockout reduction or cost savings without realized outcome evaluation |
| Replenishment policy evaluation | Chronological demand, inventory state, actual or explicitly scenario-labelled lead-time/receipt events, and declared holding/shortage costs | Compare policies on identical realized scenarios; report fill rate, cycle service, shortage and holding costs | Real-world policy benefit when inputs are synthetic or lead times are scenario assumptions |
| Independent retail / full supply-chain evidence | Independently sourced operational records with lawful access, source ownership, SKU-location identity, sales, observed stock, PO timestamps/quantities, physical receipt timestamps/quantities, supplier identity, and realized lead times | Provenance, license, source independence, row-grain, temporal and field-level checks tracked by #120; retail calibration acceptance tracked by #75 | Nothing beyond the exact source, period, stores/SKUs, and operational fields actually verified |

## Local Self-Data workflow

1. Keep the source export in the user's own controlled storage.
2. Map its three canonical fields using `DataColumns` when needed.
3. Run `validate_history` and inspect all reported issues.
4. Decide missing-period, timezone, return, and unit semantics with the data owner; do not let the importer guess.
5. Call `qualify_backtest_history` with the exact `BacktestConfig` before interpreting a backtest.
6. Retain the report, dataset fingerprint, model version, and configuration with the local run registry.
7. Share only redacted aggregate reports when authorized. Never upload raw customer rows or credentials to ordinary CI or repository artifacts.

## Evidence classes

Use these labels consistently in reports and discussions:

- **User-owned operational data:** authorized data supplied by the operator. It can support that operator's local analysis; it is not automatically independent public validation.
- **Public observed data:** records with a verified original source and reuse terms. Field availability must be checked from original files, not inferred from a landing-page description.
- **Synthetic fixtures:** generated data for tests and demonstrations. Always label it synthetic; never use it to claim real-world accuracy or supplier behavior.
- **Scenario assumptions:** declared inputs such as a lead-time distribution or service target. Useful for sensitivity analysis, but not observations.
- **Independent empirical evidence:** operational data with verified provenance, lawful access, source independence, and the fields required by the specific acceptance gate.

## Current repository boundaries

- The local CSV/Parquet readers, canonical contract, diagnostics, dataset fingerprinting, run registry, forecast CLI, and evaluation CLI are the supported BYOD path.
- #120 remains open for independent observed retail inventory / PO / physical receipt / realized lead-time evidence.
- #75 keeps global retail calibration disabled until its independent evaluation criteria pass.
- Missing public operational data does not block local forecasting or evaluation.
- Synthetic ERPNext fixtures can verify connector behavior, but only a separate live-site acceptance can establish compatibility with a specific ERPNext deployment and its effective read permissions.
