# Demand Forecast Kit — Capability Execution & Architecture Specification

**Status:** Proposed execution baseline, subject to normal Issue/PR governance  
**Last reviewed:** 2026-12-23  
**Product domain:** Probabilistic demand forecasting and inventory/replenishment decision support

## 1. Purpose

This is the canonical product and engineering contract for the next Demand Forecast Kit (DFK) capability set. The roadmap, milestones, implementation Issues, public contracts, and acceptance evidence must be derived from this specification.

DFK is an independently usable Python forecasting toolkit. Its responsibility is to transform authorized demand history and relevant operational signals into reproducible forecasts, uncertainty distributions, evaluation evidence, and bounded inventory/replenishment decision inputs. It must remain useful without a hosted service, an external analytics engine, a specific ERP, or customer data connections.

Every capability is classified as **Existing foundation**, **Extension**, or **Open decision**. A planned item is not implemented or verified merely because it appears here.

## 2. Users and workflows

Target roles are demand planners, inventory planners, data scientists, operations analysts, product teams embedding forecasts, and engineering teams integrating planning systems. These are intended user roles, not claims of customer validation.

Core workflow:
1. Load user-authorized, locally held demand and optional covariate data.
2. Validate source semantics, series grain, units, chronology, and capability eligibility.
3. Build leakage-safe training/evaluation windows and select a model using recorded evidence.
4. Produce point and probabilistic forecasts bound to origin, horizon, model version, and source fingerprint.
5. Reconcile forecasts across supported hierarchies where the input hierarchy is valid.
6. Estimate cumulative demand distributions over lead time from valid same-series/model residual paths.
7. Evaluate replenishment policies and compare explicit service/cost trade-offs.
8. Export reproducible forecast/evaluation artifacts for optional consumer integration.

## 3. Ownership and boundaries

### DFK owns
- Demand-series semantics and forecasting input contracts.
- Model adapters, routing, training/inference boundaries, and forecast outputs.
- Rolling-origin backtesting, forecast metrics, uncertainty evaluation, and model comparison.
- Hierarchical forecast reconciliation and intermittent-demand methods.
- Stockout-aware demand estimation when supported by observed availability evidence.
- Customer-level B2B demand forecasting when event history supports it.
- Lead-time demand distributions, calibration, replenishment policy evaluation, and forecast-centric scenario simulation.
- Forecast-run provenance, model/data/configuration identity, and forecast-specific monitoring.

### DFK does not own
- Generic enterprise data ingestion, canonical business KPI definitions, or a general semantic layer.
- General-purpose evidence journals and decision trace infrastructure.
- A universal ERP/CRM/POS/WMS/MES connector product.
- Production scheduling, machine sequencing, warehouse transfer optimization, routing, supplier selection, or purchase-order execution.
- Causal promotion lift or causal attribution without a separately specified causal design and evidence standard.
- Automatic activation of replenishment policies or autonomous purchase commitments.

### Optional integration boundary
Data-to-Decision Copilot may consume a bounded, read-only forecast/evaluation artifact through a separately versioned contract. DFK must not import or require the Copilot runtime, network access, shared database, credentials, or service availability. Forecasting remains fully functional when the integration is absent.

## 4. Existing foundation to preserve

Reuse these foundations rather than create parallel frameworks:
- Local CSV/Parquet readers, canonical series contract, column mapping, profiling, diagnostics, dataset fingerprints, and capability-specific qualification.
- Rolling-origin backtesting and existing forecast metrics, including WQL, MASE, and pinball-loss paths where defined.
- Model adapters and per-series model routing with evidence/version checks and explicit fallback behavior.
- Existing statistical and intermittent-demand adapter coverage, including Croston/TSB-family methods where currently implemented.
- Probabilistic forecast outputs and existing hierarchy reconciliation.
- Lead-time demand calibration based on complete, non-overlapping, same-series/model residual trajectories (ADR 0008).
- Versioned replenishment policy lifecycle and advisory ranking (ADR 0011).
- Existing ERPNext incremental synchronization and reconciliation contracts (ADRs 0012 and 0013).
- GitHub Actions-first benchmark and calibration acceptance policy. Hosted-runner evidence must not be misrepresented as customer-host capacity.

