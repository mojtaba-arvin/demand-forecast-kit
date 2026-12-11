# Project roadmap and evidence-gated execution plan

**Status date:** 2026-12-11  
**Status baseline:** `main` at `2cedd266a86c39b704f3cc6497811298553fd204` (PR #290 merge commit; baseline for this refresh).  
**Roadmap refresh:** Issue #291; documentation-only.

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
| Bootstrap adoption and manifest verification | Partially verified; composite update queued | #274's read-only verifier and source-aware audit are merged. The live Gateway GH-021 catalog now pins Bootstrap `0.1.0-dev.9` at immutable source `920bc03e92feb555c362bfd939f6cfa516058708`. A fresh read-only composite Preview is queued as Gateway Issue #2560 (`demand-forecast-kit-bootstrap-preview-20261211-01`); no target write or replacement PR is claimed until its terminal result is inspected. The old PR #282 remains superseded. |

## Ordered execution plan

### P0 — finish repository-owned correctness and adoption work

1. **Bootstrap adoption reconciliation (#274, #277, #281).**
   - Use the current Gateway-approved Bootstrap dev9 source SHA `920bc03e92feb555c362bfd939f6cfa516058708`; the read-only GH-021 composite Preview is queued as Gateway Issue #2560. Inspect its child result, plan digest, exact destination base SHA, changed paths and ownership decisions before any Apply.
   - Apply only that exact Preview through Gateway to create a replacement PR.
   - Require exact-head CI and preserve repository-owned/owner-managed paths.
   - Dispatch the read-only verifier and record the exact resulting SHA, source SHA, run ID and audit summary. Do not mark the manifest VERIFIED unless every managed path matches.
   - #277 has zero managed paths and a manifest-only diff; do not merge it.
   - #281 remains a checkpoint for the old source SHA `603c210ad5330e5d8c6e81d7336b3c2f82aeccc4`. The current dev9 source contains the useful managed files from that branch; do not merge its stale blobs or cherry-pick them outside the composite Preview.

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

The live inventory was paginated to completion against `main` `2cedd266a86c39b704f3cc6497811298553fd204`: page 1 returned five non-default refs plus `main`; page 2 was empty. Open PR inventory is complete and contains zero PRs. Current branch-list head SHAs are recorded below. No queued or in-progress workflow run was found for these five branch heads.

| Branch | Exact head SHA | Compare to main | Lifecycle disposition |
| --- | --- | --- | --- |
| `chore/issue-277-template-update-f7e3e6cd1095` | `22480a4d650ffb93f6bdbaa9ab5c82aff2be9ff7` | 1 ahead / 8 behind; only `bootstrap-manifest.json` differs | **Active checkpoint** under open #277. Preview reports zero managed paths; manifest-only change is not a valid adoption. Preserve; do not merge/delete. |
| `chore/issue-281-template-update-603c210ad533` | `4a33e41c769e9b3acf99f46e345adbc0b7413746` | 1 ahead / 5 behind; 12 files differ | **Active checkpoint** under open #281. Bound to superseded source `603c210...`; preserve pending current dev9 composite Preview #2560. Source-owned files must come from the new Preview, not old branch blobs. |
| `feat/issue-123-external-host-acceptance` | `f3616a8333b18dbbe6011f10970a274471038aa4` | 5 ahead / 76 behind; 5 files differ | **Historical**. Main already contains newer authenticated image-lock retrieval, terminal detection, retry/failure handling and current launcher docs. PR #289 was closed as superseded; its only useful missing assertion was carried into PR #290 and merged. Preserve this legacy ref under `AGENTS.md`; do not merge stale docs/tests. |
| `test/issue-123-external-host-acceptance` | `bb0c4f584e0a8580861479c1184854007695fdf0` | 81 ahead / 78 behind; 12 files differ | **Historical**. It contains an older alternative runner/image workflow and dependency set. Main has the newer minimal image, immutable image-size report and more complete launcher. Branch-only lines are tied to the superseded design; no wholesale merge/cherry-pick is safe. Preserve under `AGENTS.md`. |
| `feat/issue-212-extended-policy-contract` | `5f089ae8f6e2ae2feeeccf67a9b34ec617addfe8` | 74 ahead / 90 behind; 21 files differ | **Historical**. Its older `supplier_moq`/`supplier_pack_size` API predates the merged `supplier_constraints` contract and later worker/telemetry changes. PR #223 and subsequent main work supersede the implementation; branch-specific tests use the obsolete contract. Preserve under `AGENTS.md`. |

### Branch policy outcome

- No legacy branch was manually deleted, renamed, force-pushed, or rewritten. The short-lived PR #290 task branch was merged from the exact current-main base; after merge, the complete inventory again contained only the five pre-existing non-default refs.
- Root `AGENTS.md` explicitly requires preserving legacy branches and open PR heads. That target-local instruction takes precedence over cosmetic cleanup.
- The two Bootstrap branches remain active checkpoints because their Issues are open and their transactions are unresolved.
- The three feature/test branches are historical and have no active PR/workflow; they are preserved because the repository policy requires a reviewed migration disposition, not because they are current execution branches.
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
- PR #285: pure branch/PR inventory reconciliation helper and schema.
- PR #286: non-interactive external-acceptance launcher terminal detection.
- PR #267 merge baseline: `ac44052a27b232b51706acb9d395b6afc6aec18b`.

See [Data Enablement Adoption Roadmap](data-enablement-roadmap.md), [Single-host operational SLO contract](operations-slo.md), [Retail dataset selection protocol](benchmarks/retail-dataset-selection.md), and [ERPNext reconciliation validation runbook](erpnext-reconciliation-validation.md) for detailed procedures. Issue acceptance criteria remain authoritative for each execution workstream.
