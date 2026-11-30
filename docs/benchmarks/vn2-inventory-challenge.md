# VN2 inventory challenge: source and evaluation protocol

**Related issue:** [#132](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/132)
**Source:** [VN2 Inventory Planning Challenge](https://supchains.com/vn2-inventory-competition/)
**Citation:** Vandeput, N. (2025), *VN2 Inventory Planning Challenge*.
**Data DOI:** [10.5281/zenodo.23265416](https://doi.org/10.5281/zenodo.23265416)
**Assessment date:** 2026-11-30

## What the source actually contains

The organizer describes an anonymous retailer with 297 products across 67 stores
(599 store-product combinations). The historical weekly sales series spans 157
weeks, April 2021–April 2024. This must not be confused with the challenge
simulation horizon: the downloadable package also contains Week 0 source
files, weekly updates for Weeks 1–8, and a six-decision competition replay.

The published package inventory is:

- `Week 0 - Sales.csv`: weekly units sold over the 157-week history.
- `Week 0 - In Stock.csv`: weekly end-of-week stock flags.
- `Week 0 - Master.csv`: product/store hierarchy.
- `Week 0 - Initial State.csv`: stock and orders already in transit before Week 1.
- `Week 1 to 8 - Sales.csv`: one new week of sales per competition round.
- `vn2_play.py`, `vn2_simulate.py`, `vn2_benchmark.py`: official replay,
  simulator and baseline implementation.

The organizer explicitly warns that some historical stock flags may be wrong.
The data is described as real retail data, but the retailer is anonymous.

## Public Parquet mirror — acquisition lead, not yet verified

A third-party public mirror is documented at
[LemeBase/retail-forecasting-hackathon](https://huggingface.co/datasets/LemeBase/retail-forecasting-hackathon),
configuration `vn2`. Its dataset card attributes the data to Vandeput's
original Zenodo record (DOI 10.5281/zenodo.23265416), states CC BY 4.0 for
the data, and lists 13 Parquet files: Week 0 Initial State, Sales, In Stock,
Master, Submission Template, and weekly Sales for Weeks 1–8. Each listed file
has 599 rows. The card reports weekly dates from 2021-04-12 through
2024-06-03, with Week 0 dated 2024-04-08.

The mirror's published file inventory gives the following exact filenames
and shapes (each has 599 rows):

| Parquet file | Columns |
|---|---:|
| `Week_0_-2024-04-08-_Initial_State.parquet` | 12 |
| `Week_0_-2024-04-08-_Sales.parquet` | 159 |
| `Week_0_-_In_Stock.parquet` | 167 |
| `Week_0_-_Master.parquet` | 8 |
| `Week_0_-_Submission_Template.parquet` | 3 |
| `Week_1_-2024-04-15-_Sales.parquet` | 160 |
| `Week_2_-2024-04-22-_Sales.parquet` | 161 |
| `Week_3_-2024-04-29-_Sales.parquet` | 162 |
| `Week_4_-2024-05-06-_Sales.parquet` | 163 |
| `Week_5_-2024-05-13-_Sales.parquet` | 164 |
| `Week_6_-2024-05-20-_Sales.parquet` | 165 |
| `Week_7_-2024-05-27-_Sales.parquet` | 166 |
| `Week_8_-2024-06-03-_Sales.parquet` | 167 |

These are **dataset-card-advertised** row/column counts, not counts
independently recomputed in this repository. The varying sales column counts
are consistent with one additional weekly field per competition round; they
must not be treated as proof of schema equivalence to the original CSVs
without comparing the original files and simulator.

The mirror states that its source CSVs were converted 1:1 to Parquet, with
numbers and dates unchanged. This provides a practical alternative acquisition
route when the organizer ZIP cannot be fetched, but it is not the original
Zenodo artifact. Before using it for a reproducible result:

1. Pin an immutable Hugging Face dataset commit (do not use the moving
   `main` reference).
2. Download each required file outside Git and record its byte size and
   independently computed SHA-256.
3. Compare every Parquet schema, row count, key ordering, date and numeric
   value against the original source metadata and official simulator
   expectations. Record the mirror's column/file renaming and any divergence.
4. Retain the mirror's attribution and conversion disclosure alongside the
   original Vandeput/SupChains citation.

As of this assessment, no mirror file has been downloaded or hashed here, and
no file-level equivalence or simulator replay has been established. The mirror
is an acquisition lead, not evidence that the benchmark has been reproduced.

## Challenge assumptions — not observed supplier performance

The competition assumes that each weekly order arrives after two weeks and
that the supplier has no capacity limit. Missed sales are lost. These are
challenge rules, not measured supplier-specific realized lead times or a
general replenishment contract.

The competition score is also challenge-specific: weeks 3–8 only, with
€0.20 per unit left at week end, €1.00 per lost sale, and no charge for goods
in transit. Weeks 1–2 are unscored because participant orders cannot affect
them. Do not present these weights as observed retailer costs or generally
valid economics.

## Reproducible validation protocol

Before implementing or reporting a benchmark:

1. Acquire the original archive from the organizer's download link. Keep it
   outside Git and CI logs; retain the exact source URL, retrieval timestamp,
   archive byte size, SHA-256, and file inventory in the report.
2. Record the original licence/attribution metadata. Cite the organizer's
   challenge and the Zenodo DOI. Do not redistribute raw files unless the
   applicable licence explicitly permits it.
3. Validate the 599 store-product key set, 297 products, 67 stores, and 157
   weekly history columns/periods against the original README and source files.
   Record any deviations; do not silently repair them.
4. Inspect the exact meaning, missingness and chronology of each stock flag,
   sales column, initial on-hand quantity and in-transit order. Preserve
   uncertainty in the published stock flags; do not claim perfect inventory
   ground truth.
5. Reproduce the official simulator and benchmark first, including its
   two-week arrival assumption, six order decisions, lost-sales rule and
   weeks 3–8 scoring. Use official outputs as a compatibility oracle.
6. Compare alternative policies on identical realized weekly demand, stock
   flags and initial state. Report challenge-score components separately
   (ending units, lost units, and challenge cost) and include sensitivity
   analyses for uncertain stock flags and the assumed arrival delay.
7. Keep the 157-week history, Week 0 initial-state files, and future challenge
   rounds separated exactly as information available at each decision point.
   Prohibit use of a future sales/stock file when generating an earlier order.
8. Add deterministic tests for inventory balance, receipts in transit,
   lost-sales accounting, score window, and information availability.

## Evidence boundary

This is a supplementary **inventory-policy stress test**, not a substitute for
Issue #75's independent retail replication or observed supplier lead-time gate.
It can evaluate policies under the challenge's historical demand/availability
sequence and stated simulator assumptions. It cannot establish supplier
lead-time distributions, purchase-order service performance, universal retail
cost weights, or generalized replenishment economics.

No benchmark implementation, archive checksum, test result or empirical
policy comparison is claimed by this protocol document. Issue #132 remains
open until the original archive is acquired, its semantics are inspected, and
the deterministic evaluation is implemented and independently reproduced.