The user-owned data-enablement decision is already recorded in ADR 0020 and the data-enablement roadmap. BYOD is a software capability, not empirical proof of independent retailer accuracy.

## 5. Target architecture

### 5.1 Logical pipeline

Authorized sources → capability qualification → canonical demand series → point-in-time feature snapshot → model routing/forecasting → probabilistic forecast → hierarchy reconciliation → lead-time distribution → inventory policy evaluation → forecast artifact.

Cross-cutting services:
- Dataset and feature fingerprints.
- Model/configuration/version identity.
- Chronological cutoff and leakage controls.
- Forecast-run and evaluation provenance.
- Structured diagnostics, explicit abstention, and deterministic fallback.
- Optional export adapters that cannot change core forecast execution.

### 5.2 Versioned forecast contract

Every persisted or exported forecast must carry:
- Contract version and immutable forecast/run identity.
- Series identity and declared grain (item, location, customer, or other explicit dimensions).
- Target and unit; no implicit unit conversion.
- Forecast origin and training cutoff as distinct timestamps.
- Horizon, period boundaries, timezone/calendar semantics.
- Quantile levels and values with validated ordering/non-crossing behavior.
- Model ID/version and feature snapshot identity.
- Dataset fingerprint and optional evaluation reference.
- Generation timestamp, distinct from event time and forecast origin.
- Explicit limitations for missing data, fallback, cold-start, or out-of-domain behavior.

Consumers must reject unknown major versions, invalid units, ambiguous period semantics, stale model identities, and incomplete source/cutoff lineage.

### 5.3 Demand and event semantics

- Distinguish observed sales/shipments from latent customer demand.
- Preserve event time, ingestion time, correction time, and forecast origin separately.
- Do not infer demand during stockouts from sales alone without a declared method and availability evidence.
- Preserve stable product, location, customer, supplier, and transaction identities when legitimately supplied.
- Do not merge inquiry, quotation, negotiation, confirmed order, cancellation, shipment, return, and correction into one undifferentiated event.
- Keep currency, unit-of-measure, pack size, calendar, timezone, and aggregation semantics explicit.

## 6. Capability requirements and delivery work

### FND-01 — Versioned forecast artifact and consumer contract
**Class:** Extension; foundational.

Define and implement a stable forecast/evaluation serialization contract, deterministic validation, compatibility behavior, and optional export. Preserve origin, training cutoff, horizon, quantiles, units, series grain, source fingerprint, model identity, and limitations.

**Acceptance:** schema and compatibility tests cover valid/invalid payloads, unknown major versions, missing lineage, unit mismatch, quantile ordering, deterministic round-trip, and immutable run identity. A consumer validates an artifact without importing DFK internals.

### FND-02 — Stockout-aware demand estimation
**Class:** Extension; high priority.

Add explicit availability-aware demand estimation for censored sales. Separate observed sales, observed stock availability, inferred lost demand, and forecast target. Support method/version identity, confidence/uncertainty, source evidence, and abstention when stockout semantics are insufficient.

Do not silently impute stockout periods, infer availability from a sales gap, or present simulated availability as observed inventory.

**Acceptance:** synthetic fixtures exercise in-stock, stockout, partial availability, missing availability, and ambiguous status; evaluation reports bias and interval coverage by cohort; inference is disabled when required fields/semantics are absent.

### FND-03 — B2B customer-level order forecasting
**Class:** Extension; domain contract first.

Define a versioned event model for inquiry, quotation, negotiation, confirmed order, cancellation, delivery, return, and correction. Preserve event time, ingestion time, event status, quantity/unit, order/customer/product identity, source provenance, quote expiry, and correction lineage. Keep pipeline signals separate from confirmed demand. Estimate next-order probability, timing, product mix, and volume only where the point-in-time event history supports those estimates; otherwise use a declared customer-history fallback or abstain.

