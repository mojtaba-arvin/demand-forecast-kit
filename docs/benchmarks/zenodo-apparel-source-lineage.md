<!-- SPDX-FileCopyrightText: 2026 Mojtaba Arvin -->
<!-- SPDX-License-Identifier: MIT -->

# Zenodo apparel source lineage and field semantics

**Related issues:** [#169](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/169), [#140](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/140), [#120](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/120), [#75](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/75)

## Primary-source identity and integrity

The reproducible [Zenodo retail diagnostics run](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/46499647627) queried the Zenodo record API and downloaded the original source file into a temporary directory.

| Property | Verified value |
| --- | --- |
| Publisher record | [Zenodo record 19784493](https://zenodo.org/records/19784493) |
| DOI | [10.5281/zenodo.19784493](https://doi.org/10.5281/zenodo.19784493) |
| Record title | Retail Transactions and Stocks Data |
| Creator | Smith, Jimmy (Zenodo API response) |
| Publication date | 2024-03-28 |
| Record version | Not supplied in the Zenodo API metadata |
| Record created | 2026-04-26T08:09:25.292273+00:00 |
| Record updated | 2026-04-29T13:46:07.073941+00:00 |
| Record licence identifier | `cc-by-4.0` (read from the Zenodo API response) |
| Selected source file | `sales_txn.parquet` |
| Selected file size | 8,040,154 bytes |
| Selected file published MD5 | `dcf18a0112798694be9263c78cad6cdd` (downloaded bytes verified) |
| Selected file SHA-256 | `bed632b98325d8c5f9c16a489cc2d5841d1e3e31a6977401662133b778f9e22e` (independently computed and pinned) |
| CSV file inventory entry | `sales_txn.csv`, 104,838,674 bytes, published MD5 `2b9202fe0c7659be042db9f3abbbdfe9` (inventory metadata only; CSV bytes not downloaded by this workflow) |
| Source shape (selected Parquet) | 491,857 rows × 25 columns |

The Zenodo API metadata and complete record file inventory are now preserved in [PR workflow run #46645265500](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/46645265500), artifact ID `15486293651`. The workflow independently verified the selected Parquet bytes against the publisher MD5 and the pinned SHA-256. It did not download the CSV, so the CSV size/checksum above are publisher inventory metadata only. The public source description does not identify the retailer/operator or explain the collection methodology. The complete API inventory contains only `sales_txn.csv` and `sales_txn.parquet`; no README, data dictionary, or methodology file is published in this record.

## Mirror lineage

The [LemeBase retail-forecasting-hackathon card](https://huggingface.co/datasets/LemeBase/retail-forecasting-hackathon) identifies the Zenodo source as the origin of `sales_txn.parquet` and states that this source was already Parquet and was copied unchanged. Its format-only statement says rows and values were not filtered, split, or aggregated.

This is a third-party mirror statement, not an independently performed byte-for-byte comparison between the Zenodo file and a downloaded mirror copy. The separate [LemeBase attribution manifest](https://huggingface.co/datasets/LemeBase/hackathon-retail-sets/blob/main/ATTRIBUTION.md) contains collection-wide transformation notes; those notes must not be applied to this Zenodo subset where the specific dataset card says the original Parquet file was copied unchanged. The mirror revision and a direct mirror checksum comparison are not part of the current diagnostics artifact.

The separate `LemeBase/hackathon-retail-sets` collection and its Set C schema must not be silently treated as the same artifact as the direct-source `LemeBase/retail-forecasting-hackathon` card. The available attribution manifest describes collection-level transformations, but the inspected evidence does not provide a pinned Set C revision plus a per-file lineage/hash proving that Set C `daily.parquet` is a transformed copy of Zenodo `sales_txn.parquet`. Consequently, this audit does **not** claim a verified original-to-Set-C column mapping or a complete Set C transformation/drop inventory. The field table below maps only the original Zenodo 25-column file to this repository's adapter. Set C lineage remains unknown until its exact file-level source mapping is evidenced.

## Field lineage and semantic status

The adapter maps the original source column names to normalized names using deterministic parsing and numeric/boolean casts. These are implementation-level normalization steps, **not business-semantic validation**.

| Original Zenodo field | Adapter field | What is established | What remains unknown |
| --- | --- | --- | --- |
| `TXN_DT` | `day` | Parsed as a calendar date | Exact business event represented by the date and observation cutoff |
| `STORE` | `store_id` | Preserved as a string identifier | Store identity meaning, ownership, and whether identifiers are stable aliases |
| `PRODUCT_NO` | `product_id` | Preserved as a string identifier | Product/SKU identity rules and identifier stability |
| `PRODUCT_DIVISION` | `product_division` | Raw category value preserved | Category codebook and hierarchy semantics |
| `PRODUCT_CATEGORY` | `product_category` | Raw category value preserved | Category codebook and hierarchy semantics |
| `PRODUCT_SUBCATEGORY` | `product_subcategory` | Raw category value preserved | Category codebook and hierarchy semantics |
| `PRODUCT_SEGMENT` | `product_segment` | Raw category value preserved | Category codebook and hierarchy semantics |
| `QTY_SOLD` | `observed_units` | Numeric values preserved, including negative values | Gross vs net demand, return-netting convention, and unit definition |
| `SALES_AMT` | `sales_amount` | Numeric value preserved | Currency, tax treatment, and gross/net accounting convention |
| `COGS` | `cost_of_goods_sold` | Numeric value preserved | Currency, cost basis, and treatment of returns/adjustments |
| `DSC_AMT` | `discount_amount` | Numeric value preserved | Currency and discount accounting convention |
| `DISCOUNT_PCT` | `discount_pct` | Numeric value preserved | Percentage scale and calculation basis |
| `QTY_ON_HAND` | `on_hand` | Numeric value preserved; zero values are reported | Whether it is a physical count, start/end-of-day snapshot, transaction-time value, or carried-forward value |
| `LATEST_OH_QTY` | `latest_on_hand` | Numeric value preserved, including negative values | Whether it is a later correction, separate snapshot, derived balance, or another measure |
| `IS_AUDIT_ANOMALY` | `is_audit_anomaly` | Boolean flag preserved | Audit criteria, source process, and what an anomaly denotes |
| `STOCK_UNIT_COST_PRICE` | `stock_unit_cost_price` | Numeric value preserved | Currency, unit basis, and valuation semantics |
| `STOCK_UNIT_SELLING_PRICE` | `stock_unit_selling_price` | Numeric value preserved | Currency, unit basis, and price timing |
| `STOCK_STATUS` | `stock_status_code` | Raw codes preserved (`R`, `C`) | Code meanings and whether they indicate availability, replenishment, or another status |
| `SALES_TYPE` | `sales_type_code` | Raw labels/codes preserved | Definitions and accounting meaning of each value |
| `LAST_RCPT_DT` | `last_receipt_day` | Date field preserved; not a purchase-order timestamp | Whether it records a physical goods-receipt event, an update marker, or a derived/entered date |
| `LAST_SOLD_DT` | `last_sold_day` | Date field preserved | Whether it means last transaction, last positive sale, or another event |
| `DAYS_SINCE_RECEIPT` | `days_since_receipt` | Integer field preserved; 410,790 comparable rows equal the simple calendar-day difference | Inclusive/exclusive convention and source calculation rules |
| `DAYS_SINCE_SALE` | `days_since_sale` | Integer field preserved | Source calculation rules and whether returns/cancellations affect it |
| `IS_RETURN` | `return_code` | Three raw integer values (-1, 0, 1) preserved | Meaning of each code and whether quantities/amounts are already netted |
| `IS_PHASING_OUT` | `is_phasing_out` | Boolean flag preserved | Operational definition and how/when the flag is assigned |

No original publisher data dictionary or methodology document defining these business fields was available in the inspected public record/mirror materials. The Zenodo API provides record metadata and file integrity, not the missing operational definitions. The mirror card provides a schema and lineage statement, not a substitute for the publisher's field definitions. The fields above therefore remain explicitly unknown where shown; no semantics are promoted from column names or observed correlations.

## Reproducible diagnostic evidence

The successful [workflow run](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/46499647627) uploaded artifact `zenodo-retail-stock-diagnostics` (artifact ID `15416221782`). The report establishes:

- 491,857 rows, 25 source columns, 851 store-product series, 29 stores, 338 products, and 842 observed dates (2023-12-31 through 2026-04-20).
- A chronological 70/30 date split with evaluation beginning 2025-08-11: 378,203 training rows over 589 dates and 113,654 evaluation rows over 253 dates.
- 603 series with at least 180 training days and at least 30 evaluation days.
- All 410,790 rows with both receipt-date and elapsed-day values match the simple calendar-day difference. This checks arithmetic consistency only; it does not establish that the date denotes a physical receipt event.
- Return, stock-status, sales-type, anomaly, zero-stock, and negative-`latest_on_hand` distributions are retained as descriptive observations.

The source is suitable only for supplementary observed-field and receipt-recency diagnostics under these limitations. It does not establish purchase-order creation dates, receipt quantities/events, supplier-specific realized lead times, lost-sales truth, or replenishment cost/service outcomes. It cannot satisfy Issue #120 or Issue #75 and must not enable a global calibration correction.

## Closure boundary

This audit records the primary-source identity, licence, complete record file inventory, selected-file checksum, adapter mapping, available direct-source mirror statement, and unresolved business semantics. It does **not** verify the Set C file-level lineage, the mirror bytes, or unknown business fields. Reopen or extend the audit when the exact Set C revision/file mapping, a direct mirror comparison, or original publisher documentation/documented response becomes available.
