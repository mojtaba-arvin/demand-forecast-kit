# Product boundaries

DFK is an independently usable Python forecasting toolkit. Its product responsibility is forecasting-domain behavior and bounded decision support.

## In scope

- Demand-series semantics, validation, model adapters, routing, probabilistic forecasts, and forecast evaluation.
- Forecast lineage, model/data/configuration identity, chronological cutoffs, and reproducible artifacts.
- Hierarchical and intermittent-demand methods where supported by valid inputs.
- Lead-time demand distributions, replenishment-policy evaluation, and forecast-centric scenario simulation.
- Optional export contracts that do not alter core execution.

## Out of scope

- A general enterprise data-ingestion or semantic-layer platform.
- A universal ERP/CRM/POS/WMS/MES connector product.
- Production scheduling, machine sequencing, warehouse transfer optimization, supplier selection, or purchase-order execution.
- Autonomous policy activation or purchasing commitments.
- Claims of production-scale reliability, customer adoption, or generalized accuracy/inventory savings without separate evidence.

## Integration rule

Integrations remain optional and versioned. Core forecasting must work without a hosted service, external analytics engine, shared database, credentials, or another product's runtime. Consumers validate exported artifacts against their declared contract version and lineage.

These boundaries summarize the repository's existing execution specification; they do not introduce a new architecture or dependency.
