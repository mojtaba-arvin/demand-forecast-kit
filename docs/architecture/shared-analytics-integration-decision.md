# Shared analytics integration decision

## Decision

**Defer a runtime integration.** Keep forecasting, model execution, inventory policy, and lead-time calibration owned by this product. The shared analytics product may become an optional read-only evidence sink/source adapter only after a published, versioned contract proves the mappings below.

The live shared product surface inspected for this decision is a bounded, read-only DuckDB analytics API with evidence/trace journals and adapter contracts. It is not a forecast execution API, model registry, StatsForecast/MLForecast service, inventory optimizer, or supplier lead-time calibration service.

## Candidate data mapping

| Forecasting concept | Shared analytics fit | Required treatment |
|---|---|---|
| Source dataset identity | Compatible in principle | Preserve source system, tenant, dataset ID, source revision, license, and immutable content fingerprint. |
| Event time | Transformable only if contract supports it | Preserve event timestamp, timezone, and source event semantics separately from ingestion time. |
| Ingestion time | Compatible in principle | Keep as a distinct timestamp; never substitute it for event time. |
| SKU/location demand observations | Conditional | Require stable source IDs, units, currency where applicable, correction/replay semantics, and tenant scope. |
| Forecast run | Not established as a native model-execution object | Keep model ID/version, training cutoff, forecast origin, horizon, feature snapshot, and code revision in this product. Export a bounded evidence record only if shared schema supports immutable references. |
| Forecast values and quantiles | Conditional | Require explicit target, quantile level, unit, period boundary, and forecast-origin semantics. |
| Backtest metrics | Conditional | Keep fold/origin identity, actual/prediction lineage, metric definition/version, and evaluation population. |
| PO/receipt/physical-arrival/lead-time events | Not interchangeable | Require separate event types and source evidence; an ERP receipt-recording timestamp is not physical arrival. |
| Inventory policy recommendations | Not a shared optimizer contract | Keep policy decision and constraints local; export only an auditable read-only result if schema permits. |

## Mandatory gates before a proof of concept

1. Obtain a published API/schema version and stable adapter contract.
2. Prove tenant identity propagation and authorization at every query/write boundary.
3. Prove immutable source/run references and retention/deletion semantics.
4. Distinguish event time, ingestion time, forecast origin, training cutoff, and physical event time.
5. Define bounded payload/query limits, pagination, timeout, retry, and schema evolution.
6. Verify that no network dependency or shared-service availability enters local/core forecast execution.
7. Test unauthorized tenant access, missing evidence, schema drift, replay, and correction semantics with synthetic fixtures.

## Rejected shortcuts

- Do not use shared DuckDB analytics as a replacement for the forecasting engine.
- Do not move model training or inventory optimization into the shared product by implication.
- Do not publish raw customer/tenant data or private source-system names in public artifacts.
- Do not claim lead-time truth from order/receipt recording events without physical arrival and accepted-quantity evidence.

## Outcome

No package dependency, credential, network call, or production adapter is added in this phase. Revisit only when the shared product publishes a versioned compatible contract and the contract tests can run without production credentials.
