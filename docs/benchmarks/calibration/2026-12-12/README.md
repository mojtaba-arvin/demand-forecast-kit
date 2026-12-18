# GitHub-hosted Full Profile calibration — 2026-12-12

## Decision and scope

A valid ten-run calibration cohort is available on the immutable benchmark reference tag. This baseline describes the benchmark workload on the recorded GitHub-hosted Linux x64 runner cohort; it is not a production-capacity or SLO claim. The CI performance regression gate remains disabled by default as an explicit policy choice; no second-maintainer review is required. A compatible three-repeat follow-up is recorded below.

## Immutable provenance

- Repository: `mojtaba-arvin/demand-forecast-kit`
- Workflow: `Reproducible performance benchmarks` (`workflow_dispatch`)
- Tag: `benchmark-reference-2026-12-12`
- Source SHA: `5d7606121ea72d739f4c770eacad8b9fec5063da`
- Workload SHA-256: `d140988deb2aaba703b6184188fe324d8398f91cc35409ecbf36b0bd512708e5`
- Seed: `20261124`
- Profile: `full`; ten distinct workflow run IDs and ten distinct execution IDs; all successful, attempt 1.
- Container base: `python:3.13-slim`, digest `sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7`. The canonical baseline's build provenance verifies this digest in every selected workflow job log.

## Screening across all successful runs

Thirty-three successful Full Profile runs were inspected. Their CPU cohorts were: 10 AMD EPYC 7763, 9 Intel Xeon 6975P-C, 5 AMD EPYC 9V45, 5 AMD EPYC 9V74, 3 Intel Xeon Platinum 8573C, and 1 Intel Xeon 6973P-C. Only the EPYC 7763 cohort reached ten compatible independent runs; the other 23 runs remain separate and are not pooled. The manifest records every cohort's run IDs. Two representative out-of-cohort runs (EPYC 9V74 and Xeon 8573C) are recorded as **incompatible**, with CPU mismatch provenance and no performance regression classification.

## Post-calibration follow-ups

Five additional Full Profile runs were dispatched after the initial 33-run screening, all against the immutable tag with the same source SHA, workload fingerprint, seed, and profile. Four are incompatible with the EPYC 7763 cohort; one is a compatible three-repeat follow-up after the reference image and dependency set were pinned. All five are recorded with raw artifact and archive checksums in `follow-up-runs.json`.

- Run `48993554437` landed on Intel Xeon 6975P-C / kernel `7.0.0-1018-aws`. Its Parquet median was 1.4139 s. Together with the nine initial 6975P-C runs, it forms a separate ten-run candidate cohort, but that cohort is not calibrated in this evidence package.
- Run `48993997917` landed on Intel Xeon Platinum 8573C / kernel `7.0.0-1020-azure`. Its Parquet median was 1.4428 s and it remains a separate hardware cohort.
- Run `49062827317` landed on AMD EPYC 9V45 with `filelock` 4.5.2 (baseline: EPYC 7763 / `filelock` 4.5.1); its 1.2941 s Parquet median is incompatible and is not an improvement/regression comparison.
- Run `49124249782` landed on EPYC 7763 and the same base-image/OS/Python/memory cohort, but resolved `filelock` 4.5.3. Its 2.5536 s Parquet median is therefore still incompatible under the exact dependency-cohort rule.
- Compatible run `49126466371` used the pinned base image and all 87 exact baseline dependency versions (including `filelock` 4.5.1), with EPYC 7763, 4 vCPU, identical memory, kernel, Python, source SHA, workload SHA, seed, and tag ref. Its three 10M-row Parquet samples were 2.316499226, 2.286884778, and 2.259405906 s; median 2.286884778 s is 1.8040% below the 2.328898798 s baseline and inside the 10.9139% tolerance.

The compatible follow-up does not erase the +15.555% in-sample observation from the original ten-run cohort; it shows that the observation was not reproduced in a separate, strictly compatible follow-up. GitHub-hosted runner assignment remains non-deterministic and no CPU-specific runner selection is available; compatibility is established from recorded hardware/environment evidence, not assumed from the runner label.

