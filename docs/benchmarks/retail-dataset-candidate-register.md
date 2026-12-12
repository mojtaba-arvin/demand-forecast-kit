<!-- SPDX-FileCopyrightText: 2026 Mojtaba Arvin -->
<!-- SPDX-License-Identifier: MIT -->

# Retail dataset candidate register

**Related:** #173, #120, #75  
**Assessed:** 2026-12-12

## Qualification rule

A full-chain benchmark must have rights-cleared original data, stable SKU-location identity, observed sales and on-hand snapshots, replenishment/order events, PO creation and physical receipt timestamps/quantities, supplier identity, and sufficient chronological coverage. A stock flag, receipt-recency proxy, assumed lead time, or sales-only dataset does not pass. Unknown semantics are not evidence.

## Candidate register

| # | Primary source | What is evidenced | Status and gaps |
|---:|---|---|---|
| 1 | [Retail Transactions and Stocks Data — Mendeley V1](https://data.mendeley.com/datasets/27x8mjm8k4/1), DOI [10.17632/27x8mjm8k4.1](https://doi.org/10.17632/27x8mjm8k4.1), Jimmy Smith (2026) | Publisher describes daily transaction sales and SKU on-hand for 40 stores, 2,326 SKUs, three divisions; CC BY 4.0. Original V1 files: `retail_inventory_ml_apl.csv` (95.4 MB) and `retail_sales_ml_apl.csv` (37.3 MB); file bytes/checksums not independently downloaded yet. | **Observed-stock candidate, partial.** Exact dates, row grain, join keys, snapshot cut-off/semantics, PO/receipt events and lead times are not established. Compare provenance with #2; do not count as independent until deduplicated. |
| 2 | [Retail Transactions and Stocks Data — Zenodo 19784493](https://zenodo.org/records/19784493), DOI [10.5281/zenodo.19784493](https://doi.org/10.5281/zenodo.19784493), Jimmy Smith | Original Parquet: 491,857 rows, 25 columns, 851 store-product series, 29 stores, 338 products, 842 dates (2023-12-31–2026-04-20); CC BY 4.0. Publisher MD5 and pinned SHA-256 verified in this repository. | **Observed-stock/receipt-recency candidate, partial.** No data dictionary/methodology; operator, snapshot timing, returns/status codes and receipt semantics unknown. No PO, receipt quantities, supplier identity or realized lead times. #140 adapter and diagnostics are descriptive only. Possible common lineage with #1 unresolved. |
| 3 | [VN2 Inventory Planning Challenge — SupChains](https://supchains.com/vn2-inventory-competition/), [Zenodo 10.5281/zenodo.23265416](https://zenodo.org/records/23265416), Vandeput (2025) | Original organizer archive pinned in this repository; 599 store-product series, 67 stores, 297 products, 157 weekly periods; real anonymous-retailer challenge data; CC BY 4.0. | **Inventory-policy challenge, partial.** Weekly in-stock flags are not physical on-hand. Two-week arrival is a simulator rule, not observed supplier lead time; no observed PO-to-receipt chain. |
| 4 | Rekik et al., [Inventory Record Inaccuracy in Grocery Retailing](https://doi.org/10.1111/jbl.70079), [Cardiff record](https://orca.cardiff.ac.uk/id/eprint/188301/) (2026) | Paper describes ~24,000 SKUs, 11 UK stores, daily replenishment quantity, end-of-day stock and daily sales/revenue. | **Strong field fit, inaccessible.** The paper says participants did not consent to public sharing. No raw dataset or reuse licence is available from the public article. The author-contact lead #182 was closed as not planned; no inquiry was sent. |
| 5 | Sweeney, [Shanghai retailer dissertation](https://drum.lib.umd.edu/items/7f14c6d4-d924-4ea7-b7ec-a8950f883bf7), University of Maryland (2015) | Documents six archival tables: store/DC inventory, retailer replenishment orders, DC shipments, supplier POs, supplier receipts and sales; 714 SKUs/78 stores over Apr–Oct 2011. | **Potential full chain, raw data unavailable.** Dissertation is documentation, not the underlying files. Rights remain unestablished and seven months may fail holdout minima. The #172 outreach lead was closed as not planned; no inquiry was sent. |
| 6 | [M5 Forecasting Accuracy — Kaggle](https://www.kaggle.com/competitions/m5-forecasting-accuracy/data) | Daily unit sales for 30,490 item/store series, calendar and price covariates. | **Forecasting-only.** No on-hand, POs, receipts or supplier lead times in core files; competition terms apply. |
| 7 | [Corporación Favorita Grocery Sales — Kaggle](https://www.kaggle.com/competitions/favorita-grocery-sales-forecasting/data) | Daily store/item sales with promotion and metadata. Published research using the data explicitly notes no SKU availability information. | **Forecasting-only.** No observed stock, PO/receipt or lead-time fields; competition terms apply. |
| 8 | [Online Retail II — UCI](https://archive.ics.uci.edu/dataset/502/online+retail+ii) | 1,067,371 transaction lines, Dec 2009–Dec 2011; invoice, product, quantity, time, price and customer/country; CC BY 4.0. | **Transaction-only.** No inventory/replenishment. Same retailer lineage as #9; not independent replication. |
| 9 | [Online Retail — UCI](https://archive.ics.uci.edu/dataset/352/online+retail) | Transaction-level UK online retail invoice, stock-code, quantity, date, price and customer/country fields. | **Transaction-only; same retailer lineage as #8.** No stock, PO/receipt or lead-time evidence. |
| 10 | [The Complete Journey — dunnhumby](https://www.dunnhumby.com/source-files/), [user guide](https://cran.auckland.ac.nz/web/packages/completejourney/vignettes/completejourney.html) | Two years of household purchases from 2,500 frequent-shopper households, with basket/product/store IDs and selected demographics/marketing. | **Transaction/customer-behaviour control.** No evidenced on-hand, POs, physical receipts or supplier lead times. Treat row-level customer data as sensitive. |
| 11 | [Instacart Market Basket — Kaggle](https://www.kaggle.com/competitions/instacart-market-basket-analysis/data) | Anonymized prior orders, order timing, product IDs and reorder indicators. | **Basket control.** No store inventory, receipts or supplier lead times; competition terms apply. |
| 12 | [Retailrocket e-commerce dataset — Kaggle](https://www.kaggle.com/datasets/retailrocket/ecommerce-dataset) | View, add-to-cart and transaction events plus time-dependent item properties/category hierarchy. | **Clickstream control.** Item properties are not a verified store×SKU on-hand history or supplier ledger; availability-like fields need source semantics. |
| 13 | [Rossmann Store Sales — Kaggle](https://www.kaggle.com/competitions/rossmann-store-sales/data) | Daily sales/customer totals for 1,115 German stores with store, holiday, promotion and competitor covariates. | **Store-sales forecasting control.** No SKU-level demand, observed inventory, PO/receipt or lead-time fields; competition rules apply. |
| 14 | [H&M Personalized Fashion Recommendations — Kaggle](https://www.kaggle.com/competitions/h-and-m-personalized-fashion-recommendations/data) | Customer/article purchase history and article/customer metadata. | **Transaction/recommendation control.** No verified store×SKU on-hand, PO/receipt or supplier lead-time fields; competition rules apply. |
| 15 | [MIT CTL multi-echelon retail inventory capstone](https://ctl.mit.edu/pub/thesis/assessing-value-dynamic-multi-echelon-inventory-optimization-retail-distribution) | The public capstone documents a sponsor-owned U.S. grocery retailer network and a multi-echelon inventory-optimization project. | **Potential full-chain research lead, not acquired.** Previously recorded large row counts are not corroborated against this exact public capstone. Sponsor deliverables are confidential; no raw download, schema, stable joins, receipt semantics, or reuse permission is established. The #181 outreach lead was closed as not planned; no inquiry was sent. |
| 16 | [Inventory record inaccuracy and store-level performance — EJOR](https://www.sciencedirect.com/science/article/pii/S0925527321000876) | Abstract reports real-life international fashion retailer data with >5.25M inventory items across 81 stores. | **Observed-inventory research lead, access unknown.** Public abstract does not establish open files, sales/PO/receipt linkage or licence. |

| 17 | Avlijas, Vukanovic Dumanovic & Radunovic, [Measuring the Effects of Automatic Replenishment on Product Availability in Retail Stores](https://www.mdpi.com/2071-1050/13/3/1391), Sustainability 13(3), 1391 (2021); [Dryad DOI 10.5061/dryad.dr7sqv9x7](https://doi.org/10.5061/dryad.dr7sqv9x7) | Paper reports 85 stores, 95 SKUs, 365 days in 2018 and 2,318,693 SKU/store/day observations; ERP-derived sales, promotion, store-density, manual/automatic ordering, and a binary perpetual-inventory stock-out outcome. | **Potential independent stock-out/replenishment-outcome candidate, not yet verified.** The article's Data Availability Statement identifies the Dryad DOI and separately exposes a reviewer-share URL; only the DOI is the canonical public dataset identifier. The paper describes ERP-derived sales, ordering-system type, covariates and a binary perpetual-inventory stock-out outcome. Its CC BY 4.0 article licence does not establish the data-file licence. Dryad's general file policy expects CC0-compatible data, but the exact DOI record's licence, version, files, README and row-level schema remain unverified. The published description does not establish numeric on-hand snapshots, PO IDs/timestamps, physical receipt events/quantities, supplier identity, or realized lead times. No raw data was downloaded. |
| 18 | [Febelco/UHasselt supplier-reception thesis](https://documentserver.uhasselt.be/bitstream/1942/47180/1/96139ad7-309b-42ec-8974-7bf8e35c0d4b.pdf), thesis source tracked in #226 (2025) | Thesis PDF reports 45,476 technical reception events over Jan 2024–Jan 2025, with reception number, product, PO, vendor, order/delivery/availability timestamps, ordered/received quantities, theoretical lead time, and supplier/warehouse processing intervals. | **Supplier lead-time supplement only; inaccessible.** Raw operational extract and reuse licence are not publicly deposited. It does not establish grocery store-level sales/on-hand/stock-out outcomes. The #226 outreach lead was closed as not planned; no inquiry was sent. |

## Ranked recommendation

1. **Public observed-stock supplementary lane:** inspect Mendeley #1 from original publisher files. It explicitly advertises daily sales and on-hand, but dates, schema, snapshot semantics and overlap with Zenodo #2 must be resolved. Zenodo #2 has stronger file-integrity and descriptive evidence but undocumented business semantics.
2. **Inventory-policy replay:** VN2 #3 is the strongest reproducible public option already verified here. Keep challenge simulator assumptions explicit; its two-week delay is not observed supplier performance.
3. **Potential full PO/receipt/lead-time chain:** Shanghai #5 has the strongest documented field coverage, but raw data and rights are unavailable. MIT #15 and Rekik #4 are inaccessible research references, not usable public datasets. Febelco #18 is a supplier-reception supplement only and cannot establish retail stockout outcomes.
4. **Demand-only controls:** #6–#14 are useful forecasting controls but cannot establish inventory economics or supplier lead-time calibration.

## Gap against #120

| Requirement | Evidence found | Decision |
|---|---|---|
| Stable SKU-location sales | Mendeley, Zenodo, VN2, M5, Favorita and transaction controls | Present in varying grains; source joins and temporal eligibility require verification |
| Observed on-hand snapshots | Mendeley advertises on-hand; Zenodo has QTY_ON_HAND with unknown semantics; Shanghai/MIT papers describe inventory tables | No public source passes semantic and rights gates |
| Replenishment quantities/events | Rekik describes daily replenishment; Shanghai describes retailer/DC orders and shipments; MIT reports transfer/PO tables | Underlying raw data inaccessible or permission-unverified |
| PO timestamps and stable PO IDs | Shanghai documents joinable PO/receipt tables; MIT schema not verified | No public rights-cleared row-level source |
| Physical receipt dates/quantities | Shanghai documents supplier receipt tables; MIT not schema-verified | No public rights-cleared source |
| Supplier identity and realized lead times | Shanghai documents vendor/PO/receipt linkage; other leads incomplete or simulated | No qualifying public source |
| Chronological cohort minima | Mendeley/Zenodo may support daily splits; VN2 is weekly and short; Shanghai covers seven months | Must be quantified from original files; do not relax thresholds |

## Acquisition controls

- Acquire from canonical publisher/organizer URLs only; pin DOI/version, terms, file inventory, byte size, publisher checksum and independent SHA-256.
- Keep raw data in temporary local/workflow storage. Do not commit raw data, customer-level records, credentials or private correspondence.
- Upload only redacted manifests and aggregate diagnostics to public CI unless exact terms permit raw-data redistribution.
- Preserve source columns/codes and unknown semantics. Never infer receipt events, supplier lead times, in-stock truth or lost sales from proxies.
- Group mirrors and format conversions under canonical sources; do not count mirrors as independent data-generating processes.
- Promote a candidate to #120 only after every field, rights condition and coverage threshold is evidenced.

## Dryad rights and evidence interpretation — 2026-12-12

The [published article](https://www.mdpi.com/2071-1050/13/3/1391) confirms a one-year, 85-store, 95-SKU ERP-derived SKU/store/day study and states that its data are openly available through the Dryad DOI. The paper's CC BY 4.0 licence applies to the article; it must not be treated as the dataset's licence. Dryad's [current file requirements](https://dev.datadryad.org/help/requirements/files) describe CC0-compatible data-file terms, but that general policy is not a substitute for reading the exact dataset record and version metadata.

The article's reviewer-share URL is a separate access route, not a replacement for the stable DOI. No claim is made that the reviewer URL remains valid or that the current Dryad record has been retrieved. The package's exact files, file sizes/checksums, README, record-level licence and row-level schema remain open verification items. Do not download the data or promote the candidate until those checks and the repository's issue-scoped acquisition controls are satisfied.

## Outcome

Eighteen distinct records across UCI, Kaggle, Mendeley, Zenodo, SupChains, dunnhumby, academic publishers/repositories, MIT CTL, Dryad, and the Febelco/UHasselt supplier-reception study have been assessed. **No publicly accessible, rights-cleared source currently proves the complete observed sales + on-hand + PO + physical receipt + supplier realized lead-time chain required by #120.** The Avlijas et al. Dryad record is a potentially useful independent stock-out/replenishment-outcome candidate, but its files, licence and row-level schema remain unverified and it lacks documented PO/physical-receipt/realized-lead-time fields. Keep #120 and #75 open; keep global calibration correction disabled. Mendeley and Zenodo Jimmy Smith records are not independent replication until provenance and row overlap are resolved.


## Rights and real-data availability cross-check

The classifications below distinguish an underlying real-world dataset from an openly reusable dataset. A competition download or a public landing page is not, by itself, an open redistribution licence.

| Candidates | Real/synthetic assessment | Access and rights status |
|---|---|---|
| #1 Mendeley | Publisher describes records from a retail business; underlying collection provenance is not independently documented. | Public V1 download; two CSV files listed as 95.4 MB and 37.3 MB; sizes are publisher metadata, not independently measured bytes. CC BY 4.0 stated by publisher. Keep attribution and version/hash manifest. |
| #2 Zenodo | Source is attributed to a retail business; operator and collection method undisclosed. | Public V1 files; Zenodo metadata says CC BY 4.0. No methodology/data dictionary. |
| #3 VN2 | Organizer identifies real anonymized retailer history, with challenge/simulator layers around it. | Public organizer archive; CC BY 4.0 source metadata. Use the organizer archive and cite; simulator assumptions remain separate from observations. |
| #4 Rekik et al. | Real participating grocery retailer data as described by the paper. | Raw supporting data explicitly not publicly shared because participants did not consent; no public redistribution licence. No inquiry sent; #182 closed as not planned. |
| #5 Shanghai dissertation | Real archival retailer/DC operational records as described by the dissertation. | Dissertation is public; raw operational files are not deposited. Access and reuse permission unknown. No inquiry sent; #172 closed as not planned. |
| #6 M5 | Real Walmart sales history used in a forecasting competition. | Files are available under Kaggle competition terms; do not assume CC/public-domain redistribution. |
| #7 Favorita | Real Corporación Favorita store/item sales. | Files are available under Kaggle competition terms; no observed inventory fields in the documented schema. |
| #8–#9 UCI Online Retail / II | Real transaction records from the same UK online retailer. | UCI records state CC BY 4.0. The two releases are one retailer lineage, not independent sources. |
| #10 dunnhumby Complete Journey | Retailer household transaction extract described as real purchases over two years. | Public source page/user guide exists; exact current reuse/redistribution terms must be checked before copying or CI use. No licence claim made here. |
| #11 Instacart | Anonymized order/basket history from the real Instacart service. | Kaggle competition download/terms; not treated as an open redistribution licence. |
| #12 Retailrocket | E-commerce event dataset presented as real-world interaction logs. | Public Kaggle dataset record; exact licence/redistribution terms not verified in this assessment. |
| #13 Rossmann | Real daily sales from 1,115 Rossmann stores. | Kaggle competition files are subject to competition rules; not treated as CC-licensed. |
| #14 H&M | Real customer/article transaction history from H&M. | Kaggle competition files are subject to competition rules; no public redistribution permission assumed. |
| #15 MIT CTL capstone | Thesis reports a real sponsor-owned retailer project. | Thesis is public, but previously recorded large row counts are not corroborated against this exact capstone. Underlying data rights and download access are unknown; #181 closed as not planned. Do not treat thesis tables as downloadable data. |
| #16 EJOR inventory study | Real international fashion retailer inventory records as described in the paper. | Article abstract is public; raw data download and reuse rights not established. |
| #17 Avlijas et al. / Dryad | Paper describes a real grocery-retailer ERP-derived dataset and states that it is available in Dryad. The article itself is published under CC BY 4.0. | Do not transfer the article licence to the data. Dryad's general file policy expects CC0-compatible data, but the exact DOI record's licence/version still needs verification. The article's reviewer-share URL is distinct from the canonical DOI. Exact package/files/README/schema remain unverified; potential stock-out/outcome replication only, not full PO/receipt/lead-time evidence. |
| #18 Febelco/UHasselt | Thesis describes real supplier-reception records. | Raw extract and reuse terms are not public; supplementary procurement/lead-time evidence only; #226 closed as not planned. |

No candidate is labelled synthetic as a usable empirical source. The synthetic procurement and shelf-restocking datasets discovered during broad web search were deliberately excluded from the empirical shortlist: they can support software fixtures or sensitivity simulations only, never #120/#75 evidence.


## Additional screened but excluded source — synthetic pharmaceutical inventory simulation (2026-12-06)

[Pharmaceutical Warehouse Inventory Dataset](https://github.com/chandanc5525/pharma-inventory-optimization) advertises a broad, relational operational schema: daily inventory snapshots for 5 warehouses and 60 SKUs over 2024-01-01–2025-12-31, plus 7,612 purchase orders with ordered/received quantities and promised/actual lead-time fields. The repository README explicitly states that the dataset is **synthetic**, generated by a day-by-day inventory simulation; its apparent PO/receipt chronology and inventory identities are therefore constructed, not observations from an independently verified retailer or distributor. The public repository root has no `LICENSE` file, so reuse terms are also unverified. Only the README and repository metadata were inspected; no raw data files were downloaded.

**Decision:** reject for #120 and #75 empirical validation. It is not evidence of observed supplier performance, stockout outcomes, or an independent retail data-generating process. Do not copy its data or claim a usable licence. At most, its published schema can inform future synthetic test-fixture design after a separate licence/terms review.
