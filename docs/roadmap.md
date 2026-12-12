# Project roadmap and evidence-gated execution plan

**Status date:** 2026-12-12  
**Status baseline:** `main` at `05f533ed058908ef300c71d1ce770e7e28cbff22` (PR #312 squash-merge commit).  
**Roadmap refresh:** Issue #313; post-PR #312 merge baseline and branch-lifecycle reconciliation, documentation-only.  
**Prior source qualification:** Issue #120 / PR #301 (Dryad) and PR #305 (Mendeley V1); rights, provenance, chronology and evidence boundaries recorded.  
**Branch-lifecycle refresh:** Issue #313; post-PR #312 refs, PR inventory, direct head SHAs, comparisons, and workflow outcomes re-enumerated.

This roadmap distinguishes implemented product capability, automated verification, external operational acceptance, and empirical evidence. A merged implementation or passing synthetic CI does not automatically satisfy an external acceptance or business-evidence gate.

## Current milestone status

| Area | Status | Verified boundary and remaining work |
| --- | --- | --- |
| Forecasting and rolling-origin evaluation | Implemented | Probabilistic forecasting adapters, chronological backtesting, metrics, deterministic artifacts, dataset fingerprints, model routing and evaluation contracts are implemented. No universal accuracy claim is made. |
| User-owned data / Self-Data (BYOD) | Core workflow implemented | The existing CSV/Parquet readers, canonical history contract, profiling, diagnostics, fingerprints and run registry are reused. Issue #253 / PR #257 adds configuration-specific qualification with deterministic `qualified`, `partially_qualified`, and `not_qualified` outcomes, reasons and limitations. Users can evaluate authorized local data without uploading raw data. This proves workflow suitability, not forecast quality or inventory evidence. |
| Retail lead-time and replenishment evidence | **NO-GO for independent full-chain claims** | #120 remains open and #75's global correction remains disabled. No candidate proves rights-cleared, independent observed sales + on-hand + PO creation + physical receipt + supplier identity + realized lead time with eligible chronology. Mendeley V1 is supplementary observed-stock evidence only. Avlijas et al. (2021) / Dryad is a potential independent stock-out/replenishment-outcome candidate, but exact files, licence and row-level schema remain unverified and it does not document the full PO/receipt/lead-time chain. The candidate register contains 18 records. |
| Inventory and replenishment policy lifecycle | Implemented, opt-in | Versioned tenant-scoped policies, immutable candidates, evidence validation, explicit compare-and-swap activation/rollback and worker enforcement are implemented. Optimization remains advisory; no automatic candidate promotion. |
| ERPNext connector | Implementation and disposable-server acceptance passed | Connector remains GET-only. PR #266/#267 provide passing disposable ERPNext/Frappe v16 integration, synthetic fixtures, dedicated read-only identity, independent MariaDB count manifest, pagination, permission-filtered fail-closed behavior, edits/cancellations, hard-delete tombstones, stale-event rejection and manual-inventory preservation. Issue #121 is complete for ephemeral CI provisioning. #73 remains open only for optional owner-controlled live Railway acceptance; it is non-blocking and requires owner-issued credentials/count manifest. Synthetic disposable CI is not live-site evidence. |
| Model lifecycle and artifact persistence | Implemented with explicit activation | Content-addressed model artifacts, exact-version loading through explicitly registered loaders, retraining lifecycle/claim fencing and explicit activation/rollback are implemented. Artifacts remain opaque; no arbitrary deserialization or dynamic plugin import is implied. |
| Single-host operations and SLO measurement | Instrumentation implemented; optional external acceptance pending | #205 has a bounded single-host workload contract, GET-only load/soak probe, Linux host telemetry, scheduler/worker freshness and lateness, and read-only SQLite health/transaction diagnostics. Remaining work is owner-operated 5-minute smoke, 1-hour steady-state, 24-hour soak and controlled failure/saturation drills on a documented disposable native Linux x64 host. This is non-blocking operational acceptance; candidate objectives remain unapproved and unenforced, and no production capacity claim is approved. |
| Performance regression calibration | Harness implemented; external-host calibration pending | #31's benchmark harness, comparator and calibration tooling are on main. #123 now tracks only the ten-run external batch through the pull-only Docker launcher; no GitHub self-hosted runner registration or Actions workflow_dispatch batch is required. Latest immutable image source `ac44052a27b232b51706acb9d395b6afc6aec18b` was built and executed in CI by run [#48755576684](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/48755576684). No dedicated native Linux x64 host or ten qualifying external Full Profile runs has been verified. Keep regression enforcement disabled. |
| Backup and recovery | Local implementation complete; off-host acceptance deferred | Local Restic/SQLite backup and restore, systemd configuration and CI round-trip checks are implemented. #122 was closed as not planned under the 2026-12-09 decision to defer off-host recovery until deployment requirements, RPO/RTO and operational ownership are defined. No independent clean-host restore is claimed. |
| Backup failure observability | Deferred; Issue closed as not planned | #229 was closed as not planned under `docs/decisions/2026-12-09-validation-workstreams.md`. Do not add backup alerts, schedules, object-storage integration or upstream ERPNext changes until deployment requirements, RPO/RTO and operational ownership are defined. |
| Bootstrap adoption and manifest verification | **Verified for the pinned source** | Gateway GH-021 applied the approved Bootstrap `0.1.0-dev.9` source `920bc03e92feb555c362bfd939f6cfa516058708` through PR #294, merged at `e638e9110e645cd98696f7a56b2d4b1f3241e215`. Read-only verifier run [#48785974047](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/48785974047) audited that exact target SHA: 53/53 Bootstrap-managed paths MATCH; 21 repository/owner/external-managed paths remain intentionally UNMANAGED; 74 total; zero drift, unreadable paths, or failures. PR #295 recorded the audit in the manifest and merged at the current baseline. No composite Preview or adoption PR remains queued. |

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
   - Continue repository-owned public-source qualification in #120. The Avlijas et al. (2021) Dryad DOI `10.5061/dryad.dr7sqv9x7` is a potential stock-out outcome source, but its exact package, files, licence, README and row-level schema remain unverified. Its 365-day 2018 chronology cannot meet #75's frozen 30 non-overlapping holdout windows per series for 7/14-day horizons after the 180-day training window and 14-day purge (upper bounds 24/12 even before calibration). Mendeley V1 was acquired and inspected under #175 / PR #202: it has 125,751 sales rows and 284,755 inventory rows over 328 days, but no PO/physical-receipt event fields or verified stock semantics; its chronology allows at most 19 seven-day / 9 fourteen-day non-overlapping holdout windows after training and purge. Mendeley and Zenodo #140 have zero shared normalized Store/Product/Date keys, but common creator/title/license and unknown retailer lineage mean independence is unproven. Neither source qualifies for the #75 global-correction gate; keep Mendeley supplementary-only and Dryad unverified.
   - Require written access/usage terms, source ownership, row-level schema, stable SKU/location/supplier/PO identity, observed stock snapshots, PO issue events, physical receipt timestamps/quantities, realized supplier lead time and eligible chronology for the full-chain gate.
   - Shanghai, MIT CTL, Rekik and Febelco access-only leads (#172, #181, #182, #226) are closed as not planned; no inquiry was sent and no third-party access is claimed. Preserve their evidence classification in the candidate register, not as active development blockers.
   - Do not combine unrelated datasets as if their keys or operational events were joined.
   - Keep #120 open and global correction disabled until every acceptance criterion is evidenced.

2. **Optional live ERPNext acceptance (#73).**
   - Disposable ERPNext v16 CI is complete under #121/#266/#267; do not repeat it as a substitute for live owner-controlled evidence.
   - Only if the site owner supplies a dedicated read-only identity through a protected channel, an independent five-DocType count manifest, and synthetic-only fixture confirmation, run the documented live two-pass reconciliation in a quiet source window.
   - This is non-blocking optional operational validation. No credentials are requested in chat/GitHub and no ERPNext writes are permitted.

3. **Single-host SLO/capacity acceptance (#205).**
   - Use a documented native Linux x64 host and the exact declared workload: one tenant, 10,000 active series, 14-day horizon, 15-minute refresh, eight concurrent API requests, one API + one worker.
   - Capture the 5-minute, 1-hour and 24-hour artifacts, exact source/image identity, host inventory, API percentiles/error rate, worker freshness, scheduler lateness, CPU/memory/disk and SQLite diagnostics.
   - Exercise API/worker restart, dependency outage, SQLite busy/locked, disk-full and saturation on disposable state; verify durable job idempotency/recovery.
   - Approve only the safe envelope actually measured. Candidate objectives remain unenforced.

4. **Dedicated performance calibration (#123 → #31).**
   - Use the pull-only, commit-pinned Docker launcher on one trusted native Linux x64 host; GitHub self-hosted runner registration and workflow_dispatch batching are superseded.
   - Use the latest published immutable image-lock Release and verify its exact image digest, source SHA, and build provenance before execution.
   - Require ten unique successful Full Profile executions sharing the same source/image/workload/seed/host identity and verify the external Release assets and publication receipt.
   - #31 reviews the calibrated variance and per-workload thresholds only after #123 passes. Do not count GitHub-hosted CI, Bencher shared probes, retries or repeated samples within one process as the ten-run batch. Keep enforcement disabled until review.

5. **Deferred off-host recovery (#122).**
   - #122 is closed as not planned under the accepted 2026-12-09 deployment-stage decision. Reopen only after deployment requirements, RPO/RTO, and operational ownership are defined.

### Deferred / evidence-only work

- **#229 backup observability:** closed as not planned until deployment requirements, RPO/RTO and operational ownership are defined.
- **#122 off-host recovery:** closed as not planned under the same accepted deployment-stage decision; existing local backup/restore code and CI tests remain implemented, but no clean-host restore is claimed.
- **#172/#181/#182/#226 access-only leads:** closed as not planned; no outbound inquiries were sent and no data access or permission is claimed. Their evidence classifications remain in the candidate register.
- **#73 live ERPNext validation:** optional owner-controlled acceptance only; automated disposable ERPNext CI is complete.
- **#175 Mendeley V1:** supplementary observed-stock candidate only, not independent full-chain evidence.
- **#258 artifact-publication duplicate:** closed as duplicate after its full scope was already merged in PR #259.

## Branch-lifecycle snapshot — 2026-12-12 (post-PR #312)

The live repository inventory was re-read after PR #312 merged. Protected `main` is at `05f533ed058908ef300c71d1ce770e7e28cbff22` (squash merge of PR #312). The branches endpoint returned exactly five refs on page 1 and zero on page 2: `main` plus four preserved legacy refs. The open-pull-request endpoint returned zero on page 1 and zero on page 2. Issue #311 closed after PR #312 merged. PR #312 exact-head `PR gate` succeeded; commit identity, commit-message policy, branch-name validation, and change-scope checks succeeded. Documentation-inapplicable quality, distribution, dataset-acquisition, and benchmark-execution jobs were skipped; the isolated reference benchmark image build succeeded. Post-merge checks on the new `main` SHA were not all terminal at snapshot time: Python 3.13 quality gates, Restic integration, and distribution build were queued; Python 3.13 and 3.14 compatibility checks were in progress. No success is claimed for those pending checks.

| Branch | Exact head SHA | Compare to current main | Associated PR / Issue | Exact-head evidence | Lifecycle disposition |
| --- | --- | --- | --- | --- | --- |
| `docs/issue-120-qualify-mendeley-chronology` | `083eedb65c4930a23ab12d3f893159c22fccb721` | 3 ahead / 8 behind; 3 paths differ | PR #304 closed as superseded by merged PR #305; Issue #120 remains open | No current push workflow runs returned for this exact SHA. Candidate-register and Mendeley qualification file blob SHAs are identical to main; only the historical roadmap snapshot differs. | **SUPERSEDED / PRESERVE.** No unique dataset qualification or candidate-register content remains to port. The roadmap-only delta is stale. |
| `feat/issue-123-external-host-acceptance` | `f3616a8333b18dbbe6011f10970a274471038aa4` | 5 ahead / 99 behind; 5 paths differ | PR #289 closed without merge as superseded; Issue #123 remains open | Historical exact-head benchmark #47541591731 and image workflow #47541591862 succeeded; exact-head CI #47541591739 failed. No current push workflow runs returned for this exact SHA. | **HISTORICAL / PRESERVE.** Current main contains the maintained pull-only launcher and acceptance path; no safe forward merge is justified from this stale divergent ref. |
| `test/issue-123-external-host-acceptance` | `bb0c4f584e0a8580861479c1184854007695fdf0` | 81 ahead / 101 behind; 12 paths differ | PR #241 closed without merge; Issue #123 remains open | Historical exact-head benchmark #47539647162 and image workflow #47539647138 succeeded; exact-head CI #47539647163 failed. No current push workflow runs returned for this exact SHA. | **SUPERSEDED ARCHITECTURE / PRESERVE.** The former runner/image execution stack was replaced by the current pull-only, commit-pinned launcher and immutable image-lock path. Do not merge or cherry-pick the obsolete stack. |
| `feat/issue-212-extended-policy-contract` | `5f089ae8f6e2ae2feeeccf67a9b34ec617addfe8` | 74 ahead / 113 behind; 21 paths differ | Issue #212 completed by merged PR #223; no open PR | No push workflow runs returned for this exact branch head. | **HISTORICAL / PRESERVE.** PR #223 delivered the supported policy contract; this divergent aggregate branch contains older implementation variants and must not be merged. |
| `main` | `05f533ed058908ef300c71d1ce770e7e28cbff22` | Protected default | PR #312 merged; zero open PRs at inventory time | PR #312 exact-head `PR gate` succeeded; isolated reference benchmark image build succeeded and docs-inapplicable benchmark execution was skipped. Post-merge Python quality/distribution/Restic checks remained queued or in progress at snapshot time. | **PROTECTED DEFAULT.** No direct writes, force-pushes, or bypasses. |

### Branch policy outcome

- PR #312 merged at `05f533ed058908ef300c71d1ce770e7e28cbff22`; Issue #311 is closed.
- The four legacy refs remain intact. Root `AGENTS.md` explicitly requires preserving legacy branches and open PR heads; do not rename or delete them as cosmetic cleanup.
- The #120 legacy branch contains no unique candidate-register or Mendeley qualification content: both exact blob SHAs match main. Its only remaining file difference is an obsolete roadmap snapshot.
- The #123 feature and test branches are stale and divergent. Their current implementation path has been superseded on main; their historical benchmark/image/CI results remain evidence, not merge authorization.
- The #212 aggregate branch is tied to work already delivered by PR #223 and contains older implementation variants; do not merge its divergent aggregate history.
- All four legacy refs are preserved under the repository's explicit policy. No branch was deleted, renamed, rewritten, force-pushed, or cherry-picked. No protected-branch or required-check bypass was used.
- The inventory is a point-in-time snapshot. Re-enumerate refs, PRs, and exact head SHAs before any later lifecycle mutation.
- External evidence gates remain unchanged: #120 and #75 remain open; #123 and #205 require owner-operated native Linux x64 evidence; #31 cannot calibrate until #123 passes.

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
- PR #297: reconcile the post-adoption roadmap and branch inventory; merged as `4fb1491548465d256fffa2feb26b30eb7a2bd436`.  
- PR #300: reconcile the branch-lifecycle evidence and close Issue #299; merged as `c655cbaaac0121d45a58f1a753c74f44f99ef7ef`.  
- PR #301: qualify the Avlijas/Dryad article-versus-data rights boundary and #75 chronology limit; merged as `ecbb5c252260c9b0db6b7048f3a5f4c2c496d013`.  
- PR #302 (this refresh): update the roadmap baseline and exact legacy-branch comparisons after the two documentation merges.
- PR #285: pure branch/PR inventory reconciliation helper and schema.
- PR #286: non-interactive external-acceptance launcher terminal detection.
- PR #267 merge baseline: `ac44052a27b232b51706acb9d395b6afc6aec18b`.
- External reference image build: workflow run [#48755576684](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/48755576684) succeeded for source `ac44052a27b232b51706acb9d395b6afc6aec18b`; ten physical-host runs remain outstanding.

See [Data Enablement Adoption Roadmap](data-enablement-roadmap.md), [Single-host operational SLO contract](operations-slo.md), [Retail dataset selection protocol](benchmarks/retail-dataset-selection.md), and [ERPNext reconciliation validation runbook](erpnext-reconciliation-validation.md) for detailed procedures. Issue acceptance criteria remain authoritative for each execution workstream.
