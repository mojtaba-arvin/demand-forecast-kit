# Multi-level retail assortment ERP study — source screen

**Screened:** 2026-12-22  
**Candidate:** #28 in the [retail dataset candidate register](../benchmarks/retail-dataset-candidate-register.md)  
**Disposition:** unqualified observed-stock research lead; not accepted for #75 or #120.

## Source identity

- Paper: *A Multi-Level Deep Reinforcement Learning Approach for Dynamic Assortment Control in Large-Scale Retail Networks*, IEEE Access, Volume 14, pp. 177965–177987, published 2026-11-12.
- DOI: [10.1109/ACCESS.2026.3753574](https://doi.org/10.1109/ACCESS.2026.3753574).
- Public reproducibility repository: [LectRobertas/multi-level-ppo-assortment](https://github.com/LectRobertas/multi-level-ppo-assortment).

## Evidence stated by the paper

- The study uses anonymized internal ERP data from a commercial retailer; the paper does not name the operator, so independence from the other candidate source families is not established.
- The network has 26 stores and approximately 35,786 unique SKUs.
- The paper describes three relational tables: SKU metadata, location metadata, and historical daily sales.
- Historical daily records include store/SKU/date, realized sales and remaining stock; the paper says the history spans 2022-01-01 through 2024-09-01.
- The paper states the full commercial transaction-level dataset cannot be released because of confidentiality.
- The paper's evaluation reserves only weeks 37–40 of 2024 as a four-week temporal test segment. This is not the repository's frozen 30-window holdout protocol.

## Public sample and rights boundary

The linked repository contains selected implementation components and representative sample files: `sample_daily_history.parquet`, `sample_items.parquet`, and `sample_locations.parquet`. Its README reports 5,000,000 sample history rows, 4,176 item rows and 26 location rows. It explicitly warns that the anonymized sample may not represent the full commercial dataset and states: code is MIT; sample data are CC BY-NC 4.0 or research-use only. The code licence does not grant commercial rights to the sample or the unavailable full dataset.

No sample file was downloaded, cached, committed, or used. No external contact, data request, licence negotiation or purchase was made.

## Qualification against repository gates

### Issue #75 — independent retail outcome evidence

Potentially useful as a supplementary observed-stock and assortment-replay research lead because the paper describes real ERP-derived daily sales and remaining-stock observations. The operator is anonymized, so source independence from other registered candidate families cannot be asserted. It is **not accepted** because:

1. The full commercial dataset is confidential and unavailable publicly; the sample is restricted to non-commercial/research use and may not be representative.
2. The paper does not provide per-series coverage, uninterrupted-day counts, or dense/intermittent/sparse cohort minima. The network-level date span does not prove that any eligible SKU-location series meets the frozen chronology.
3. The paper's four-week 2024 test period does not meet the frozen 30 non-overlapping holdout-window requirement. Do not substitute the paper's test split for the repository protocol.
4. Remaining-stock values are described, but no independently defined stockout/lost-demand outcome label or shelf-availability measurement is established by the public materials.

No calibration threshold, training window, purge, cohort minimum, holdout definition or global-correction gate is changed. Global calibration correction remains disabled.

### Issue #120 — full observed supply-chain chain

Not eligible. The paper and public repository do not evidence purchase-order IDs/creation events, supplier identities, physical goods-receipt events/quantities/timestamps, or realized supplier lead times. SKU purchasing prices are not supplier or PO lifecycle evidence. Do not infer physical arrival from stock movements or remaining-stock fields.

## Next qualification condition

Revisit only if the data owner makes the full dataset available under rights suitable for the intended research/commercial use and supplies a data dictionary, source-lineage statement, stable store/SKU keys, per-series date coverage, and the original stock/receipt event semantics. Any new source version must be pinned and its licence and provenance independently checked before use.

## References

- [IEEE Xplore paper](https://doi.org/10.1109/ACCESS.2026.3753574)
- [Klaipėda University repository record](https://www.ku.lt/cris/entities/publication/fee1670a-58ee-4a94-8fcf-c732221daec3)
- [Public code and sample repository](https://github.com/LectRobertas/multi-level-ppo-assortment)
