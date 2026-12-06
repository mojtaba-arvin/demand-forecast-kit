# ADR 0020: Capability-scoped qualification for user-supplied histories

- Status: accepted for implementation planning.
- Date: 2026-12-06
- Related: ADR 0002, ADR 0007, ADR 0009, Issue #253, Issue #120, Issue #75.

## Context

The package already supports user-provided CSV and Parquet histories through Polars. The canonical contract is **series_id**, **timestamp**, and **demand**; source columns can be mapped with **DataColumns**. **scan_history** and **validate_history** report technical defects such as missing/null values, duplicate keys, negative/non-finite demand and blank series identifiers. Missing-period and outlier diagnostics are separate so they do not silently change the target data.

The project also has chronological backtesting, evaluation artifacts, dataset fingerprints, model/configuration identity and a local SQLite run registry. Rebuilding an importer, a second data scanner or a generic data catalog would duplicate working capabilities and increase the package surface.

The remaining user-facing gap is that a technically valid history does not necessarily support every product workflow. A short sales history may support a basic forecast but not a requested backtest configuration. Sales-only data does not become observed inventory, purchase-order, physical-receipt or supplier lead-time evidence. A caller needs an explicit explanation of which workflow is supported and what remains missing.

Issue #120 is a distinct empirical evidence acquisition gate. It requires independently sourced, rights-cleared observed retail evidence with appropriate stock, purchase-order, physical receipt and realized supplier lead-time semantics. This ADR does not change those criteria or unblock the global calibration guard in #75.

## Decision

1. Keep the existing CSV/Parquet scanner, canonical history contract, DataColumns, and technical DataQualityReport as the ingestion and structural-validation path.
2. Add a separate capability-scoped qualification layer. It evaluates a user history against an explicit intended workflow and, where applicable, the caller's evaluation/backtest configuration.
3. Do not define one global dataset-valid Boolean as the product's only onboarding result. Report technical validation separately from per-capability outcomes such as qualified, partially qualified, not qualified, or unknown, with reasons and missing prerequisites.
4. Derive configuration-sensitive requirements from the actual workflow configuration (for example the initial training window, horizon, step and requested evaluation folds). Do not invent a universal minimum row count or hidden business thresholds.
5. Keep forecasting, chronological backtesting, lead-time calibration, inventory decisions and empirical replenishment evaluation as distinct capabilities. The report must not infer the richer capabilities from a sales history alone.
6. Reuse existing dataset fingerprints, immutable evaluation artifacts and run-registry identity to link a result to the exact input and configuration. Do not introduce a second registry or new storage service in this scope.
7. Keep user data local/private by default. Normal CI uses small synthetic fixtures only; raw user or retailer data is not committed, uploaded as an artifact, or downloaded by ordinary PR workflows.
8. Keep preprocessing explicit. Do not silently fill missing periods, clip outliers, drop invalid rows, infer a business timezone, or rewrite the raw source.
9. Keep external data sourcing and empirical ground-truth research in their existing Issues and research records. Dataset qualification must not claim that public metadata, a successful download, or a synthetic fixture proves independent retail performance.

## Capability boundary

| Capability | What user data may support | Additional requirements or limits |
|---|---|---|
| Basic forecasting input | A technically valid canonical history can be passed to a selected forecaster | Model quality and future accuracy are not guaranteed by input validity |
| Configured chronological backtest | History that covers the actual requested configuration and yields valid, non-overlapping origins | Report effective folds/origins and insufficient coverage; do not silently shorten the requested evaluation |
| Missing-period and outlier diagnostics | Descriptive quality reports on the supplied history | A gap is not automatically zero demand; an outlier is not automatically removed |
| Lead-time calibration | Only when the specific calibration protocol has valid, pre-origin residual/lead-time evidence | Marginal daily quantiles are not cumulative lead-time quantiles; preserve ADR 0007 and ADR 0008 safeguards |
| Inventory recommendation | A caller may use the existing decision primitive when it supplies a valid cumulative lead-time demand distribution, inventory position and explicit cost/constraint inputs | This is a decision calculation, not proof of realized replenishment performance |
| Empirical replenishment evaluation / independent retail replication | Only data with observed operational semantics and an appropriate chronological protocol | #120/#75 remain the independent evidence gates; synthetic or sales-only data cannot satisfy them |

The qualification report should state the selected capability and protocol. It must not advertise a higher-level capability merely because a lower-level workflow succeeded.

## Alternatives considered

### Keep only technical validation

Rejected as insufficient for user guidance. It can identify malformed histories but cannot explain whether the dataset supports a requested backtest or decision workflow.

### Add a generic dataset registry/catalog immediately

Rejected for this scope. The product already fingerprints data and records run identity. A registry is justified only when users need discovery, reuse, ownership management, access control or lifecycle operations that cannot be handled by the existing local workflow.

### Create another importer or normalize every retail dataset into a broad schema

Rejected. The existing CSV/Parquet reader and column mapping are sufficient for the current sales-history contract. Inventory and procurement semantics require their own contracts and evidence; forcing them into the basic history schema would blur important distinctions.

### Relax #120 to use sales-only or synthetic data

Rejected. It would conflate forecasting execution with empirical inventory/replenishment validation and weaken the independent evidence gate.

## Consequences

- Users can bring their own supported sales history for the existing forecast/backtest workflow without waiting for maintainers to publish a new benchmark corpus.
- Onboarding explains exactly what a particular history can and cannot support.
- The package keeps a small, single-machine-first implementation and existing optional dependencies.
- Qualification becomes a new tested contract and must be deterministic and traceable to the input fingerprint, qualification-profile version and relevant configuration.
- Independent retail replication, global calibration, supplier lead-time claims and inventory-savings claims remain unavailable until their separate evidence requirements are met.

## Revisit when

Reconsider a persistent dataset catalog or a higher adoption level only when multiple datasets must be managed/reused across users, access/retention operations demand it, or measured resource/concurrency requirements justify additional storage or workers. Any change to empirical acceptance criteria requires a separate ADR and explicit evidence review; this ADR does not authorize weakening them.