**Acceptance:** event schema and lifecycle transitions are versioned and validated; late-arriving/corrected events cannot leak across forecast origins; cancellation, quote expiry, partial delivery, returns, and duplicate corrections have deterministic semantics; chronological holdouts report Brier/ECE, timing MAE, and volume MAE/WAPE separately by customer-history cohort; low-history customers receive an explicit fallback or abstention; public fixtures contain synthetic IDs only.

### FND-04 — Cold-start and sparse-series strategy
**Class:** Extension.

Build an explicit eligibility and fallback strategy for new products, short histories, intermittent series, and sparse series. Evaluate metadata/similarity-based transfer only when features and peer populations are available at forecast origin. Retain Croston/TSB and existing baselines where suitable; do not claim a universal best model.

**Acceptance:** tests cover zero-history, short-history, intermittent, sparse, and out-of-domain cases; every fallback is explicit; uncertainty and minimum-history policy are exposed; chronological evaluation separates model selection from final holdout.

### FND-05 — Leakage-safe exogenous feature snapshots
**Class:** Extension.

Support optional calendar, price, promotion, holiday, weather, availability, and customer signals through a point-in-time feature contract. Each feature declares event time, availability time, source, unit, missingness, transformation, and whether future values are known at forecast origin. Predictive contribution must not be described as causal effect.

**Acceptance:** feature snapshots are reproducible; future-unavailable values are rejected or explicitly forecasted; leakage tests use late-arriving/corrected records; no provider is mandatory for core local use.

### FND-06 — Forecast drift and operational monitoring
**Class:** Extension.

Provide forecast-versus-actual monitoring, residual and calibration drift indicators, demand regime change signals, missing/late actual detection, and deduplicated alerts. Separate model/data drift from ordinary demand volatility and expose evidence windows, thresholds, severity, and uncertainty.

**Acceptance:** deterministic streams test normal seasonality, true shift, delayed actuals, missing periods, duplicate alerts, recovery, and threshold version changes. Alerts are advisory and cannot silently retrain or change production policies.

### FND-07 — Forecast-to-inventory scenario comparison
**Class:** Extension to existing replenishment foundations.

Extend existing inventory policy evaluation to compare declared cumulative forecast quantiles, lead-time distributions, service targets, MOQ/pack size, order cadence, holding/shortage costs, and per-scenario order-capacity constraints. Persist deterministic input/output fingerprints, explicit source assumptions, and bootstrap uncertainty intervals; do not turn an evaluated candidate into an active policy automatically.

**Acceptance:** same source/configuration/version produces identical scenario fingerprints and reports; outputs include service, fill, shortage, ending inventory, order/cost components, capacity-limited counts, and deterministic uncertainty intervals; observed inputs and capacity evidence are distinguished from simulated assumptions; infeasible supplier MOQ/pack/capacity combinations fail closed; policy activation remains explicit and separately authorized.

### FND-08 — Forecast hierarchy and probabilistic conformance
**Class:** Verification/targeted extension only where gaps are demonstrated.

Retain the existing MinT/reconciliation implementation. Add differential and property-based tests for aggregate coherence, quantile semantics, missing children, changing hierarchies, and reconciliation failure. Do not rewrite an existing implementation merely to create a new Issue.

**Acceptance:** reconciliation is tested on reproducible fixtures with documented assumptions; incompatible or incomplete hierarchies fail with actionable diagnostics; any new algorithm is justified by measured gaps.

## 7. Existing evidence gates — remain separate

- **#75 — independent retail outcome and lead-time calibration evidence.** Its frozen chronology, cohorts, purge, calibration/selection split, holdout, source rights, and global-correction NO-GO guard remain authoritative. Do not relax thresholds or enable global correction to obtain a pass.
- **#120 — independent observed inventory / PO / physical receipt / realized supplier lead-time evidence.** Require exact rights, row-level schema, stable identities, observed on-hand semantics, PO creation, physical receipt, supplier identity, and chronological coverage. Sales-only, binary stockout, simulator, or recording-time proxies do not satisfy the full-chain gate.

