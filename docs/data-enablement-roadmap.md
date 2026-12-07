# Data Enablement Adoption Roadmap

**Decision:** Adopt user-owned data as the ordinary product-use path while preserving independent retailer evidence as a separate validation gate.

## Architecture decisions

- Reuse the current Polars CSV/Parquet readers, canonical series contract, DataColumns mapping, profiling/diagnostics, dataset fingerprints, run registry, and backtesting.
- Do not create a second importer, generic ETL framework, or mandatory central catalog.
- Separate technical validation from capability/configuration-specific qualification. A valid sales history is not automatically inventory, stockout, supplier lead-time, or replenishment evidence.
- Preserve source semantics. Report duplicates, missing periods, timezone assumptions, invalid/non-finite values, demand semantics, and limitations; never silently impute, clip, drop, or reinterpret source values.
- Bind every qualification/evaluation to exact dataset fingerprint, qualification/profile version, model/configuration, backtest window/horizon, and result artifact.
- Keep user data private and local by default. No raw customer/retailer data in Git, GitHub Issues/PRs, CI artifacts, or public reports.
- BYOD does not establish empirical retailer accuracy, inventory savings, global calibration, or supplier lead-time claims.

## Ordered roadmap

1. **Architecture record:** this document and [Issue #255](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/255) establish the repository adoption decision and roadmap.
2. **Capability qualification:** implement [Issue #253](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/253) using existing readers and diagnostics; return deterministic qualified/partial/not-qualified/unknown results per named workflow and configuration.
3. **User workflow:** document and verify a clean local user-owned CSV/Parquet onboarding path; bind qualification and backtest results to immutable input/configuration identity.
4. **Independent evidence:** continue [#120](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/120) and [#75](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/75) only under their existing evidence criteria. These are not prerequisites for implementing the BYOD workflow.

## Acceptance boundary

A user can supply a supported history, understand which forecasting workflow it supports, and run the existing local workflow reproducibly. This is software capability acceptance, not independent retail validation. Synthetic fixtures remain test data only.
