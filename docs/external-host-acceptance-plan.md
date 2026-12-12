# Archived: external-host acceptance plan

> **Status: superseded on 2026-12-12.** This document is retained only as historical design context. Its external-host requirement is not an active acceptance contract and must not be used to block benchmark, code, or repository-owned test completion.

The current binding decision is [GitHub Actions-first benchmark acceptance](github-actions-first-benchmark-acceptance.md):

- GitHub-hosted Actions `ubuntu-24.04` Linux x64 is the default accepted environment for code-level benchmarks, ten-run Full Profile calibration, load tests, and disposable failure/recovery drills.
- Ten-run calibration uses ten distinct successful manually dispatched workflow run IDs with matching source/workload/seed and compatible hardware/image/runtime provenance.
- A dedicated self-hosted or external host is not required for these code-level acceptance claims.
- The 24-hour soak is optional, not a prerequisite for code-level benchmark acceptance.
- A separate target host is used only when the explicit claim concerns that deployment's hardware, storage, network, kernel, or hosting configuration.

The legacy immutable image and pull-only launcher remain documented in [benchmark execution environments](benchmark-reference-runner.md) for traceability and optional use. They do not define the current default acceptance path.

Issues #123 and #31 track GitHub-hosted Full Profile calibration; #205 tracks bounded Actions load and disposable failure/recovery drills; #73 remains optional owner-authorized live ERPNext/Railway validation. See those Issues for current acceptance criteria.

Do not reintroduce a dedicated-host prerequisite unless a concrete acceptance claim cannot be tested on GitHub-hosted Actions and the reason is recorded in a new decision.
