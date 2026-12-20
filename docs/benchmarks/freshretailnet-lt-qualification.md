# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT

# FreshRetailNet-LT coverage qualification

**Related issue:** [#529](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/529)  
**Status:** source coverage screening only; not independent replication and not #120 full-chain evidence.

## Pinned source

- Dataset: [Dingdong-Inc/FreshRetailNet-LT](https://huggingface.co/datasets/Dingdong-Inc/FreshRetailNet-LT)
- Immutable v1.0 data revision: `01c3bb306415e09d3ccd2fe762f33eb3aeb2affd`
- Licence declared by the dataset card: CC BY 4.0
- Expected Parquet inventory: train 7,869,549 rows / 315,398,578 bytes; eval 70,000 rows / 2,009,424 bytes.
- The script computes and records local SHA-256 values after downloading both files. Raw Parquet files remain ephemeral and are never committed.

## Run

Use the manual GitHub Actions workflow **FreshRetailNet-LT coverage qualification**, or run:

```bash
python scripts/qualify_freshretailnet_lt_coverage.py \
  --output artifacts/freshretailnet-lt-qualification.json \
  --coverage-output artifacts/freshretailnet-lt-series-coverage.csv
```

The workflow is manual-only because the 315 MB train file is intentionally not downloaded on every pull request.

## Method

- Preserve the complete seven-field warehouse/product hierarchy as the SKU-location series key.
- Validate row uniqueness, dates, numeric fields, 24-hour vectors and stockout-count consistency through the existing FreshRetailNet adapter.
- Compute per-series first/last dates, observed dates, calendar span, missing calendar days and longest uninterrupted run.
- Freeze dense/intermittent/sparse membership from the global first 180 training days only: dense >=90 active days; intermittent 9–89; sparse 8 active days. Series below eight active days are reported separately.
- Count series whose longest uninterrupted training run reaches the 614-day preliminary floor: 180 training days + 14 purge days + 30 non-overlapping 14-day windows.
- Report train/eval date overlap and shared series. Evaluation labels are excluded from cohort assignment and eligibility.
- Report per-column null counts; nested vector nulls are rejected by the adapter. No imputation is performed. The source's date-only `dt` field has no documented timezone semantics, so no timezone is inferred.
- Export the per-series table separately from the aggregate JSON report.

## Interpretation boundaries

The 614-day value is a lower bound before any separate calibration/selection allocation; meeting it does not mean a series passes the full #75 protocol. The published evaluation split contains exposed labels and must not be used for tuning or final-holdout scoring.

FreshRetailNet-LT and FreshRetailNet-50K are both published by Dingdong-Inc. Their independence is unproven, so LT cannot count as independent replication merely because it is a separate release. The LT card still lacks a technical report and uses anonymous authors with a placeholder arXiv identifier.

The schema contains normalized sales and hourly stock-status flags, not numeric on-hand snapshots, purchase orders, physical receipt IDs/quantities/timestamps, supplier identity or realized supplier lead times. It cannot satisfy #120. No global calibration correction, physical-unit interpretation, inventory-cost claim or supplier lead-time claim is authorized.
