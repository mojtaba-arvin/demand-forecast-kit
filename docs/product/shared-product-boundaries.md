# Shared Product Boundaries

## Purpose and status

This document summarizes product ownership boundaries that help keep forecasting, analytics, inventory planning, and related decision workflows independently understandable. It is product context, not an architecture decision record, dependency approval, or implementation plan.

## Demand Forecast Kit ownership

Demand Forecast Kit owns its forecasting and inventory-planning domain, including:

- SKU/location demand forecasting and probabilistic forecast outputs.
- Forecast evaluation, calibration, and cohort-specific limitations.
- Versioned forecast artifacts and their evidence.
- Forecast-centric inventory and replenishment scenarios.
- Forecast model and evaluation behavior defined by the repository's accepted specifications.

## Adjacent workflows remain distinct

Several related business problems have different inputs, labels, decision owners, and evaluation methods. They should not be silently merged into the forecasting product:

- Generic analytics, business metrics, and evidence/reporting.
- Inventory allocation and inter-warehouse transfer optimization.
- Industrial customer next-order and order-volume prediction.
- Promotion incrementality, cannibalization, and causal analysis.

For example, customer-event labels are not SKU/location demand observations; transfer decisions are not forecasts; and promotion outcomes require a separate causal identification and evaluation method.

## Optional interoperability

A consuming system may use a versioned forecast artifact when the schema, provenance, time semantics, compatibility, and acceptance evidence are explicit. Such consumption does not make the other system a mandatory runtime dependency or transfer ownership of the forecast model, evaluation protocol, or operational policy.

The existing [forecast artifact contract](../forecast-artifact-contract.md) and [shared analytics integration decision](../architecture/shared-analytics-integration-decision.md) remain the authoritative records for their respective boundaries. This summary does not establish a new transport, shared service, runtime, or integration decision.

## Independent evidence

Data rights, source independence, chronology, stockout semantics, observed inventory, purchase-order linkage, physical receipt evidence, and realized supplier lead time remain separate acceptance requirements. Synthetic software fixtures and public forecasting benchmarks do not substitute for independent operational evidence.

The live [retail calibration gate](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/75) and [full-chain inventory evidence gate](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/120) remain authoritative. This document does not relax either gate or authorize global calibration changes or production policy activation.