These are independent empirical evidence lanes. They do not block implementing software capabilities validated with clearly labelled synthetic fixtures, but synthetic tests cannot close #75 or #120. Existing #371–#374 evaluation history and the current roadmap remain authoritative; reopen or extend only where a specific unaddressed acceptance gap is proven.

## 8. Priorities and milestone sequence

1. **Forecast Contracts & Integrity:** FND-01; validate hierarchy/reconciliation only for demonstrated gaps (FND-08).
2. **Demand Estimation Extensions:** FND-02, FND-03, FND-04.
3. **Forecast Signals & Monitoring:** FND-05, FND-06.
4. **Lead-time & Planning Scenarios:** FND-07 and relevant existing replenishment work.
5. **Independent Retail Evidence Qualification:** retain #75 and #120 as their own evidence gate; it is not a prerequisite for other software milestones.

Dependencies:
- FND-01 precedes downstream consumer conformance.
- FND-02 requires a reliable availability/stockout event contract.
- FND-03 requires the B2B event contract and point-in-time chronology.
- FND-04 and FND-05 depend on explicit feature availability and fallback semantics.
- FND-06 consumes forecast/actual lineage from FND-01.
- FND-07 reuses existing lead-time and replenishment contracts; empirical claims remain gated by #75/#120.

## 9. Non-functional requirements

- **Correctness:** strict temporal leakage prevention; deterministic reproducibility; explicit units, periods, and event semantics.
- **Performance:** measure load, feature build, routing, inference, reconciliation, and scenario simulation separately. Set numerical SLOs only after representative workload baselines exist.
- **Privacy:** customer/retailer data remains local/private by default. Never commit raw records, customer identifiers, credentials, or restricted dataset material.
- **Licensing:** retain source/license/provenance metadata; a paper citation alone does not qualify a dataset.
- **Reliability:** malformed or insufficient inputs fail closed or return a typed partial/not-qualified result; never silently fabricate demand.
- **Compatibility:** version public contracts; preserve existing import paths and supported runtime constraints unless a separate decision is accepted.
- **Observability:** every result identifies source fingerprint, model/configuration, forecast origin, training cutoff, and evaluation context.
- **Portability:** core forecasting and tests run without hosted analytics or mandatory external credentials.

## 10. Verification and Definition of Done

A capability is **PLANNED** when specified and tracked, **IMPLEMENTED** when merged code/documentation exist, and **VERIFIED** only when reproducible exact-head tests/CI and relevant benchmark or contract evidence pass.

A task is done only when its contract and failure semantics are documented; unit/property/regression/integration tests pass; temporal leakage, source rights, privacy, and lineage controls are tested; performance evidence is recorded where relevant; the PR links its governing Issue and exact validation evidence; optional consumer adapters do not make core depend on consumers; and roadmap/specification are updated after material decisions.

## 11. Explicit open decisions

- First supported B2B event sources and semantics: **OPEN**; no customer-specific connector is assumed.
- Production-eligible stockout estimation methods: **OPEN** pending data semantics and comparative evidence.
- Metadata features allowed for cold-start transfer: **OPEN** pending availability-at-origin and rights review.
- Numerical latency/throughput targets for large panels: **OPEN** pending representative workload benchmarks.
- Optional forecast artifact transport: **OPEN**; file-based interchange is sufficient until a versioned consumer contract is accepted.

## 12. Related authoritative records

- docs/roadmap.md
- docs/data-enablement-roadmap.md
- docs/architecture/canonical-contracts.md
- docs/architecture/shared-analytics-integration-decision.md
- docs/architecture/global-panel-forecasting-lifecycle.md
- docs/adr/0008-lead-time-demand-calibration.md
- docs/adr/0011-versioned-replenishment-policies.md
- docs/adr/0012-erpnext-incremental-sync.md
- docs/benchmarks/retail-evidence-protocol.md
- Issues #75 and #120
