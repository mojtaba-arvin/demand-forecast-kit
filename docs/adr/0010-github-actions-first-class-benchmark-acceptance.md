# ADR 0010: GitHub Actions-first benchmark acceptance

- **Status:** Accepted
- **Date:** 2026-12-12
- **Decision owners:** Repository maintainers
- **Scope:** Code-level benchmarks, benchmark calibration, CI performance evidence, load tests, and disposable failure/recovery tests

## Context

The previous benchmark and operations contracts treated a dedicated external Linux x86_64 host as a prerequisite for ten-run Full Profile calibration and operational test acceptance. That requirement blocked progress even though the repository already runs on GitHub-hosted Linux x64 Actions runners.

A separate host is not inherently more scientifically valid for a software benchmark. It can be useful when the claim is specifically about a named deployment's hardware, storage, network, kernel, or hosting configuration. It is not a general prerequisite for repeatable code-level performance evidence.

GitHub-hosted runners are ephemeral and can exhibit hardware or image variation. This is a measurement limitation to record and control, not a reason to prohibit the platform. The benchmark already captures source SHA, workload fingerprint, seed, runner OS/architecture, CPU model/count, memory, OS image/kernel, Python and dependency versions, workflow run ID, attempt, and execution ID. Calibration can reject incompatible environments and quantify between-run dispersion.

## Decision

1. **GitHub Actions is the default and accepted execution environment.** Use GitHub-hosted `ubuntu-24.04` Linux x64 runners for code-level benchmarks, smoke/full profiles, repeated baseline calibration, CI performance checks, load tests, and disposable failure/recovery drills.
2. **No dedicated self-hosted or external host is required** to satisfy a code-level benchmark or repository-owned test acceptance criterion.
3. **Calibration is based on independent workflow runs.** A calibrated Full Profile baseline requires at least ten successful, distinct manually dispatched workflow run IDs using the same source revision, workload fingerprint, seed, workflow/ref, and compatible runner environment. Repetitions within a run or job retries do not count as independent runs.
4. **Record and compare provenance.** Preserve each run's raw runner identity and environment. Require Linux x64, exact CPU model/count, architecture, OS image/kernel, Python and dependency versions. For GitHub-hosted runners, reported `memory_bytes` may vary by at most 1% relative to the reference artifact to account for host reservation/rounding; larger differences form separate cohorts. The ephemeral GitHub `RUNNER_NAME` is retained for audit but is not itself an equality constraint.
5. **Do not pool incompatible hardware.** CPU model/count, architecture, OS image/kernel, Python, dependencies, workload, seed, and source must match. Memory differences above the 1% compatibility tolerance, or any other environment mismatch, must fail closed or be separated into distinct cohorts. Report variance and use per-workload tolerances justified by observed between-run noise.
6. **Keep enforcement separate from measurement.** Running benchmarks does not automatically enable a regression gate. Review the ten-run baseline, commit its provenance, and only enforce comparisons on a compatible environment. Incompatible environments are reported as incomparable, not as regressions.
7. **Scope deployment claims to the deployment.** A GitHub-hosted runner result characterizes the tested hosted runner/workload. It does not prove capacity, SLOs, storage behavior, or network performance of a different production deployment. Use the actual disposable/target deployment environment only when that deployment-specific claim is the acceptance target.
8. **Long-duration soak is optional operational evidence, not a code benchmark prerequisite.** A 24-hour soak may be run where it answers a real operational question and the environment can sustain it. It must not block code-level benchmark acceptance or be simulated by stitching unrelated short runs together.
9. **Protect production and external integrations.** Failure injection is limited to disposable environments. Live ERPNext/Railway validation remains separately owner-authorized and read-only; it is not required for code-level acceptance.

## Consequences

- Issues #123 and #31 use GitHub-hosted Linux x64 Full Profile runs as their accepted calibration path; external-host acceptance is no longer a blocker.
- Issue #205 uses GitHub Actions for bounded load tests and disposable failure/recovery drills. A 24-hour soak and deployment-specific capacity statement are optional, separately scoped operational work.
- Issue #73 remains an optional owner-controlled live-site validation issue; it is not a code or release blocker.
- Legacy external-host launcher/image documentation is retained for traceability, but is explicitly non-default and not a prerequisite.
- The performance regression gate remains disabled until a valid ten-run baseline is reviewed and committed.

## Reconsideration

Revisit this ADR only if a concrete requirement is identified that cannot be tested or measured on GitHub-hosted Actions and is essential to a named acceptance claim. "Independent host" alone is not sufficient justification; the proposed change must identify the target property, why Actions cannot measure it, and the smallest safe environment needed.
