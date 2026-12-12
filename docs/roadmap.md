# Project roadmap and evidence-gated execution plan

**Status date:** 2026-12-12  
**Status baseline:** `main` at `b232903f439495d57548407326e27ff5a9fa54fa` (PR #323 merge; includes the canonical ten-run baseline, plus PRs #320/#321 branch-lifecycle and comparator fixes). Immutable benchmark source tag `benchmark-reference-2026-12-12` resolves to `5d7606121ea72d739f4c770eacad8b9fec5063da`.  
**Roadmap refresh:** Issues #318/#31; post-PR #320/#321/#323 roadmap, canonical baseline publication, companion evidence review, and branch-lifecycle reconciliation.  
**Prior source qualification:** Issue #120 / PR #301 (Dryad) and PR #305 (Mendeley V1); rights, provenance, chronology and evidence boundaries recorded.  
**Branch-lifecycle refresh:** Issue #318; post-PR #323 ref/PR inventory, exact head SHAs, comparisons, and workflow outcomes.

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
| Operations and SLO measurement | Instrumentation implemented; bounded Actions drills pending | #205 uses GitHub-hosted Actions Linux x64 for bounded load tests and disposable failure/recovery drills. A continuous 24-hour soak is optional, not a code acceptance prerequisite. Measure a separate target deployment only when making a capacity/SLO claim about that deployment. Candidate objectives remain unapproved and unenforced. |
| Performance regression calibration | **Ten-run baseline published; independent review pending** | PR #317 established the Actions-first Full Profile path; PR #319 added the explicit 1% memory-compatibility rule; PR #321 applied it consistently to baseline comparisons. Thirty-three successful runs were screened across six CPU cohorts; ten compatible AMD EPYC 7763 runs were selected. The canonical machine-readable baseline is on `main` at `benchmarks/baselines/github-hosted-epyc-7763-2026-12-12.json` (PR #323). PR #322 publishes the companion run/artifact/checksum manifest, cohort comparison, incompatible-run examples, and review notes under `docs/benchmarks/calibration/2026-12-12/`. One Parquet observation (run 48983921674) is 15.555% above its 10.914% robust tolerance; it is an in-sample cohort outlier, not independent regression evidence. Two post-calibration follow-ups landed on other hardware: run 48993554437 on Intel Xeon 6975P-C / kernel `7.0.0-1018-aws`, and run 48993997917 on Intel Xeon Platinum 8573C / kernel `7.0.0-1020-azure`. Both are incompatible with the EPYC baseline; neither independently assesses the EPYC outlier. Do not widen the tolerance to hide the outlier. External-host execution is not required; keep regression enforcement disabled pending independent maintainer review and a compatible follow-up measurement. See `docs/github-actions-first-benchmark-acceptance.md`. |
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

### P1 — independent data evidence and optional operational acceptance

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

3. **Actions-based operations acceptance (#205).**
   - Run bounded load and disposable failure/recovery drills on GitHub-hosted `ubuntu-24.04` Linux x64 Actions runners.
   - Preserve source/image identity, runner/kernel/CPU/memory, workload parameters, machine-readable artifacts, percentiles, and restart/recovery observations.
   - The 24-hour soak is optional and is not a code benchmark prerequisite. Measure on a separately owner-controlled deployment only when making a claim about that deployment's capacity/SLO. Candidate objectives remain unenforced.

4. **GitHub-hosted performance calibration (#123 → #31).**
   - Dispatch the reproducible performance benchmark workflow at immutable tag `benchmark-reference-2026-12-12` (source SHA `5d7606121ea72d739f4c770eacad8b9fec5063da`), profile `full`, runner class `github-hosted`.
   - Collect at least ten distinct successful run IDs from one cohort: exact source/workload/seed/workflow/ref, CPU model/count, architecture, OS image/kernel, Python and dependencies; memory may vary by at most 1%; runner name is retained but ignored. Require one common `python:3.13-slim` base-image digest from the Docker build logs.
   - Thirty-three successful runs were screened across six CPU cohorts. Ten AMD EPYC 7763 runs form the selected cohort; all share source SHA, workload SHA, seed, workflow/ref, Python/dependencies, CPU model/count, kernel/OS, and base-image digest. Reported memory spans 16,760,315,904–16,760,320,000 bytes (approximately 0.0000244% variation), within the 1% rule. The canonical machine-readable baseline is merged at `benchmarks/baselines/github-hosted-epyc-7763-2026-12-12.json` via PR #323. The companion artifact manifest, internal comparison, incompatible-run examples, and SHA256SUMS are staged in `docs/benchmarks/calibration/2026-12-12/` in PR #322. Run 48983921674 is a high-side Parquet observation at 15.555% versus a 10.914% robust tolerance; keep it visible and do not widen tolerance solely to include it. Regression enforcement remains disabled pending independent maintainer review and a follow-up measurement.
   - A dedicated self-hosted/external host, PAT, external runner registration, and Release upload are not required. See [the accepted execution policy](github-actions-first-benchmark-acceptance.md).


5. **Deferred off-host recovery (#122).**
   - #122 is closed as not planned under the accepted 2026-12-09 deployment-stage decision. Reopen only after deployment requirements, RPO/RTO, and operational ownership are defined.

### Deferred / evidence-only work

- **#229 backup observability:** closed as not planned until deployment requirements, RPO/RTO and operational ownership are defined.
- **#122 off-host recovery:** closed as not planned under the same accepted deployment-stage decision; existing local backup/restore code and CI tests remain implemented, but no clean-host restore is claimed.
- **#172/#181/#182/#226 access-only leads:** closed as not planned; no outbound inquiries were sent and no data access or permission is claimed. Their evidence classifications remain in the candidate register.
- **#73 live ERPNext validation:** optional owner-controlled acceptance only; automated disposable ERPNext CI is complete.
- **#175 Mendeley V1:** supplementary observed-stock candidate only, not independent full-chain evidence.
- **#258 artifact-publication duplicate:** closed as duplicate after its full scope was already merged in PR #259.

## Branch-lifecycle snapshot — 2026-12-12 (post-PR #324; PR #322 evidence publication active)

The protected default branch is `main` at `0b771f9c1852bf07cfdb1b641a659ac0579b1596`. PR #317 established the GitHub Actions-first benchmark policy at immutable benchmark source SHA `5d7606121ea72d739f4c770eacad8b9fec5063da`; PR #319 added the explicit 1% memory-compatibility rule; PR #320 refreshed branch lifecycle; PR #321 shared runner compatibility across calibration and comparison; PR #323 published the canonical ten-run baseline. PR #324 merged the synthetic-candidate exclusion record at the current main SHA. The annotated tag `benchmark-reference-2026-12-12` still resolves to the PR #317 commit.

The complete branch inventory returned seven refs on page 1 and zero on page 2: `main` plus six non-default refs. The open-PR inventory returned one PR (#322) on page 1 and zero on page 2. PR #322's head ref was directly resolved and matched its exact head SHA. Five historical refs have no active workflow runs; PR #322 has two active exact-head workflows after its Gateway base update and this roadmap refresh. No branch absence is inferred from a missing PR.

| Branch | Exact head SHA | Compare to current main | Associated work | Active workflow evidence | Lifecycle disposition |
| --- | --- | --- | --- | --- | --- |
| `docs/github-actions-first-class-acceptance` | `179587d5aeb3f6d90818ff6983a5bc1507c555fc` | 7 ahead / 50 behind; 7 paths differ | PR #315 closed without merge; the current accepted Actions-first policy is on main | No active workflow runs | **HISTORICAL / PRESERVE.** Its tree and commit history remain divergent. Do not rewrite or delete the legacy ref for cosmetic cleanup. |
| `docs/issue-120-qualify-mendeley-chronology` | `083eedb65c4930a23ab12d3f893159c22fccb721` | 3 ahead / 59 behind; 3 paths differ | PR #304 closed as superseded by PR #305; Issue #120 remains open | No active workflow runs | **SUPERSEDED / PRESERVE.** The Mendeley qualification report is identical to main; candidate-register and roadmap changes are superseded by PR #305 and later evidence updates. Preserve the legacy ref/history under AGENTS.md; do not merge stale content. |
| `feat/issue-123-external-host-acceptance` | `f3616a8333b18dbbe6011f10970a274471038aa4` | 5 ahead / 150 behind; 5 paths differ | PR #289 closed without merge; Issue #123 remains open but Actions-hosted execution is now the accepted path | No active workflow runs | **HISTORICAL / PRESERVE.** Retain the optional pull-only external acceptance artifacts and divergent history; do not merge the superseded external-host implementation. |
| `feat/issue-212-extended-policy-contract` | `5f089ae8f6e2ae2feeeccf67a9b34ec617addfe8` | 74 ahead / 164 behind; 21 paths differ | Issue #212 closed; PR #223 merged from a different head branch | No active workflow runs | **HISTORICAL / PRESERVE.** This is not PR #223's merged head and contains divergent implementation history. Do not merge it solely to reduce branch count or delete its unique content without a separately reviewed disposition. |
| `test/issue-123-external-host-acceptance` | `bb0c4f584e0a8580861479c1184854007695fdf0` | 81 ahead / 152 behind; 12 paths differ | PR #241 closed without merge; Issue #123 remains open | No active workflow runs | **SUPERSEDED ARCHITECTURE / PRESERVE.** Its former runner/image execution stack was replaced by the current commit-pinned, pull-only path; historical benchmark/image/CI results remain evidence, not merge authorization. |
| `docs/issue-31-publish-calibrated-baseline` | `80637b19235fdf615c6d3c153bd0145c461879a7` (pre-this-roadmap-commit snapshot; PR metadata is authoritative for the current head) | 32 ahead / 0 behind; 7 paths differ before this roadmap commit | Issue #31/#123; PR #322 publishes the companion manifest, comparison, follow-up runs, checksums and review notes | CI and benchmark image build were rerun on exact head `80637b1`; this roadmap commit triggers another exact-head run | **ACTIVE / EVIDENCE PUBLICATION.** Gateway GH-020 updated the branch from main without rewriting history; merge only after the new exact-head required checks pass. Auto-delete after merge. |
| `main` | `0b771f9c1852bf07cfdb1b641a659ac0579b1596` | Protected default | PR #317, #319, #320, #321, #323 and #324 merged | Default-branch checks governed by repository protections | **PROTECTED DEFAULT.** No direct writes, force-pushes, or bypasses. |

### Branch policy outcome

- PR #317 merged at `5d7606121ea72d739f4c770eacad8b9fec5063da`; its feature branch was automatically deleted.
- PR #319 merged at `f32f3da6c7571f44b6bf2b507075162aceaab150`; its feature branch was automatically deleted.
- PR #320 refreshed branch-lifecycle evidence and merged at `9461a69fa6ec0df1efee12c17199e9ab360bf5a6`; its documentation branch was automatically deleted.
- PR #321 merged shared runner-compatibility validation and comparison fixes at `c4e1fd49c522cdde454d380bb5af9e062a069cbb`; its feature branch was automatically deleted.
- PR #323 merged the canonical ten-run AMD EPYC 7763 baseline at `b232903f439495d57548407326e27ff5a9fa54fa`; its temporary calibration branch was automatically deleted.
- PR #324 recorded the DatabaseSample, Mindweave and Misata synthetic-candidate findings and merged at `0b771f9c1852bf07cfdb1b641a659ac0579b1596`; its temporary `docs/issue-120-screen-synthetic-candidates` branch was automatically deleted.
- PR #322 was updated through Gateway request [#4222](https://github.com/mojtaba-arvin/github-agent-gateway/issues/4222): previous head `b4bebe4a382babf31a9555e9b582b997fa290467`, new head `80637b19235fdf615c6d3c153bd0145c461879a7`, base `0b771f9c1852bf07cfdb1b641a659ac0579b1596`, verified `behind_by=0`. No history rewrite was used.
- Five legacy refs remain because their histories or divergent content are not identical to main and AGENTS.md explicitly requires preserving legacy branches. No safe deletion candidate was identified; no archive tag or branch deletion was needed.
- The duplicate `perf/issue-31-calibrate-github-hosted-baseline` staging branch was merged as PR #323 and automatically deleted; no separate ref deletion was needed.
- The synthetic-candidate branch from PR #324 was automatically deleted after merge. No manual deletion was used.
- Re-enumerate refs, open PRs, and exact head SHAs before any later lifecycle mutation.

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
- PR #320: refresh branch-lifecycle evidence and merge the exact-head documentation update as `9461a69fa6ec0df1efee12c17199e9ab360bf5a6`.
- PR #321: share runner compatibility across calibration and comparison, add memory-drift/CPU/kernel tests, and fix the external acceptance image context; merged as `c4e1fd49c522cdde454d380bb5af9e062a069cbb`.
- PR #323: merge the canonical ten-run AMD EPYC 7763 baseline with per-run build provenance and artifact payload hashes as `b232903f439495d57548407326e27ff5a9fa54fa`; its temporary `perf/issue-31-calibrate-github-hosted-baseline` branch was auto-deleted.
- PR #323 merged the canonical ten-run baseline at `benchmarks/baselines/github-hosted-epyc-7763-2026-12-12.json` as `b232903f439495d57548407326e27ff5a9fa54fa`. PR #322 (open) publishes the companion 33-run inventory, artifact checksums, and variance/incompatibility diagnostics; regression enforcement remains disabled pending independent review.
- PR #285: pure branch/PR inventory reconciliation helper and schema.
- PR #286: non-interactive external-acceptance launcher terminal detection.
- PR #267 merge baseline: `ac44052a27b232b51706acb9d395b6afc6aec18b`.
- External reference image build: workflow run [#48755576684](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/48755576684) succeeded for source `ac44052a27b232b51706acb9d395b6afc6aec18b`; ten physical-host runs remain outstanding.

See [Data Enablement Adoption Roadmap](data-enablement-roadmap.md), [Single-host operational SLO contract](operations-slo.md), [Retail dataset selection protocol](benchmarks/retail-dataset-selection.md), and [ERPNext reconciliation validation runbook](erpnext-reconciliation-validation.md) for detailed procedures. Issue acceptance criteria remain authoritative for each execution workstream.