## Compatible environment cohort

- CPU: AMD EPYC 7763 64-Core Processor; 4 CPUs; `x86_64`.
- Host kernel: `7.0.0-1020-azure`.
- Container OS: Debian GNU/Linux 13 (trixie).
- Python: 3.13.18; dependency versions are identical across the cohort.
- Reported memory range: 16,760,315,904–16,760,320,000 bytes; relative variation is approximately 0.0000244%, well inside the 1% policy.
- Ephemeral `RUNNER_NAME` values are retained in raw artifacts and excluded from compatibility equality.

## Baseline and variance

The baseline uses the median of ten independent run-level medians. Within-run dispersion is summarized using median and scaled MAD (1.4826 × MAD). Between-run tolerance is `max(5%, 3 × between-run robust_sigma / median)` per workload.

| Workload | Baseline median | Between-run relative noise | Median within-run relative noise | Calibrated tolerance |
|---|---:|---:|---:|---:|
| `api_forecast_latency` | 0.0058741 s | 2.897% | 5.451% | 8.690% |
| `cli_cold_start` | 0.220927 s | 2.350% | 0.402% | 7.051% |
| `parquet_scan_validation` | 2.3289 s | 3.638% | 1.271% | 10.914% |
| `statistical_series_throughput` | 10.7228 s | 0.555% | 0.102% | 5.000% |
| `streaming_scan_memory` | 2.94546e+09 bytes | 2.023% | 0.000% | 6.068% |

## Files

- `benchmarks/baselines/github-hosted-epyc-7763-2026-12-12.json`: canonical machine-readable baseline. Its workload medians, robust tolerances, and environment fields follow the repository's median/scaled-MAD calibration contract; its additive `build_provenance` block is enriched from the run manifest and independently verified workflow build logs. It is a provenance-enriched baseline artifact, not a byte-for-byte raw CLI output from `bench.calibrate_baseline.py`.
- `calibration-manifest.json`: run/artifact IDs, run URLs, raw artifact checksums, source/workload/environment provenance, base-image digest, and canonical baseline/comparison checksums.
- `cohort-internal-consistency.json`: per-run diagnostic comparison against the cohort median. It is explicitly not an independent regression acceptance sample because these same ten runs formed the baseline.
- `follow-up-runs.json`: five post-calibration Full Profile runs with raw payload and archive hashes; four are explicitly classified as incompatible and one is accepted as a compatible follow-up within the calibrated Parquet tolerance.
- Raw benchmark JSON payloads remain available as GitHub Actions artifacts (90-day retention); their artifact IDs, run URLs, payload SHA-256 values, and downloaded archive SHA-256 values are recorded in `calibration-manifest.json`.
- `SHA256SUMS`: checksums for the canonical baseline and the four companion evidence files (manifest, comparison, follow-up runs, and this README).

## Variance review finding

The internal-cohort diagnostic still identifies one high-side Parquet validation observation: run `48983921674` is **15.555%** above the cohort median, while the robust variance-derived tolerance is **10.914%**. The compatible independent follow-up run `49126466371` measured a Parquet median **1.804% below** the baseline and within tolerance, so the in-sample outlier was not reproduced under the exact EPYC 7763 cohort. The observation remains visible for audit; optional peer feedback is non-blocking. This follow-up is not permission to widen tolerance or automatically enable enforcement.

## Acceptance boundary

This establishes the empirical ten-run baseline and records one compatible follow-up within tolerance. It does not enable enforcement, prove a product performance improvement, characterize a different CPU/kernel/image cohort, or establish production SLOs. A second-maintainer review is not required. Enabling a regression gate is a separate explicit CI policy decision; the default remains disabled. The comparison implementation must normalize GitHub-hosted memory drift up to 1% and ignore only ephemeral runner names while keeping CPU, architecture, OS/kernel, Python, dependencies, workload, seed, and profile strict.