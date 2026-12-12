# Benchmarking protocol

The accepted execution policy is recorded in [GitHub Actions-first benchmark acceptance](github-actions-first-benchmark-acceptance.md).

## Required report metadata

Every benchmark report must identify:

- dataset name, creator, source URL, DOI, license, and source-file SHA-256;
- preprocessing rules and canonical frequency;
- selected series and cohort assignment policy;
- initial training window, horizon, origin step, and any purged windows;
- model identifiers and versions, quantile levels, and random seeds;
- per-series and macro metrics, including undefined/skipped evaluations.

## Evaluation rules

1. Use chronological rolling-origin splits.
2. Fit model selection and calibration only on data available before each
   forecast origin.
3. Compare all candidate models on identical folds.
4. Report per-series outcomes and equal-series macro summaries; report
   volume-weighted summaries separately when useful.
5. Report pinball loss at each quantile, WQL, MASE, interval coverage, and
   interval width.
6. For inventory policies, report holding cost, shortage cost, unit fill rate,
   and cycle service level separately.
7. Keep a later untouched temporal holdout for any fitted adjustment.
8. Treat a benchmark from one retailer or one domain as domain-specific evidence.

## Dataset separation

UCI Online Retail measures gross outbound unit demand after excluding
cancellations and non-positive quantities. UCI Electricity Load Diagrams
measures quarter-hourly energy consumption for 370 clients. The latter is a
useful independent multi-series load benchmark but is not a retail SKU dataset.
Cross-domain results must not be presented as retail replenishment validation.

## Performance baseline calibration

Smoke artifacts validate the benchmark plumbing; they are not calibration evidence. A calibrated baseline requires at least 10 independent **full-profile** artifacts from 10 distinct GitHub Actions workflow run IDs, all from the same source revision, workload fingerprint, seed, compatible GitHub-hosted `ubuntu-24.04` Linux x64 runner image/hardware provenance, workflow, and ref. GitHub-hosted Actions is the default and supported reference environment; a self-hosted runner is not required. Calibration accepts only manually dispatched (`workflow_dispatch`) runs. Re-running or retrying jobs in the same workflow run does not create another independent sample. Each artifact records its per-execution UUID, workflow run ID and attempt, workflow name, event, and ref; the calibrator rejects duplicate/missing run IDs and mixed workflow contexts. The runner metadata is compared exactly for CPU model/count, machine architecture, operating-system image/kernel, Python, and all installed Python dependency versions. For GitHub-hosted runs only, reported `memory_bytes` may vary by at most 1% relative to the reference artifact to accommodate host reservation/rounding; larger differences form separate cohorts. The ephemeral `RUNNER_NAME` is retained in each raw artifact but excluded from equality comparison. Incompatible CPU or OS/kernel/image cohorts must be collected separately. The workload runs in the isolated Docker image built from `bench/reference.Dockerfile` (Python 3.13 slim / Debian 13) on the GitHub-hosted `ubuntu-24.04` host. Record the `python:3.13-slim` base-image digest from each run's Docker build log in the calibration manifest and require one common digest for a cohort.

Each Full Profile artifact retains within-run samples for all five workloads: repeated CLI startup, Parquet validation, and 100K-series throughput timings; each persisted API request latency; and repeated streaming-scan peak RSS from separate child processes. The calibrator summarizes each run's within-run samples using the median and scaled MAD (1.4826 × MAD), then summarizes the ten or more run-level medians separately to estimate between-run noise. It reports both distributions. The regression tolerance is per workload and is the larger of the 5% floor and three between-run robust standard deviations relative to the baseline median. Thus a 5% threshold is retained only when measured between-run noise is at most approximately 1.67%; noisier workloads receive a wider threshold. Within-run dispersion is reported for diagnosis and does not replace independent workflow-run evidence.

The policy is merged. Use the immutable annotated tag `benchmark-reference-2026-12-12`, which points to the exact accepted `main` commit. Dispatch the **Reproducible performance benchmarks** workflow on that tag with profile `full`, the same repeat count (at least 3), and runner class `github-hosted`. The job runs on GitHub-hosted `ubuntu-24.04` Linux x64. Run it at least 10 separate times against that same tag; do not dispatch against a moving branch. Each workflow run is an independent sample; do not count job retries or repetitions within one run as independent runs. Multiple repetitions inside one workflow run do not count as independent artifacts. Artifacts are retained for 90 days.

Inspect manually dispatched runs by the immutable tag's commit SHA; do not filter on the historical `integration/parallel-workstreams` branch, which is no longer the current target:

```bash
TAG_OBJECT_SHA="$(gh api repos/mojtaba-arvin/demand-forecast-kit/git/ref/tags/benchmark-reference-2026-12-12 --jq .object.sha)"
TAG_SHA="$(gh api "repos/mojtaba-arvin/demand-forecast-kit/git/tags/$TAG_OBJECT_SHA" --jq .object.sha)"
gh run list \
  --repo mojtaba-arvin/demand-forecast-kit \
  --workflow performance-benchmarks.yml \
  --event workflow_dispatch \
  --limit 100 \
  --json databaseId,headSha,headBranch,event,status,conclusion \
  | jq --arg sha "$TAG_SHA" '.[] | select(.headSha == $sha) | [.databaseId, .headSha, .headBranch, .event, .status, .conclusion] | @tsv'
```

Download the JSON artifact from each of at least ten successful, distinct workflow runs into one directory, then calibrate:

```bash
python -m bench.calibrate_baseline artifacts/run-*.json \
  --minimum-runs 10 \
  --minimum-tolerance 0.05 \
  --sigma-multiplier 3 \
  --output artifacts/calibrated-baseline.json
```

Inspect the within-run and between-run samples, runner provenance, and per-workload tolerances in the generated baseline before considering enforcement. Missing GitHub-hosted runner class or required environment metadata must fail calibration closed.

Compare a new compatible full-profile artifact with the calibrated baseline:

```bash
python -m bench.compare_baselines artifacts/current.json \
  artifacts/calibrated-baseline.json
```

The comparator continues to reject environment, profile, seed, and workload identity mismatches. A comparison may use a newer source revision than the calibrated baseline; both revisions are retained in the comparison report. This workflow does not automatically enable a CI failure gate: Issue #31 remains open until 10 valid GitHub-hosted artifacts are reviewed and the resulting baseline is committed and verified on the same compatible runner class.
