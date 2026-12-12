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
   The workflow host is GitHub-hosted `ubuntu-24.04`; the measured workload runs in the isolated Docker image built from `bench/reference.Dockerfile` (Python 3.13 slim / Debian 13). Artifacts capture the container OS release and host kernel. Record the `python:3.13-slim` base-image digest from each run's Docker build log in the calibration manifest and require a common digest within a cohort.
2. A dedicated self-hosted or external host is not required for code-level benchmark or repository-owned test acceptance.
3. A calibrated Full Profile baseline requires at least ten successful, distinct manually dispatched workflow run IDs using the same source revision, workload fingerprint, seed, workflow/ref, and compatible runner environment. Retries and repetitions within a run do not count as independent samples.
4. Preserve raw runner identity and provenance. Require exact CPU model, CPU count, architecture, OS image/kernel, Python and dependency versions. For GitHub-hosted runners, treat reported `memory_bytes` as compatible only when it differs by at most 1% relative to the reference artifact; larger differences form separate cohorts. Keep ephemeral `RUNNER_NAME` in raw artifacts for audit but exclude it from equality checks; it is not a stable host identifier.
5. Do not pool incompatible hardware/image cohorts. Reject or separate mismatched samples, report between-run dispersion, and set per-workload tolerances from observed variance.
6. Measurement does not automatically enable a regression gate. Review and commit the ten-run baseline first; enforce only on a compatible environment. Incompatible environments are incomparable, not regressions.
7. GitHub-hosted results characterize the tested hosted runner/workload. They do not prove capacity or SLOs for a different production deployment. Measure on the target environment only when making a claim about that specific deployment.
8. A 24-hour soak is optional operational evidence, not a code benchmark prerequisite. Do not stitch unrelated short runs together and claim a continuous soak.
9. Failure injection is limited to disposable environments. Live ERPNext/Railway validation remains separately owner-authorized and read-only.

## Consequences

- Issues #123 and #31 use GitHub-hosted Linux x64 Full Profile runs; external-host acceptance is no longer a blocker.
- Issue #205 uses Actions for bounded load tests and disposable failure/recovery drills. A 24-hour soak and deployment-specific capacity statement are optional and separately scoped.
- Issue #73 remains optional owner-controlled live-site validation, not a code or release blocker.
- Legacy external-host launcher/image documentation is retained for traceability, not as the default acceptance path.
- The performance regression gate remains disabled until a valid ten-run baseline is reviewed and committed.

## Reconsideration

Revisit only when a concrete acceptance claim cannot be tested on GitHub-hosted Actions. "Independent host" alone is insufficient. The proposal must name the property being measured, explain why Actions cannot measure it, and identify the smallest safe environment required.
