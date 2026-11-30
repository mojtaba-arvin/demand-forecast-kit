# VN2 inventory challenge: verified source and replay protocol

**Related issue:** [#132](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/132)
**Organizer:** [VN2 Inventory Planning Challenge](https://supchains.com/vn2-inventory-competition/)
**Citation:** Vandeput, N. (2025), *VN2 Inventory Planning Challenge*, SupChains.
**Data DOI:** [10.5281/zenodo.23265416](https://doi.org/10.5281/zenodo.23265416)
**Data licence:** CC BY 4.0
**Assessment date:** 2026-11-30

## Original organizer archive

The reproducible acquisition workflow downloads the organizer's published archive:

`https://supchains.com/downloads/vn2-inventory-competition.zip`

The downloaded archive is pinned by byte size and SHA-256:

- Bytes: `471352`
- SHA-256: `582fb9a3849ae3a9250c2108a65562ef9d45abd653cc3e79d28f8b8f9cfdba81`

The Zenodo record supplies the CC BY 4.0 licence/provenance metadata. Its published file-level MD5s did not match the organizer ZIP's member basenames, so this repository does **not** claim that the organizer ZIP is byte-for-byte identical to a Zenodo record file. The organizer archive is independently pinned by its computed SHA-256, and the manifest records SHA-256 and computed MD5 for every member.

The verified archive contains 13 CSV files:

- `Week 0 - 2024-04-08 - Initial State.csv`
- `Week 0 - 2024-04-08 - Sales.csv`
- `Week 0 - In Stock.csv`
- `Week 0 - Master.csv`
- `Week 0 - Submission Template.csv`
- `Week 1 - 2024-04-15 - Sales.csv` through `Week 8 - 2024-06-03 - Sales.csv`

It also contains `README.md`, `vn2_play.py`, `vn2_simulate.py`, and `vn2_benchmark.py`. The archive README and independently loaded source tables agree on 157 historical weekly periods, 599 Store×Product series, 67 stores, and 297 products. The source retailer is anonymous; the organizer warns that some historical stock flags may be wrong.

Raw CSV files are downloaded and extracted only in a temporary directory. The workflow artifact contains the provenance manifest, aggregate replay results, and small review-only source files; it excludes raw CSVs and generated order files.

## Official simulator assumptions — not observed supplier performance

The official challenge code defines the following rules:

- Six weekly order decisions are made before Weeks 1–6. Order (k) arrives at the start of Week (k+2); orders 7 and 8 are zero.
- The policy receives only sales and in-stock data through Week (k-1), plus the master hierarchy and inventory state at the end of Week (k-1).
- Weekly sales are the realized demand input. Sales served are (min(	ext{start inventory}, 	ext{weekly sales})); unmet demand is lost, with no backorders.
- Holding cost is €0.20 per unit left at week end. Shortage cost is €1.00 per lost unit. Goods in transit are not charged.
- Weeks 1–2 are setup; the scored period is Weeks 3–8.

These are challenge rules and scoring weights. The two-week delay is an assumed competition lead time, not an observed supplier-specific lead time. The score is not general retailer replenishment economics.

## Deterministic replay and policy comparison

The `VN2 source archive inspection` workflow verifies the pinned archive, checks the complete member inventory, loads the official simulator in a temporary directory, and runs two policies on the same realized weekly sales, stock flags, initial inventory, and simulator:

1. **Official reference:** organizer's seasonal 13-week moving-average policy, ordering up to four weeks of forecast.
2. **Unseasonalized baseline:** a 13-week mean of in-stock observed sales, ordering up to four weeks of forecast, with no seasonal adjustment.

Both policies are called by the official `vn2_play.py` interface. At each decision, the official player supplies only information available through the previous week, so future challenge sales and stock flags are not passed to the policy. The manifest records setup cost, Weeks 3–8 score, lost-sales units, holding and shortage costs, orders placed, ending inventory, ending in-transit units, and weekly aggregates.

The official policy must reproduce the published setup cost (€913.8) and benchmark score (€4,334.0); the workflow fails if it does not. The unseasonalized policy is a controlled comparison that changes seasonal adjustment only. Results are descriptive challenge replay evidence, not proof of realized supplier performance.

To reproduce locally, install the pinned runtime and run:

```bash
python -m pip install numpy==2.3.4 pandas==2.3.3
python scripts/inspect_vn2_source.py --output-dir artifacts/vn2-source-review
```

The script downloads the organizer archive, verifies its pinned byte size/SHA-256 and Zenodo licence metadata, computes member hashes, extracts into a temporary directory, runs both policies, and writes `vn2-source-manifest.json`. Temporary raw data and order files are deleted when the run finishes.

## Public Parquet mirror — separate, not used as replay input

A third-party public mirror is documented at
[LemeBase/retail-forecasting-hackathon](https://huggingface.co/datasets/LemeBase/retail-forecasting-hackathon),
configuration `vn2`. Its dataset card attributes the data to Vandeput's
original Zenodo record and states CC BY 4.0 for the data. It lists 13 Parquet
files with 599 rows each and weekly dates from 2021-04-12 through 2024-06-03.

The mirror's file inventory and column renaming are not used by the official
CSV replay. No mirror file has been independently downloaded and hashed here,
and no file-level equivalence or schema/value parity with the organizer ZIP is
claimed. The mirror remains a separate acquisition lead, not a substitute for
the pinned original archive.

## Verified replay result

The 2026-11-30 source workflow replay reproduced the organizer's published reference exactly:

| Metric | Official seasonal 13-week policy | Unseasonalized 13-week baseline |
|---|---:|---:|
| Setup cost, Weeks 1–2 | €913.8 | €913.8 |
| Scored cost, Weeks 3–8 | €4,334.0 | €4,174.4 |
| Total challenge cost | €5,247.8 | €5,088.2 |
| Lost-sales units, Weeks 3–8 | 1,078 | 1,519 |
| Holding cost, Weeks 3–8 | €3,256.0 | €2,655.4 |
| Shortage cost, Weeks 3–8 | €1,078.0 | €1,519.0 |
| Orders placed, Weeks 1–6 | 11,379 | 10,792 |
| Ending inventory, Week 8 | 2,962 | 2,816 |

The scored-period demand implied by the simulator is 10,516 units for both
policies (served sales plus lost sales). The corresponding simulated unit fill
rates are 89.75% for the official policy and 85.56% for the unseasonalized
baseline. The baseline's challenge cost is €159.6 lower, but it loses 441 more
units of demand. Its lower score comes from €600.6 less holding cost, not from
better service. This is a cost/service tradeoff under the organizer's weights;
it is not evidence that the baseline is operationally preferable without an
explicit service-level constraint.

Artifact run:
https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/46473935045

The artifact contains the full per-member provenance manifest and policy
metrics. It contains no raw CSV files or generated order files.

## Evidence boundary

This is a supplementary **weekly inventory-policy stress test** for Issue #75.
It evaluates policies under the challenge's historical weekly demand/availability
sequence and stated simulator assumptions. It cannot establish supplier
lead-time distributions, purchase-order service performance, actual receipt
quantities, universal retail cost weights, or generalized replenishment
economics. It cannot satisfy #75's observed receipt/lead-time acceptance gate
or #120's independent observed-inventory provenance requirement.

No global calibration correction is enabled from this benchmark.
