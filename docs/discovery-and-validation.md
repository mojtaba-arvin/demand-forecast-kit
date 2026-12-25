# Product Discovery and Validation

## Discovery objective

Validate whether the current forecasting and inventory-planning workflow solves recurring problems for the intended users, which data semantics are essential, and what evidence is sufficient before a forecast or replenishment recommendation can be trusted.

## Candidate users and jobs

Candidate users include small and medium-sized businesses, product developers embedding forecasting capabilities, and researchers or analysts evaluating forecasting methods. These are discovery candidates, not validated customer segments or confirmed buyers.

Representative jobs to investigate:

- Prepare historical demand at SKU/location grain.
- Distinguish observed sales from unconstrained demand when stockouts or availability limits censor observations.
- Produce probabilistic forecasts with interpretable uncertainty.
- Compare candidate models using leakage-safe rolling-origin evaluation.
- Understand calibration quality across dense, intermittent, sparse, and cold-start series.
- Translate lead-time demand distributions and inventory position into replenishment scenarios.
- Review forecast artifacts and evaluation evidence before using outputs in a downstream workflow.

## Open discovery questions

### Users and workflow

- Which business roles own forecasting, inventory planning, model review, and replenishment decisions?
- Which SKU/location workflows are frequent and valuable enough to justify a reusable Python library?
- Which tasks are currently handled in spreadsheets, ERP reports, custom scripts, or external planning tools?
- What level of statistical and Python expertise is available to configure and review the product?

### Demand and data semantics

- How are sales, returns, cancellations, stockouts, substitutions, promotions, and unavailable inventory represented?
- Which source fields distinguish observed sales from latent or unconstrained demand?
- What are the required SKU, location, supplier, and hierarchy keys?
- Which calendars, time zones, units, currencies, and event-time semantics must be preserved?
- Which exogenous variables are known at forecast time, and how is future information prevented from leaking into evaluation?

### Forecast quality and uncertainty

- Which forecast horizons and aggregation levels are decision-relevant?
- How should dense, intermittent, sparse, and cold-start series be treated?
- Which quantile levels and calibration diagnostics are useful to users?
- What lead time is needed for an estimate to affect a real replenishment decision?
- How should the product abstain when history, coverage, or domain conditions are insufficient?

### Inventory and replenishment

- Which inventory position components are observed, estimated, or unknown?
- Are purchase-order creation, supplier acknowledgement, physical arrival, and goods-receipt posting separately available?
- How are partial receipts, returns, cancellations, pack sizes, minimum order quantities, and supplier calendars represented?
- Which costs and service-level assumptions are user-provided rather than inferred?

## Independent evidence gates

Two existing validation gates remain open and NO-GO:

- [Issue #75 — independent retail lead-time calibration evidence](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/75). The required evidence must be independent of software fixtures and must satisfy the frozen chronology, holdout, cohort, and calibration protocol. Synthetic datasets and public forecasting benchmarks do not satisfy this gate.
- [Issue #120 — independent observed-inventory validation dataset](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/120). The required full-chain evidence includes observed sales, inventory/on-hand history, purchase orders, physical receipt events and quantities, supplier identity, and realized supplier lead time. A sales-only dataset, receipt-recency proxy, stock flag, or assumed lead time is insufficient.

The current candidate and protocol records remain authoritative for detailed source qualification. This document does not weaken acceptance criteria or authorize global calibration changes or production policy activation.

## Validation dimensions

Validation should separately assess:

1. Data rights, source independence, lineage, and reproducibility.
2. SKU/location identity, chronology, coverage, and event-time consistency.
3. Stockout censoring and the distinction between sales and demand.
4. Leakage-safe evaluation and representative holdout design.
5. Forecast accuracy, probabilistic calibration, and uncertainty quality.
6. Dense/intermittent/sparse/cold-start cohort behavior.
7. Lead-time and replenishment-policy usefulness under explicit assumptions.
8. Reproducibility of artifacts, runs, and evaluation evidence.
9. Operational fit, resource limits, monitoring, and user review.

No new numeric acceptance threshold or execution order is established here. Existing Issues, specifications, and benchmark protocols remain authoritative.
