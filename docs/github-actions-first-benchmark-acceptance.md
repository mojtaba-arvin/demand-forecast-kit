# Decision: GitHub Actions-first benchmark acceptance

The accepted architecture decision is recorded in [ADR 0010](adr/0010-github-actions-first-class-benchmark-acceptance.md).

- **Status:** Accepted
- **Date:** 2026-12-12

## Context

The previous benchmark and operations contracts treated a dedicated external Linux x86_64 host as a prerequisite for ten-run Full Profile calibration and operational test acceptance. That requirement blocked progress despite the repository already using GitHub-hosted Linux x64 Actions runners.

A separate host is not inherently more scientifically valid for a software benchmark. It is useful when a claim specifically concerns a named deployment's hardware, storage, network, kernel, or hosting configuration. It is not a general prerequisite for repeatable code-level performance evidence.

GitHub-hosted runners are ephemeral and can vary in hardware or image. This is a measurement limitation to record and control, not a reason to prohibit the platform. The benchmark records source SHA, workload fingerprint, seed, runner OS/architecture, CPU/memory, OS image/kernel, Python/dependencies, workflow run ID, attempt, and execution ID.

## Decision

1. GitHub-hosted Actions `ubuntu-24.04` Linux x64 is the default and accepted environment for code-level benchmarks, smoke/full profiles, repeated baseline calibration, CI performance checks, load tests, and disposable failure/recovery drills.
   The workflow host is GitHub-hosted `ubuntu-24.04`; the measured workload runs in the isolated Docker image built from `bench/reference.Dockerfile` (Python 3.13 slim / Debian 13). Artifacts capture the container OS release and host kernel. Pin the `python:3.13-slim` base-image digest in the Dockerfile and record it in the calibration manifest; require the same digest within a cohort.
2. A dedicated self-hosted or external host is not required for code-level benchmark or repository-owned test acceptance.
3. A calibrated Full Profile baseline requires at least ten successful, distinct manually dispatched workflow run IDs using the same source revision, workload fingerprint, seed, workflow/ref, and compatible runner environment. Retries and repetitions within a run do not count as independent samples.
4. Freeze the reference container environment. `bench/reference.Dockerfile` pins the base-image digest and installs the complete dependency set recorded by the canonical cohort from `bench/reference-constraints.txt`; do not resolve floating transitive dependencies for a reference run. Update the constraints only when intentionally creating a new baseline cohort.
5. A `workflow_dispatch` may specify `source_ref` as a full `refs/heads/...` or `refs/tags/...` name. The workflow checks out that exact benchmark source while using the current workflow-owned Dockerfile and constraints. The artifact's `source_revision` and `execution.ref` identify the selected source ref, not the workflow-control revision. This allows historical immutable tags to be measured with the current pinned reference environment.
6. Preserve raw runner identity and provenance. Require exact CPU model, CPU count, architecture, OS image/kernel, Python and dependency versions. For GitHub-hosted runners, treat reported `memory_bytes` as compatible only when it differs by at most 1% relative to the reference artifact; larger differences form separate cohorts. Keep ephemeral `RUNNER_NAME` in raw artifacts for audit but exclude it from equality checks; it is not a stable host identifier.
7. Do not pool incompatible hardware/image cohorts. Reject or separate mismatched samples, report between-run dispersion, and set per-workload tolerances from observed variance.
8. Measurement does not automatically enable a regression gate. Review and commit the ten-run baseline first; enforce only on a compatible environment. Incompatible environments are incomparable, not regressions.
9. GitHub-hosted results characterize the tested hosted runner/workload. They do not prove capacity or SLOs for a different production deployment. Measure on the target environment only when making a claim about that specific deployment.
10. A 24-hour soak is optional operational evidence, not a code benchmark prerequisite. Do not stitch unrelated short runs together and claim a continuous soak.
11. Failure injection is limited to disposable environments. Live ERPNext/Railway validation remains separately owner-authorized and read-only.

## Consequences

- Issues #123 and #31 use GitHub-hosted Linux x64 Full Profile runs; external-host acceptance is no longer a blocker.
- Issue #205 uses Actions for bounded load tests and disposable failure/recovery drills. A 24-hour soak and deployment-specific capacity statement are optional and separately scoped.
- Issue #73 remains optional owner-controlled live-site validation, not a code or release blocker.
- Legacy external-host launcher/image documentation is retained for traceability, not as the default acceptance path.
- The performance regression gate remains disabled by default. A second-maintainer review is not an acceptance prerequisite; enabling enforcement requires an explicit CI policy decision after the baseline and compatible follow-up evidence are present.

## Reconsideration

Revisit only when a concrete acceptance claim cannot be tested on GitHub-hosted Actions. "Independent host" alone is insufficient. The proposal must name the property being measured, explain why Actions cannot measure it, and identify the smallest safe environment required.


## Calibrated GitHub-hosted cohort evidence — 2026-12-12

Thirty-three successful Full Profile runs were screened across six CPU cohorts. The ten-run AMD EPYC 7763 cohort is the only observed cohort with ten compatible independent runs. Its source SHA, workload fingerprint, seed, workflow/ref, CPU model/count, architecture, kernel/OS, Python and dependencies match; reported memory varies by approximately 0.0000244%, within the 1% compatibility policy. The ten runs share base-image digest `sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7`.

The companion evidence is in [the 2026-12-12 calibration package](benchmarks/calibration/2026-12-12/README.md); the canonical baseline is stored under `benchmarks/baselines/`:

- The canonical baseline at `benchmarks/baselines/github-hosted-epyc-7763-2026-12-12.json` was merged in PR #323. It contains per-workload medians, within-run and between-run dispersion, calibrated tolerances, and build provenance for all ten selected workflow jobs.
- `calibration-manifest.json` records all ten workflow/artifact IDs, run URLs, payload/archive SHA-256 values, source/workload/environment identity, the base-image digest, and the complete 33-run CPU-cohort inventory.
- `cohort-internal-consistency.json` records the ten constituent run values and two out-of-cohort examples explicitly marked incompatible; incompatible hardware is not a regression.
- `SHA256SUMS` binds the four evidence files.

The internal cohort diagnostic identifies one high-side Parquet validation observation: run `48983921674` is 15.555% above the cohort median while the robust variance-derived tolerance is 10.914%. It is a constituent calibration sample, not an independent regression result. Do not widen the tolerance to hide it. Keep regression enforcement disabled by default. The compatible follow-up is now recorded; optional peer feedback is non-blocking and does not gate acceptance.
