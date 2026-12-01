<!-- SPDX-FileCopyrightText: 2026 Mojtaba Arvin -->
<!-- SPDX-License-Identifier: MIT -->

# Zenodo apparel stock and receipt-recency diagnostics

**Related issue:** [#140](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/140)  
**Evidence status:** descriptive source diagnostics completed on the original Zenodo file; original-source business semantics remain partly undocumented. See the [source-lineage and field-semantics audit](zenodo-apparel-source-lineage.md).



## Current evidence (2026-12-01)

The [Zenodo diagnostics workflow](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/46499647627) completed successfully and uploaded artifact `zenodo-retail-stock-diagnostics` (ID `15416221782`). It downloaded the original `sales_txn.parquet`, verified the publisher's MD5 and the pinned SHA-256, and ran the adapter plus chronological receipt-recency diagnostics.

- 491,857 rows, 25 source columns, 851 store-product series, 29 stores, 338 products, and 842 observed dates (2023-12-31 to 2026-04-20).
- Chronological 70/30 split: 378,203 training rows over 589 dates and 113,654 evaluation rows over 253 dates, beginning 2025-08-11.
- 603 series meet both the 180-training-day and 30-evaluation-day minimums.
- All 410,790 rows with comparable receipt-date/elapsed-day values match the simple calendar-day difference. This is arithmetic consistency only, not proof of a physical receipt event.
- Return, stock-status, sales-type, anomaly, zero-stock, and negative latest-on-hand values remain explicitly preserved/descriptive.

These diagnostics do not validate inventory snapshot timing, return semantics, status-code meanings, stockout censoring, PO/receipt event history, or realized supplier lead times. This dataset remains supplementary and does not satisfy #120 or #75. Global calibration correction remains disabled.

## Purpose and limits

The Zenodo record [10.5281/zenodo.19784493](https://doi.org/10.5281/zenodo.19784493), *Retail Transactions and Stocks Data*, is a candidate for daily observed-sales, stock-on-hand, and receipt-recency diagnostics. The issue's source assessment reports 491,857 daily store×SKU rows, 29 stores, 338 SKUs, and a date range of 2023-12-31 through 2026-04-20.

The public LemeBase catalogue describes a 491,857-row daily table with fields including `date`, `store_id`, `article_id`, `units`, `on_hand`, `last_receipt_date`, `days_since_receipt`, `last_sold_date`, `days_since_sale`, `is_return`, `is_audit_anomaly`, and `latest_on_hand`. The catalogue says the Zenodo Parquet file was copied unchanged, but that statement is third-party mirror metadata, not proof of original-file identity or semantics.

## Attribution and provenance requirements

- Source: Jimmy Smith, *Retail Transactions and Stocks Data*, Zenodo DOI 10.5281/zenodo.19784493.
- Licence: CC BY 4.0, subject to source attribution and licence retention.
- Pin the original Zenodo record version and record its file inventory, byte sizes, checksums, publication metadata, and licence text.
- Record the LemeBase mirror revision and exact transformations, if used as an acquisition convenience.
- Independently download the original file and mirror file, compute SHA-256, and compare bytes or canonicalized rows. Do not rely solely on the catalogue's "copied unchanged" statement.
- Keep raw source files out of Git; use a documented local acquisition or workflow-artifact path.

## Semantic validation gates

Before implementing forecasting or stockout metrics, establish from original source documentation and data:

1. Whether `on_hand` is an end-of-day snapshot, an intraday observation, or a carried-forward value, including its timezone and observation cutoff.
2. Whether `latest_on_hand` is a distinct snapshot, a duplicate, or a later correction to `on_hand`.
3. Whether `last_receipt_date` identifies an actual goods receipt event, a last-known receipt timestamp, or an imputed date. `days_since_receipt` must be checked against it and the row date.
4. Whether `units` is gross outbound sales, net movement, or a signed quantity; how `is_return` and return rows are represented; and whether returns are already netted.
5. The meaning and frequency of `is_audit_anomaly`, `stock_status`, and any inventory adjustment codes.
6. Whether `store_id, article_id, date` is unique, and whether identifiers remain stable across the full observation period.
7. Whether missing rows indicate zero sales, missing collection, inactive assortment, or unavailable inventory snapshots.

Never infer receipt quantities, purchase-order creation times, supplier identity, supplier-specific realized lead times, or lost-sales truth from receipt recency or stock snapshots.

## Adapter and diagnostic contract

- Preserve original source columns alongside explicitly named normalized columns.
- Build a stable collision-safe store×SKU key; reject null/blank identifiers and duplicate store-SKU-date keys.
- Parse dates strictly; preserve source timezone/cutoff semantics where available.
- Preserve returns, audit anomalies, and missing values as explicit states. Do not silently drop, net, or impute them.
- Validate `days_since_receipt` against `date - last_receipt_date` only after confirming timezone and inclusive-day conventions; report mismatches.
- Distinguish observed stock from derived stockout indicators. A zero or missing on-hand value must not automatically be interpreted as a lost sale.
- Use chronological splits, freeze cohorts using training-only information, and report missingness, anomalies, eligible series, and uncertainty.
- Separate observed sales/stock diagnostics from any reconstructed latent demand. No future stock or sales may be used to reconstruct earlier demand.

## What this source can and cannot establish

Potentially supported after semantic verification:
- Daily stock-level and stock-availability diagnostics.
- Receipt-recency stratification using the source's documented date fields.
- Descriptive associations between observed sales, stock, and receipt recency.
- Chronological evaluation of diagnostics where the temporal coverage and field completeness permit it.

Not supported by the published field inventory:
- Purchase-order lead time or supplier performance.
- Receipt quantities or complete receipt event histories.
- Replenishment cost/service optimization grounded in observed supplier terms.
- Causal lost-sales estimates without a validated demand-censoring design.

The source is supplementary to Issue #75 and cannot by itself satisfy Issue #120's requirement for verified PO/receipt events and realized supplier lead times. Do not enable a global calibration correction from this dataset.
