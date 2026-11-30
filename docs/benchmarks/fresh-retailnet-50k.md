<!-- SPDX-FileCopyrightText: 2026 Mojtaba Arvin -->
<!-- SPDX-License-Identifier: MIT -->

# FreshRetailNet-50K stockout-censored demand benchmark

**Related issue:** [#136](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/136)  
**Evidence status:** protocol and upstream file provenance recorded; no local dataset acquisition, adapter run, or benchmark result is claimed.

## Purpose and evidence boundary

FreshRetailNet-50K supports a narrow evaluation of demand censoring when observed sales are constrained by recorded hourly stock availability. It does not contain purchase orders, goods receipts, on-hand inventory balances, supplier identities, or realized supplier lead times. It cannot satisfy the independent observed-inventory/lead-time gate in Issues #75 and #120.

The source describes approximately 50,000 store-product 90-day series from 898 stores, 18 cities, and 865 perishable SKUs. Its public card reports about 20% organically occurring stockout data. Preserve this as a source description, not as a verified sample-level prevalence estimate.

## Source, licence, revision, and file hashes

- Authoritative dataset: [Dingdong-Inc/FreshRetailNet-50K](https://huggingface.co/datasets/Dingdong-Inc/FreshRetailNet-50K)
- Technical report: [arXiv:2505.16319](https://arxiv.org/abs/2505.16319)
- Licence: CC BY 4.0, subject to retaining the source attribution and licence notice.
- Dataset revision shown by the official Hugging Face file pages: `v1.0`, commit `01a4be6`.
- `data/train.parquet`: 106 MB; published SHA-256 `6706832db892bbae4969c19d87e07975d2543d2ba7d7d4756360654785de5a3d`.
- `data/eval.parquet`: 8.44 MB; published SHA-256 `1b118840664280c6b88bffc84c80ee1f54c05d911e354b7599e5da10995e960e`.

The hashes above are publisher-hosted file metadata and must be recomputed after acquisition. Do not treat them as independently verified local checksums. Download only from the authoritative repository at the immutable revision; record the exact resolved revision, byte sizes, locally computed SHA-256 values, and acquisition timestamp in the benchmark artifact. Do not commit raw Parquet files.

## Published schema

Each daily row contains:

- Hierarchical identity: `city_id`, `store_id`, `management_group_id`, `first_category_id`, `second_category_id`, `third_category_id`, `product_id`.
- Date: `dt`.
- Daily and hourly sales: `sale_amount`, `hours_sale`.
- Stockout observations: `stock_hour6_22_cnt`, `hours_stock_status`.
- Context: `discount`, `holiday_flag`, `activity_flag`, `precpt`, `avg_temperature`, `avg_humidity`, `avg_wind_level`.

The card describes `sale_amount` and `hours_sale` as globally normalized sales multiplied by a specific coefficient. The coefficient and the exact relationship between daily and hourly fields must be verified from the original technical report/source pipeline before interpreting values as physical units. Keep the original values and label them normalized units unless that mapping is independently established.

The stock-status sequence is hourly. Validate its exact length, value domain, hour indexing, and the mapping between status entries and `stock_hour6_22_cnt` against the source implementation. Do not infer the meaning of missing or malformed status entries. The published count is explicitly an out-of-stock-hour count for 06:00–22:00; it is a consistency check, not a substitute for the hourly status sequence.

## Adapter contract

- Preserve the complete hierarchical key and construct collision-safe series identity from all relevant identity fields; do not assume `store_id, product_id` alone is globally unique.
- Parse `dt` strictly and preserve chronological ordering.
- Preserve daily sales, the original 24-element hourly sales/status vectors, and all stockout counts without silently imputing or flattening them.
- Reject duplicate hierarchy-key/date rows, invalid dates, non-finite or negative sales, invalid sequence lengths, and invalid stock-status values.
- Validate daily/hourly sales consistency only after the source's normalization and aggregation semantics are established; report discrepancies rather than rewriting values.
- Treat missing dates as unknown collection coverage unless source documentation proves that they mean zero demand.
- Keep observed sales distinct from any reconstructed latent-demand estimate. Never overwrite the observed target with a reconstruction.

## Evaluation protocol

This source has only a 90-day horizon. It cannot meet Issue #75's 180-day initial training window or its 30 non-overlapping 7/14-day holdout-window requirement. Do not relax those requirements or report this benchmark as satisfying #75.

Use the source's official train/eval split as the primary partition. Verify whether series and dates overlap across splits before evaluation. Any additional chronological split must be derived without using evaluation outcomes for cohort selection, model selection, threshold tuning, or calibration.

Report at minimum:

- Number of rows, unique hierarchical series, stores, products, dates, and eligible series.
- Stockout exposure by series and hour, with missing/invalid status counts.
- Observed-sales-only baseline metrics separately from any censored-demand reconstruction metrics.
- Metrics stratified by stockout exposure, series, store, and product category, with sample counts and uncertainty.
- Exact train/eval coverage, missingness, duplicate handling, and exclusion reasons.
- Model and preprocessing versions, random seeds, source revision, and locally computed file hashes.

Any reconstruction must use only information available at the prediction time. Do not use future stock status or future sales to reconstruct demand for a prior timestamp. Compare against observed sales-only predictions and, where reproducible, the source paper's published baseline under matching split and metric definitions. Clearly distinguish source-paper reproduction from a new local experiment.

## Explicit non-claims

This benchmark does not establish on-hand inventory, receipts, purchase-order performance, supplier lead times, lost sales in physical units, inventory costs, or replenishment savings. It is supplementary stockout-censoring evidence only. Do not enable a global calibration correction from this benchmark.
