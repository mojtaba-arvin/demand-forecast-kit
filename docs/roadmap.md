# Project roadmap and evidence-gated execution plan

**Status date:** 2026-12-11  
**Status baseline:** `main` at `963ad536f742ed50fc29049bea907b11d2e20697` (PR #295 merge commit; baseline for this refresh).  
**Roadmap refresh:** Issue #296; documentation-only.

This roadmap distinguishes implemented product capability, automated verification, external operational acceptance, and empirical evidence. A merged implementation or passing synthetic CI does not automatically satisfy an external acceptance or business-evidence gate.

## Current milestone status

| Area | Status | Verified boundary and remaining work |
| --- | --- | --- |
| Forecasting and rolling-origin evaluation | Implemented | Probabilistic forecasting adapters, chronological backtesting, metrics, deterministic artifacts, dataset fingerprints, model routing and evaluation contracts are implemented. No universal accuracy claim is made. |
| User-owned data / Self-Data (BYOD) | Core workflow implemented | The existing CSV/Parquet readers, canonical history contract, profiling, diagnostics, fingerprints and run registry are reused. Issue #253 / PR #257 adds configuration-specific qualification with deterministic `qualified`, `partially_qualified`, and `not_qualified` outcomes, reasons and limitations. Users can evaluate authorized local data without uploading raw data. This proves workflow suitability, not forecast quality or inventory evidence. |
| Retail lead-time and replenishment evidence | **NO-GO for independent full-chain claims** | #120 remains open and #75's global correction remains disabled. No candidate currently proves rights-cleared, independent observed sales + on-hand + PO creation + physical receipt + supplier identity + realized lead time with eligible chronological coverage. Mendeley V1 (#175) is supplementary observed-stock evidence only; it does not supply the missing PO/receipt/lead-time chain. |
| Inventory and replenishment policy lifecycle | Implemented, opt-in | Versioned tenant-scoped policies, immutable candidates, evidence validation, explicit compare-and-swap activation/rollback and worker enforcement are implemented. Optimization remains advisory; no automatic candidate promotion. |
| ERPNext connector | Implementation and disposable-server acceptance passed | Connector remains GET-only. PR #267 is merged at this roadmap baseline; its disposable ERPNext/Frappe v16 integration exercises a real REST server, independent MariaDB count manifest, pagination, read-only permissions, permission-filtered fail-closed behavior, edits/cancellations, hard-delete tombstones, stale-event rejection and manual-inventory preservation. Issue #73 remains open only for owner-controlled live acceptance using a dedicated read-only identity, independently verified five-resource manifest and a recorded two-pass reconciliation. Synthetic disposable CI is not that live-site evidence. |
| Model lifecycle and artifact persistence | Implemented with explicit activation | Content-addressed model artifacts, exact-version loading through explicitly registered loaders, retraining lifecycle/claim fencing and explicit activation/rollback are implemented. Artifacts remain opaque; no arbitrary deserialization or dynamic plugin import is implied. |
| Single-host operations and SLO measurement | Instrumentation implemented; external acceptance pending | #205 has a bounded single-host workload contract, GET-only load/soak probe, Linux host telemetry, scheduler/worker freshness and lateness, and read-only SQLite health/transaction diagnostics. Candidate objectives are not approved SLOs. Still required: 5-minute smoke, 1-hour steady-state, 24-hour soak and controlled failure/saturation drills on a documented native Linux x64 host. No production capacity claim is approved. |
| Performance regression calibration | Harness implemented; reference calibration pending | #31's benchmark harness, containerized runner and calibration tooling are on main. #123 adds the one-shot Docker runner orchestration and immutable evidence path. No dedicated `demand-forecast-reference` physical host or ten qualifying independent same-SHA Full Profile runs has been verified. Keep regression enforcement disabled. |
| Backup and recovery | Local implementation complete; clean-host acceptance pending | Local Restic/SQLite backup and restore, systemd configuration and CI round-trip checks are implemented. #122 still requires a genuine off-host backup and independent clean-host restore with post-restore checks. |
| Backup failure observability | Deferred by accepted decision | #229 is deferred under `docs/decisions/2026-12-09-validation-workstreams.md`. Do not add backup alerts, schedules, object-storage integration or upstream ERPNext changes until deployment requirements, RPO/RTO and operational ownership are defined. |
| Bootstrap adoption and manifest verification | <strong>Verified for the pinned source</strong> | Gateway GH-021 applied the approved Bootstrap `0.1.0-dev.9` source `920bc03e92feb555c362bfd939f6cfa516058708` through PR #294, merged at `e638e9110e645cd98696f7a56b2d4b1f3241e215`. Read-only verifier run [#48785974047](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/48785974047) audited that exact target SHA: 53/53 Bootstrap-managed paths MATCH; 21 repository/owner/external-managed paths remain intentionally UNMANAGED; 74 total; zero drift, unreadable paths, or failures. PR #295 recorded the audit in the manifest and merged at the current baseline. No composite Preview or adoption PR remains queued. |

## Ordered execution plan

### P0 — finish repository-owned correctness and adoption work

1. **Bootstrap adoption reconciliation (#274, #277, #281) — completed for the approved source.**
   - Gateway GH-021 applied Bootstrap `0.1.0-dev.9` at immutable source SHA `920bc03e92feb555c362bfd939f6cfa516058708` through PR #294, merged at `e638e9110e645cd98696f7a56b2d4b1f3241e215`.
   - Read-only verifier run [#48785974047](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/48785974047) confirmed 53/53 managed paths MATCH, 21 repository/owner/external-managed paths UNMANAGED, 74 total, and zero drift/unreadable/failures.
   - PR #295 recorded the exact audit evidence in `bootstrap-manifest.json` and merged at `963ad536f742ed50fc29049bea907b11d2e20697`. The unmanaged paths are ownership boundaries, not drift; do not overwrite them or relabel them as managed.
   - Issues #274, #277, and #281 are closed. No Preview, Apply, or replacement adoption PR remains pending.

2. **Keep the local Self-Data workflow usable (#253/#255/#256).**
   - Preserve the existing readers and capability-specific qualification; do not introduce a second importer or mandatory central catalog.
   - Verify onboarding with synthetic fixtures and documentation only. Raw user data and credentials stay local.
   - Do not make independent retail data availability a prerequisite for ordinary user-owned forecasting/backtesting.

3. **Maintain branch lifecycle evidence.**
   - Reconcile complete branch and PR inventories, direct-ref SHAs and active workflow state before each merge/cleanup decision.
   - Preserve legacy refs as required by `AGENTS.md`; no cosmetic deletion, force-push, history rewrite or protected-branch bypass.

### P1 — external evidence and operational acceptance

1. **Independent retail evidence (#120 → #75).**
   - Continue original-source and rights-holder qualification for the Shanghai, MIT CTL, Rekik grocery and Febelco leads (#172, #181, #182, #226).
   - Require written access/usage terms, source ownership, row-level schema, stable SKU/location/supplier/PO identity, observed stock snapshots, PO issue events, physical receipt timestamps/quantities, realized supplier lead time and eligible chronology.
   - Treat Febelco as a procurement/lead-time supplement only unless a justified transferability analysis establishes more. Do not combine unrelated datasets as if their keys or operational events were joined.
   - Record denials/unavailability as lead-specific outcomes. No external inquiry is sent without an approved outbound channel and owner authorization.
   - Keep #120 open and global correction disabled until every acceptance criterion is evidenced.

2. **Live ERPNext acceptance (#73).**
   - Obtain owner-issued credentials for a dedicated read-only Integration User through a protected channel; do not request or expose secrets in GitHub.
   - Obtain the independent five-DocType expected-count manifest and owner confirmation of synthetic fixture state.
   - Execute the documented live two-pass reconciliation in a quiet source window; retain only a redacted report. No ERPNext writes are permitted.
   - Disposable ERPNext v16 CI is already green; do not repeat it as a substitute for live owner-controlled evidence.

3. **Single-host SLO/capacity acceptance (#205).**
   - Use a documented native Linux x64 host and the exact declared workload: one tenant, 10,000 active series, 14-day horizon, 15-minute refresh, eight concurrent API requests, one API + one worker.
   - Capture the 5-minute, 1-hour and 24-hour artifacts, exact source/image identity, host inventory, API percentiles/error rate, worker freshness, scheduler lateness, CPU/memory/disk and SQLite diagnostics.
   - Exercise API/worker restart, dependency outage, SQLite busy/locked, disk-full and saturation on disposable state; verify durable job idempotency/recovery.
   - Approve only the safe envelope actually measured. Candidate objectives remain unenforced.

4. **Dedicated performance calibration (#123 → #31).**
   - Provision/verify the dedicated Linux x64 runner with the required label and stable hardware identity.
   - Freeze one immutable source SHA/tag; dispatch ten distinct manual Full Profile runs on that runner.
   - Require ten unique successful run IDs and complete artifacts with matching environment/workload provenance; calibrate and independently review per-workload variance.
   - Do not count GitHub-hosted CI, Bencher shared probes, retries or repeated samples within one workflow as the ten-run batch. Keep enforcement disabled until review.

5. **Off-host recovery (#122).**
   - Use a disposable Linux host, protected off-host Restic credentials and an independent clean restore target.
   - Verify an actual uploaded snapshot, `restic check`, timer operation, SQLite integrity, API/worker readiness, tenant isolation and scheduler recovery.
   - Keep credentials and customer data out of repository files, logs, Issues and public artifacts.

### Deferred / evidence-only work

- **#229 backup observability:** deferred until the accepted deployment requirement/RPO/RTO/ownership decision changes.
- **#172/#181/#182/#226 data-access inquiries:** drafted routes are not sent inquiries and do not establish permission or data access.
- **#175 Mendeley V1:** completed qualification; supplementary observed-stock candidate only, not independent full-chain evidence.
- **#258 artifact-publication duplicate:** closed as duplicate after its full scope was already merged in PR #259.

## Branch-lifecycle snapshot — 2026-12-11

The live branch inventory was paginated to completion against `main` `963ad536f742ed50fc29049bea907b11d2e20697`: page 1 returned three non-default refs plus `main`; page 2 was empty. The open-PR inventory contains zero PRs. Exact branch heads and comparisons were read independently; all three non-default refs are legacy branches covered by the preservation rule in `AGENTS.md`.

| Branch | Exact head SHA | Compare to main | Associated PR / Issue | Lifecycle disposition |
| --- | --- | --- | --- | --- |
| `feat/issue-123-external-host-acceptance` | `f3616a8333b18dbbe6011f10970a274471038aa4` | 5 ahead / 79 behind; 5 files differ | PR #289 closed without merge; Issue #123 remains open for physical-host acceptance | **Historical / PRESERVE.** The PR was superseded and the current `main` contains the accepted launcher hardening assertion via PR #290. No current workflow depends on this ref. Do not merge stale docs/tests or delete the legacy ref. |
| `test/issue-123-external-host-acceptance` | `bb0c4f584e0a8580861479c1184854007695fdf0` | 81 ahead / 81 behind; 12 files differ | PR #241 closed without merge; Issue #123 remains open for physical-host acceptance | **Historical / PRESERVE.** This is the superseded runner/image architecture. Its PR was not merged; the current implementation on `main` is the newer minimal image and external launcher. Do not wholesale merge or cherry-pick the obsolete stack. |
| `feat/issue-212-extended-policy-contract` | `5f089ae8f6e2ae2feeeccf67a9b34ec617addfe8` | 74 ahead / 93 behind; 21 files differ | Issue #212 closed by merged PR #223, whose head was a different branch | **Historical / PRESERVE.** The remaining branch uses the obsolete supplier MOQ/pack-size API and predates the merged `supplier_constraints` contract and later worker/telemetry changes. Do not merge or cherry-pick it. |

### Branch policy outcome

- No non-default branch is eligible for merge: there are no open PRs, and the remaining divergent work is superseded or tied to already-closed work records.
- No branch is eligible for deletion. Root `AGENTS.md` explicitly requires preserving legacy branches and open PR heads; this stronger target-local rule overrides cosmetic cleanup. The closed PR heads #241 and #289 remain preserved as legacy refs.
- All branch-head workflow runs observed for the two Issue #123 branches are terminal (latest observed on 2026-12-05); no active run was found for the Issue #212 branch. No protected default branch was modified.
- Any future port must be a focused, current-main implementation with a real Issue, canonical branch name, targeted tests and exact-head CI. Do not merge a divergent aggregate branch wholesale.

## Non-negotiable evidence and correctness boundaries

1. Never sum marginal daily forecast quantiles to create cumulative lead-time demand quantiles.
2. Do not tune calibration parameters on the same chronological holdout used to report performance.
3. Sales-only, synthetic, simulated or scenario-lead-time data cannot establish observed inventory, physical receipts, realized supplier lead time or replenishment economics.
4. A successful trainer, lower validation error or optimizer score never activates a model/policy automatically; explicit versioned activation and rollback remain separate.
5. ERPNext integration remains GET-only. Synthetic CI fixture mutations occur only inside the disposable test environment.
6. Model artifacts are opaque bytes; no unreviewed pickle/unserialization or arbitrary dynamic imports.
7. SQLite registries and operational stores are single-host components, not distributed coordination. No multi-host/HA claim.
8. CI, synthetic fixtures and short smoke runs are not production SLO, physical capacity, independent retailer replication, or business-impact evidence.
9. Keep raw retailer/customer data and credentials out of Git, GitHub Issues/PRs, CI artifacts and public reports.
10. Never bypass required checks, rewrite shared history, force-push, or write directly to protected `main`.

## Recent verified delivery on main

- PR #257: capability-scoped Self-Data/backtest history qualification.
- PR #259: atomic evaluation artifact publication with unique temporary files and concurrent-writer regression coverage; closes duplicate Issue #258.
- PR #267: real disposable ERPNext v16 lifecycle/permission-filtered reconciliation integration.
- PR #290: assert the external acceptance runner's ten-run contract; exact-head CI passed and the PR was squash-merged as `2cedd266a86c39b704f3cc6497811298553fd204`. This is test hardening only, not physical-host calibration.
- PR #294: apply the Gateway-approved Bootstrap `0.1.0-dev.9` baseline; merged as `e638e9110e645cd98696f7a56b2d4b1f3241e215`.
- PR #295: record the 53/53 managed-path audit result in `bootstrap-manifest.json`; merged as `963ad536f742ed50fc29049bea907b11d2e20697`.
- PR #285: pure branch/PR inventory reconciliation helper and schema.
- PR #286: non-interactive external-acceptance launcher terminal detection.
- PR #267 merge baseline: `ac44052a27b232b51706acb9d395b6afc6aec18b`.

See [Data Enablement Adoption Roadmap](data-enablement-roadmap.md), [Single-host operational SLO contract](operations-slo.md), [Retail dataset selection protocol](benchmarks/retail-dataset-selection.md), and [ERPNext reconciliation validation runbook](erpnext-reconciliation-validation.md) for detailed procedures. Issue acceptance criteria remain authoritative for each execution workstream.
