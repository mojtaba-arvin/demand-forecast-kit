# Avlijas/Dryad retail source qualification

**Status:** Not publicly discoverable; unqualified.  
**Checked:** 2026-12-14  
**Candidate:** Avlijas, Vukanovic Dumanovic & Radunovic (2021), *Measuring the Effects of Automatic Replenishment on Product Availability in Retail Stores*, [Sustainability 13(3), 1391](https://www.mdpi.com/2071-1050/13/3/1391).  
**DOI stated by the article:** [10.5061/dryad.dr7sqv9x7](https://doi.org/10.5061/dryad.dr7sqv9x7).  
**Related article DOI:** 10.3390/su13031391.

## Public lookup evidence

The repository-owned, public-only inspection ran as [GitHub Actions run #49266718478](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/49266718478). Its redacted metadata-only artifact is #16738934691 and is retained by Actions for 14 days.

| Request | HTTP result | Evidence |
| --- | ---: | --- |
| Canonical Dryad DOI metadata endpoint | 404 | No dataset metadata returned |
| Anonymous search filtered by exact dataset DOI | 200 | Zero results |
| Exact article title plus author Avlijas | 200 | Zero results |
| Author-only search for Avlijas | 200 | Zero results |
| Related publication DOI filter (relatedId=10.3390/su13031391) | 200 | Zero results |
| Related-work identifier filter with article relationship | 200 | Zero results |

Dryad's [official API documentation](https://github.com/datadryad/dryad-app/blob/main/documentation/apis/README.md) documents the public REST and search APIs. Its [API implementation](https://github.com/datadryad/dryad-app/blob/main/app/services/stash_api/solr_search_service.rb) maps DOI and related-publication search filters to indexed metadata. The article's [Data Availability Statement](https://www.mdpi.com/2071-1050/13/3/1391) names the DOI and separately exposes a reviewer-share URL. The reviewer URL was not used.

## Qualification decision

No public Dryad record was returned, so no dataset version, file inventory, file sizes/checksums, file-level licence, README, or row-level schema could be inspected. This proves only that the cited DOI is not currently discoverable through the checked public endpoints; it does not prove that the DOI is invalid or that no restricted record exists.

The article's CC BY 4.0 licence does not establish the data-file licence. No raw files were downloaded, committed, or uploaded. No credentials or reviewer-share URLs were used.

The article describes 85 stores, 95 SKUs, 365 days in 2018, 2,318,693 SKU/store/day observations, and a binary perpetual-inventory stock-out outcome. The outcome is store-level availability, not shelf availability. The paper does not establish numeric on-hand snapshots, PO creation identifiers/timestamps, physical receipt events/quantities, supplier identity, or realized supplier lead times.

The 365-day chronology cannot satisfy #75's frozen requirement of 30 non-overlapping holdout windows per series at both 7- and 14-day horizons after 180 training days and a 14-day purge. Even before a calibration block, at most 171 days remain: 24 seven-day windows or 12 fourteen-day windows.

**Decision:** Do not use this candidate for #120 full-chain acceptance or #75 global correction. Retain it only as an unverified bibliographic lead unless the DOI is corrected or a public dataset record becomes discoverable. #120 and #75 remain open; no evidence gate is relaxed.
