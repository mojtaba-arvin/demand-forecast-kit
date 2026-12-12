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

## Branch-lifecycle snapshot — 2026-12-12 (post-PR #323; companion evidence PR #322 open)

The protected default branch is `main` at `b232903f439495d57548407326e27ff5a9fa54fa`. PR #317 merged the benchmark policy at `5d7606121ea72d739f4c770eacad8b9fec5063da`; PR #319 merged the 1% memory-compatible calibrator; PR #320 refreshed branch lifecycle; PR #321 merged shared compatibility validation; PR #323 published the canonical ten-run baseline. The annotated tag `benchmark-reference-2026-12-12` (tag object `273c6f30a973f3cf1ca7a8181cb8f60900c41428`) still resolves to the PR #317 commit.

The complete branch inventory returned eight refs on page 1 and zero on page 2: `main`, five preserved historical refs, and two active PR branches. PRs #322 and #324 are open. PR #322 exact head `9c198ed72e3fe7f5688e385095f45ef947f41838` passed all required checks; PR #324's docs-only PR gate is still completing. Both active evidence branches are preserved until their PRs merge or close. No active workflows were found on the five preserved historical refs.

| Branch | Exact head SHA | Compare to current main | Associated work | Active workflow evidence | Lifecycle disposition |
| --- | --- | --- | --- | --- | --- |
| `docs/github-actions-first-class-acceptance` | `179587d5aeb3f6d90818ff6983a5bc1507c555fc` | 7 ahead / 49 behind; 7 paths differ | PR #315 closed as superseded; its policy/ADR content was carried into PR #317 | No active workflow runs | **HISTORICAL / PRESERVE.** The branch tree is not identical to main and its commit history is not in main. Do not rewrite or force-delete it; the current accepted policy is on main. |
| `docs/issue-120-qualify-mendeley-chronology` | `083eedb65c4930a23ab12d3f893159c22fccb721` | 3 ahead / 58 behind; 3 paths differ | Issue #120 remains open; PR #304 was closed as superseded by PR #305 | No active workflow runs | **ISSUE-LINKED / PRESERVE.** Keep while the independent Dryad package and source qualification gate remains open. |
| `feat/issue-123-external-host-acceptance` | `f3616a8333b18dbbe6011f10970a274471038aa4` | 5 ahead / 149 behind; 5 paths differ | Issue #123 remains open; PR #289 closed without merge as superseded | No active workflow runs | **HISTORICAL / PRESERVE.** Keep the optional pull-only external acceptance artifacts referenced by #123; do not merge the stale divergent implementation. |
| `feat/issue-212-extended-policy-contract` | `5f089ae8f6e2ae2feeeccf67a9b34ec617addfe8` | 74 ahead / 163 behind; 21 paths differ | Issue #212 is closed; PR #223 merged from a different head branch | No active workflow runs | **HISTORICAL / PRESERVE.** This is not PR #223's merged head and contains divergent implementation history. Do not merge it solely to reduce branch count or delete its unique content without a reviewed disposition. |
| `test/issue-123-external-host-acceptance` | `bb0c4f584e0a8580861479c1184854007695fdf0` | 81 ahead / 151 behind; 12 paths differ | Issue #123 remains open; PR #241 closed without merge | No active workflow runs | **SUPERSEDED ARCHITECTURE / PRESERVE.** Its former runner/image execution stack was replaced by the current commit-pinned, pull-only path; historical benchmark/image/CI results remain evidence, not merge authorization. |
| `docs/issue-31-publish-calibrated-baseline` | `9c198ed72e3fe7f5688e385095f45ef947f41838` (pre-branch-inventory-update snapshot; PR metadata is authoritative for current head) | 30 ahead / 0 behind; 7 paths differ at snapshot | Issue #31/#123; PR #322 publishes the companion manifest, comparison, follow-up runs, checksums and review notes | All required checks passed on this exact snapshot | **ACTIVE / EVIDENCE PUBLICATION.** Merge only after independent maintainer disposition of the Parquet outlier; auto-delete after merge. |
| `docs/issue-120-screen-synthetic-candidates` | `a1fe1eb485228e9a02e07036ce400a037a70d313` | 1 ahead / 0 behind; 1 path differs | Issue #120/#75; PR #324 records three excluded synthetic datasets and rights/fitness boundaries | PR gate pending; docs-only benchmark build succeeded | **ACTIVE / DATA-SOURCE RESEARCH.** Preserve as an open PR head; auto-delete after merge. |
| `main` | `b232903f439495d57548407326e27ff5a9fa54fa` | Protected default | PR #317, #319, #320, #321 and #323 merged | Current default-branch workflows are governed by required checks | **PROTECTED DEFAULT.** No direct writes, force-pushes, or bypasses. |

### Branch policy outcome

- PR #317 merged at `5d7606121ea72d739f4c770eacad8b9fec5063da`; its feature branch was automatically deleted.
- PR #319 merged at `f32f3da6c7571f44b6bf2b507075162aceaab150`; its feature branch was automatically deleted.
- PR #323 merged the canonical baseline at `b232903f439495d57548407326e27ff5a9fa54fa`; its temporary `perf/issue-31-calibrate-github-hosted-baseline` branch was automatically deleted.
- PR #320 refreshed the branch-lifecycle inventory and merged at `9461a69fa6ec0df1efee12c17199e9ab360bf5a6`; its documentation branch was automatically deleted.
- PR #321 fixed shared runner compatibility in calibration/comparison, added mismatch and memory-drift tests, corrected the external acceptance image build context, and merged at `c4e1fd49c522cdde454d380bb5af9e062a069cbb`; its feature branch was automatically deleted.
- The current `docs/issue-31-publish-calibrated-baseline` branch stages the ten-run evidence for PR #322; it is temporary and should auto-delete after merge.
- Superseded PR #316 branch `docs/issue-315-github-actions-acceptance` at `68ade95ba7afc44043cea7d9c4682bd5e93d0d61` was deleted through Gateway request #3824. At deletion time it was an ancestor of main (0 ahead / 18 behind, zero changed paths); the operation used exact branch and default-branch SHA guards.
- The PR #315 branch remains because its divergent tree and commit history are not identical to main; its accepted policy content was ported, but the safe-delete guard is not satisfied.
- The #120 and #123 branches remain linked to open evidence work. The #212 branch remains as historical divergent work; PR #223 was merged from a different branch.
- No legacy branch was renamed, rewritten, force-pushed, or deleted for cosmetic consistency. No protected-branch or required-check bypass was used.
- The duplicate `perf/issue-31-calibrate-github-hosted-baseline` staging branch was merged as PR #323 and automatically deleted; no separate ref deletion was needed. Its canonical baseline is now on main.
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
