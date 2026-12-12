# Mendeley Retail V1 — Source Qualification

**Status:** provisional observed-stock supplementary candidate; not a full PO/receipt/lead-time source and not accepted as independent evidence from Zenodo.

This note records redacted aggregate evidence only. Original CSV and Parquet files were downloaded into ephemeral GitHub Actions runner storage and were not committed, cached, or uploaded.

## Source records and integrity

| Property | Mendeley | Zenodo comparator |
|---|---|---|
| Record | [DOI 10.17632/27x8mjm8k4.1](https://doi.org/10.17632/27x8mjm8k4.1), V1 | [DOI 10.5281/zenodo.19784493](https://doi.org/10.5281/zenodo.19784493) |
| Title | Retail Transactions and Stocks Data | Retail Transactions and Stocks Data |
| Creator | Jimmy Smith | Smith, Jimmy |
| License | CC BY 4.0 | CC BY 4.0 |
| Publication date | 2026-04-27 | 2024-03-28 |
| Compared file | `retail_sales_ml_apl.csv` | `sales_txn.parquet` |
| File size | 39,072,489 bytes | 8,040,154 bytes |
| SHA-256 | `da4763939baed1f46bfca7e893f9512a0294544494b1e794e5b8f2c59efbd2a1` | `bed632b98325d8c5f9c16a489cc2d5841d1e3e31a6977401662133b778f9e22e` |

Mendeley archive SHA-256: `f65cb8ace7d2d7864986dde91ae658311cd334e5d6c742d3a9f9f8bfc9675480`.

Mendeley inventory CSV SHA-256: `c765678a26c2d024e8300b8f5b4a67cb2e2bde6e24213f202914557d000ce37d`.

Zenodo Parquet MD5 `dcf18a0112798694be9263c78cad6cdd` and SHA-256 were verified against the pinned record file.

Aggregate evidence: [GitHub Actions run #46975485984](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/46975485984), artifact ID `15655683593`.

## Observed data profile

| Table | Rows | Columns | Date range | Distinct stores | Distinct products |
|---|---:|---:|---|---:|---:|
| Mendeley inventory | 284,755 | 18 | 2025-06-01 to 2026-04-24 | 40 | 2,326 |
| Mendeley sales | 125,751 | 17 | 2025-06-01 to 2026-04-24 | 40 | 2,326 |
| Zenodo sales comparator | 491,857 | source schema | 2023-12-31 to 2026-04-20 | 29 | 338 |

Mendeley inventory also contains 30 distinct supplier values. The maximum inventory `End Date` is `9999-12-31`; it is recorded as observed data, not interpreted as a real stock horizon.

## Chronology against the frozen #75 protocol

The Mendeley sales and inventory tables both cover **2025-06-01 through 2026-04-24** (328 calendar days inclusive). The frozen #75 protocol reserves 180 days for training and requires a 14-day purge before holdout scoring. Even if calibration consumed zero days, the theoretical remainder is only 134 days: at most **19 non-overlapping 7-day windows** or **9 non-overlapping 14-day windows**. This is below the protocol's minimum of 30 non-overlapping holdout windows per series and lead time. The dataset is therefore chronologically ineligible for #75's global-correction gate, independent of the unresolved stock semantics and missing PO/receipt fields. Do not truncate the training window, overlap holdout windows, or otherwise relax the frozen protocol to make this source eligible.

## Mendeley sales/inventory linkage

- Candidate sales key `Transaction Date + Store + Product No`: 123,928 unique keys and 1,823 duplicate rows. This is not a verified semantic row grain.
- Candidate inventory key `Start Date + End Date + Store + Product No`: 284,755 unique keys and no duplicate rows. This is not a verified semantic row grain.
- Exact `Store + Product No` candidate join matches 123,034/125,751 sales rows (97.84%) and 248,670/284,755 inventory rows (87.33%).
- Adding the mechanical interval condition `Start Date <= Transaction Date <= End Date` matches 92,591/125,751 sales rows (73.63%) and 90,147/284,755 inventory rows (31.66%).

These are key/interval coverage diagnostics only. They do not prove that the inventory interval denotes physical availability or that `Qty on hand` is a contemporaneous stock snapshot at the time of sale.

## Returns and inventory values

- `Is Return = 1`: 7,491 sales rows.
- `Reason of Return`: null in all 125,751 sales rows.
- Negative `Qty Sold`, `Sales Amount`, and `Cogs`: 7,491 rows each. Their count matches the return flag count; preserve them as return-associated negative values, not generic data errors.
- Inventory `Qty on hand`: 1,380 negative rows and 13,869 zero rows. Their operational meaning is undocumented.

## Mendeley ↔ Zenodo overlap

The two records have the same title, normalized creator identity, and license. A direct comparison downloaded the pinned Zenodo Parquet file, verified its MD5/SHA-256, normalized `Store/store`, `Product No/product_no`, and `Transaction Date/txn_dt`, then compared unique keys and per-key sums.

- Mendeley sales rows: 125,751; unique candidate keys: 123,928.
- Zenodo sales rows: 491,857; unique candidate keys: 491,857.
- Shared normalized store/product/date keys: **0**.
- Rows matched in either direction: **0**.
- Quantity, sales-amount and COGS aggregate comparisons: no shared keys, therefore not comparable.

No exact duplicate observations were found on these candidate keys. This does **not** prove source independence: retailer/operator identity and identifier namespace semantics are unknown, and common creator/title attribution remains. Do not count these records as two independent datasets without further provenance evidence.

## #120 field coverage

| Required concept | Status | Evidence / limitation |
|---|---|---|
| Transaction date | Observed | `Transaction Date`; timezone and event-time semantics unknown |
| Store identifier | Observed | `Store`; retailer/operator identity and stable namespace unknown |
| Product/SKU identifier | Observed | `Product No`; stable identity across sources unknown |
| Sales quantity and value | Observed | `Qty Sold`, `Sales Amount`, `Cogs`; units/currency unknown |
| Return indicator | Observed | `Is Return`; reason is entirely null |
| Supplier field | Observed | `Supplier`; supplier identity/namespace semantics unknown |
| On-hand quantity | Observed | `Qty on hand`; snapshot timing and meaning unknown |
| Inventory interval | Observed | `Start Date`, `End Date`; effective-date vs snapshot semantics unknown |
| Stock status/prices | Observed | `Stock Status`, stock unit prices and stock value fields |
| Purchase-order ID / creation timestamp | Absent from both file schemas | No PO event identifier or PO creation-time field |
| Physical receipt ID / timestamp / quantity | Absent from both file schemas | No receipt event or received-quantity field |
| Realized supplier lead time | Absent from both file schemas | Cannot derive actual lead time without PO and receipt events |
| Retailer/operator identity | Unknown | Not identified in publisher metadata or inspected columns |
| Collection method and source-system lineage | Unknown | Not documented sufficiently to establish operational provenance |
| Currency, units, timezone, stock snapshot cutoff | Unknown | Not established by the records |

## Qualification decision

**Provisional observed-stock supplementary candidate only.** The files contain sales and on-hand/inventory interval fields, but stock snapshot semantics are unknown. They are not a full PO/receipt/lead-time candidate and do not satisfy #120's end-to-end operational evidence requirements. The Mendeley and Zenodo records are not accepted as independent datasets.

No supplier lead time, physical receipt, PO event, or causal stock-availability claim is made.
