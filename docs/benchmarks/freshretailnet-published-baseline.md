# FreshRetailNet published recovery baseline protocol

**Related issue:** [#136](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/136)  
**Dataset:** Dingdong-Inc/FreshRetailNet-50K, immutable revision `01a4be637d72261d180f14a96c3c1aec8c0c1e1e`  
**Published reference implementation:** [josephazar/FreshRetailnet-50k-Analysis](https://github.com/josephazar/FreshRetailnet-50k-Analysis)  
**Pinned baseline commit:** `afe27dcee49a0167d293e1bf01234b8cf5db4a08`  
**Baseline licence:** MIT

## Comparison design

The workflow runs the reference implementation's fold-causal `scripts/headline_run.py` twice on the same deterministic, stockout-rate-stratified 1,500-series sample:

1. **Observed-sales-only control:** `recovery=none`; training targets remain recorded daily sales.
2. **Published recovery method:** `recovery=heuristic_imr`; training targets use the repository's inverse-Mills-ratio heuristic.

A small runtime patch adds a `--recovery` argument to the pinned reference script. Its default remains `heuristic_imr`. The patch changes only the recovery method passed to the existing fold-causal recovery calls; the workflow records both the patch SHA-256 and patched-file SHA-256. It does not copy or vendor the external implementation into this repository.

Both runs retain the same forecasting arm, seed, sample, temporal folds, calibration, recursive evaluation, and inventory-policy selection. Recovery and feature construction are refit through each fold origin. Evaluation stockout-history features are held at the forecast origin rather than using future stock-status observations.

## Source and reproducibility

The workflow downloads the original train/eval Parquet files from the pinned Hugging Face revision and verifies both SHA-256 values used by this repository and the published reference's MD5 values:

- `train.parquet`: SHA-256 `6706832db892bbae4969c19d87e07975d2543d2ba7d7d4756360654785de5a3d`; MD5 `501f47af53495f01592ea8caf1c83978`
- `eval.parquet`: SHA-256 `1b118840664280c6b88bffc84c80ee1f54c05d911e354b7599e5da10995e960e`; MD5 `14878135c5b048d4e0dac44ae0282879`

The reference implementation is checked out at the exact commit above. The sample size is 1,500 series with seed 42. The full source contains 50,000 series, 90 training days and 7 evaluation days; this workflow deliberately uses the reference repository's deterministic stratified smoke/benchmark sample rather than claiming a full-population rerun.

The artifact contains only compact forecast metrics, cohort counts, selected inventory-policy metrics, bootstrap confidence intervals, run metadata, and patch hashes. Raw Parquet data, per-row predictions, policy orders, and model outputs are deleted before artifact upload.

## Interpretation and limitations

- The evaluation target is observed `sale_amount`. It is censored on rows with stockouts; it is not true latent demand.
- Uncensored/censored cohort forecast metrics describe prediction of observed sales. They do not prove that latent demand during stockouts has been recovered accurately.
- The inventory-profit estimate is an observed-sales proxy under censoring, not latent-demand profit.
- The sample result is not the full 50,000-series result and is not directly interchangeable with the published full-dataset headline metrics.
- FreshRetailNet has 90 training days and 7 evaluation days. It cannot satisfy Issue #75's 180-day daily-history gate.
- The original Dingdong TimesNet/DLinear deep-imputation implementation is not reproduced by this workflow. The comparison uses the separately published, MIT-licensed fold-causal IMR reference implementation.

This evidence is intended to advance Issue #136's stockout-censoring diagnostics without overstating latent-demand certainty or production readiness.
