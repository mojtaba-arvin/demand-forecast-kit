# Project roadmap and evidence-gated execution plan

**Status date:** 2026-12-13  
**Status baseline (pre-PR #335):** protected `main` at `314ffb581474a2e0d79b30986becd29c546aa3f3`; PR #332 is merged. Push CI #49062365521 is queued and Release candidate #49062365505 is in progress on this SHA; neither is recorded as passed yet. The immutable benchmark source tag `benchmark-reference-2026-12-12` remains at `5d7606121ea72d739f4c770eacad8b9fec5063da`.
**Roadmap refresh:** Issues #31/#120/#75/#205; PRs #322–#330 published the ten-run performance cohort, provenance, source qualification, branch archive, and bounded Actions workflow. PR #331 merged the shared aggregate rate limiter (50 rps smoke / 100 rps steady; diagnostic caps only). Post-merge Smoke run #49056787926 completed 15,000/15,000 HTTP 200 responses over 300 seconds at 50.003 rps, with zero failed requests, p95 2.494 ms and p99 2.779 ms. The same run verified API restart recovery (2 attempts) and Worker stale-heartbeat detection plus recovery. Artifact #16652396064 has SHA-256 `3956fabf52d73d25682fca6e1bb45b2ea8ca685dec1befbfb33d3735de3b2886`; its 10,000-series fixture is explicitly synthetic. This is bounded Smoke/recovery evidence, not an approved SLO or production-capacity claim. Gateway request [#4767](https://github.com/mojtaba-arvin/github-agent-gateway/issues/4767) requests the one-hour steady profile; it is queued and has not produced a run yet. Durable-job/SQLite/disk/dependency failure drills remain separate.
**Prior source qualification:** Issue #120 / PR #301 (Dryad) and PR #305 (Mendeley V1); rights, provenance, chronology and evidence boundaries recorded.  
**Branch-lifecycle refresh:** PR #327 preserved five terminal legacy histories under immutable annotated archive tags and deleted the original refs through Gateway GH-005. After PR #332 and the subsequent duplicate-branch retirement, the complete inventory contains exactly two refs: protected `main` at `314ffb581474a2e0d79b30986becd29c546aa3f3` and active `docs/issue-333-version-contracts-rebased` at `56152e967fe122c684c2cc013067500987b8aade` for PR #335. The superseded `docs/issue-333-version-contracts` ref at `2e2ec984173550e44be58c5cfeddcbaaf7e0232d` was deleted through Gateway GH-005 request [#4894](https://github.com/mojtaba-arvin/github-agent-gateway/issues/4894); its three changed-file blob IDs were identical to the active PR branch, so no unique file content was lost. Gateway verified complete branch, open-issue and active-workflow inventories and exact ref absence. The expected-SHA check is non-atomic (`atomic_sha_guard=false`); no force-push, history rewrite, or default-branch mutation occurred.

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
| Versioning and compatibility boundaries | Independent domains documented and regression-tested in this PR | Python distribution `0.1.0`, HTTP route major `/v1`, model `model_id`/`model_version`, contract-local serialized `schema_version`, store-specific database migrations, and immutable SHA-256 artifact identity remain separate. OpenAPI `info.version` and `/health` build metadata follow the package version; no model/schema/API/package version is bumped by this documentation and metadata correction. |
| Operations and SLO measurement | Bounded Smoke and restart/recovery evidence passed; remaining failure drills open | PR #331 is merged. Post-merge run #49056787926 passed the 5-minute Smoke profile at 50 rps: 15,000/15,000 HTTP 200, zero failed requests, p95 2.494 ms, p99 2.779 ms; API restart and Worker stale/recovery checks passed. Artifact #16652396064 is provenance-bound to source SHA `8f8d41b85864643e169108c9f94639b296e737fe` and a synthetic-only 10,000-series fixture. Still open: one-hour steady profile, acknowledged durable-job no-loss/no-duplicate verification, SQLite busy/locked, bounded disk-full, and external dependency failure. These diagnostic rates are not approved SLOs/capacity claims; the 24-hour soak remains optional and #205 is non-blocking. |
| Performance regression calibration | **Ten-run baseline and companion evidence published; independent review pending** | PR #323 published the canonical AMD EPYC 7763 baseline; PR #322 merged the complete cohort manifest, follow-up classifications, checksums and internal-consistency comparison at main SHA `f539bfbb2b910ef1cf47169517a39a9cdd306d91`. All ten archive and embedded payload SHA-256 values were independently verified; all ten benchmark logs resolve to the same `python:3.13-slim` digest; the five medians and robust tolerances were recomputed and match. Run `48983921674` remains a +15.5545% in-sample Parquet observation versus a 10.914% tolerance. The Intel Xeon 6975P-C and 8573C follow-ups are incompatible with the EPYC cohort. Issue #123 is complete; #31 remains open for independent maintainer review and a compatible follow-up. Keep regression enforcement disabled and do not widen tolerance. See `docs/github-actions-first-benchmark-acceptance.md`. |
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
   - PR #327 completed the five terminal legacy-ref archives, exact-tag verification, Gateway GH-005 deletion, and ref-absence read-back. The pre-PR #328 baseline has only protected `main` and zero open PRs; no cosmetic deletion, force-push, history rewrite or protection bypass.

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
   - PR #331 merged the shared aggregate limiter and caps of 50 rps for Smoke and 100 rps for Steady. Do not repeat this implementation.
   - Post-merge Smoke run [#49056787926](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/49056787926) passed on exact main SHA `8f8d41b85864643e169108c9f94639b296e737fe`: 15,000/15,000 HTTP 200 over 300 seconds, 50.003 rps, zero failed requests, p95 2.494 ms, p99 2.779 ms. API restart recovered in two attempts; the worker was observed stale while paused and healthy after resume. Artifact #16652396064 records the source/image/runner and fixture provenance; the 10,000-series fixture is synthetic-only.
   - The next repository-owned measurement is the one-hour `steady` profile, only after this Smoke pass. Regardless of its result, keep these rates diagnostic rather than approved SLOs. The separate remaining fault drills are acknowledged durable-job no-loss/no-duplicate, SQLite busy/locked, bounded disk-full, and external dependency failure.
   - Preserve source/image identity, runner/kernel/CPU/memory, workload parameters, machine-readable artifacts, percentiles, and restart/recovery observations. The 24-hour soak is optional; candidate objectives remain unenforced.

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

## Branch-lifecycle snapshot — 2026-12-13 (post PR #332, after duplicate retirement, PR #335 open)

The protected default branch `main` is at `314ffb581474a2e0d79b30986becd29c546aa3f3`. Push CI #49062365521 and Release candidate #49062365505 both completed successfully on this exact SHA. The immutable benchmark source tag `benchmark-reference-2026-12-12` remains pinned to `5d7606121ea72d739f4c770eacad8b9fec5063da`.

The complete live branch inventory contains exactly two refs: protected `main` and active `docs/issue-333-version-contracts-rebased` at `56152e967fe122c684c2cc013067500987b8aade`, the head of PR #335. The superseded `docs/issue-333-version-contracts` ref at `2e2ec984173550e44be58c5cfeddcbaaf7e0232d` was deleted through Gateway request #4894 after exact-SHA and duplicate-content verification. PR #335 is the only open PR. Branch inventory pagination was exhausted (two refs on page 1, empty page 2).

All five original commit histories remain fetchable by their original SHAs through independently verified annotated archive tags. Before deletion, each legacy branch received a forward-only commit whose tree exactly matched the current `main` tree; no force-push or history rewrite was used. For the two large histories, a two-parent merge commit also made `main` an ancestor, keeping the Gateway comparison bounded without changing the tree.

| Legacy branch | Original head SHA | Immutable archive tag | Forward-only alignment commit(s) | GH-005 deletion |
| --- | --- | --- | --- | --- |
| `docs/github-actions-first-class-acceptance` | `179587d5aeb3f6d90818ff6983a5bc1507c555fc` | `archive/branch-lifecycle-2026-12-12/docs-github-actions-first-class-acceptance` | `9177988981143ede1190090af078a6af72d98629` | [#4341](https://github.com/mojtaba-arvin/github-agent-gateway/issues/4341) |
| `docs/issue-120-qualify-mendeley-chronology` | `083eedb65c4930a23ab12d3f893159c22fccb721` | `archive/branch-lifecycle-2026-12-12/docs-issue-120-qualify-mendeley-chronology` | `360cf18198b59932e1c882a08d78a44551323417` | [#4346](https://github.com/mojtaba-arvin/github-agent-gateway/issues/4346) |
| `feat/issue-123-external-host-acceptance` | `f3616a8333b18dbbe6011f10970a274471038aa4` | `archive/branch-lifecycle-2026-12-12/feat-issue-123-external-host-acceptance` | `95c0dc16fa22bd3c58d1a9d3493ebae1c654c5ee` | [#4350](https://github.com/mojtaba-arvin/github-agent-gateway/issues/4350) |
| `feat/issue-212-extended-policy-contract` | `5f089ae8f6e2ae2feeeccf67a9b34ec617addfe8` | `archive/branch-lifecycle-2026-12-12/feat-issue-212-extended-policy-contract` | `cab232babcc0fe6d4dfe07f14705deb3399b9a87`, then merge commit `f80c4e025844342e8806f3645ce1382cbf8e6a85` | [#4375](https://github.com/mojtaba-arvin/github-agent-gateway/issues/4375) |
| `test/issue-123-external-host-acceptance` | `bb0c4f584e0a8580861479c1184854007695fdf0` | `archive/branch-lifecycle-2026-12-12/test-issue-123-external-host-acceptance` | `984f075bbce4f08d299927ef9fd2eb1e61a97103`, then merge commit `b6f0a119615fa829c3200f15a068daab3dca65b0` | [#4378](https://github.com/mojtaba-arvin/github-agent-gateway/issues/4378) |

### Branch policy outcome

- The accepted Actions-first benchmark policy is already on `main` through PR #317; PR #315 was closed without merge. The external-acceptance launcher hardening is present in the current `main`; PR #289 was closed without merge and Issue #123 is complete. The older #212 policy-contract implementation is superseded by merged PR #223 and the current policy schema. The old #123 runner/image stack is superseded by the Actions-first path. The Mendeley qualification report on the #120 branch had the same blob SHA as `main`; its candidate-register and roadmap versions were stale. No code cherry-pick was needed.
- All five GH-005 operations returned `status=ok`, `history_only=true`, `changed_paths_preserved=true`, `expected_sha_guard=true`, and complete branch, open-issue and active-workflow inventories. Each deleted ref independently returned 404 on read-back. The guard is SHA-checked but not atomic (`atomic_sha_guard=false`); Gateway re-read the exact branch and default-branch SHAs immediately before deletion.
- The #212 and #123 test-branch deletion attempts initially hit the Gateway's 1 MB compare-response bound and made no mutation. Forward-only two-parent merge commits then made `main` an ancestor while keeping the tree identical; the corrected requests #4375 and #4378 completed with 76/83 commits ahead, zero behind, and zero changed files.
- The GH-007 request for the external-acceptance feature tag (#4305) returned a terminal 404 after the tag ref had been created. Independent reads of the tag ref and annotated tag object confirmed that it resolves to the exact original SHA `f3616a8333b18dbbe6011f10970a274471038aa4`; no duplicate tag request was issued.
- Original branch workflow histories are retained in the tags: 16 runs for the Actions-first policy branch, 3 for the Mendeley chronology branch, 33 for the external-acceptance feature branch, 0 for the extended policy branch, and 130 for the external-acceptance test branch. All observed runs were terminal; no active workflow or open PR depended on any deleted ref.
- Issue #120 remains open for independent, rights-cleared retail dataset qualification. Its Mendeley chronology branch was terminal and no longer carried unique tree content; the remaining #120 work continues on `main`, not on the deleted branch. Issue #31 remains open for independent review and a compatible Parquet follow-up; #75 remains NO-GO for global correction until eligible evidence exists.
- The temporary branch for PR #326 is intentionally excluded from the post-migration legacy inventory and will auto-delete after merge. No direct write to protected `main`, force-push, required-check bypass, or weakening of acceptance gates was used.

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
- PR #320: refresh branch-lifecycle evidence and merge the exact-head documentation update as `9461a69fa6ec0df1efee12c17199e9ab360bf5a6`.
- PR #321: share runner compatibility across calibration and comparison, add memory-drift/CPU/kernel tests, and fix the external acceptance image context; merged as `c4e1fd49c522cdde454d380bb5af9e062a069cbb`.
- PR #323: publish the canonical ten-run AMD EPYC 7763 baseline at `benchmarks/baselines/github-hosted-epyc-7763-2026-12-12.json`; merged as `b232903f439495d57548407326e27ff5a9fa54fa`.
- PR #324: record the DatabaseSample, Mindweave and Misata synthetic-candidate screening and preserve the observed-versus-synthetic boundary; merged as `0b771f9c1852bf07cfdb1b641a659ac0579b1596`.
- PR #322: publish the ten-run cohort manifest, raw archive and payload checksums, internal-consistency comparison, follow-up incompatibility records, and variance notes; merged as `f539bfbb2b910ef1cf47169517a39a9cdd306d91`. All ten archive/payload hashes and benchmark log base-image digests were independently verified. Issue #123 is closed as completed; Issue #31 remains open for independent review and compatible Parquet follow-up.
- PR #331: merge the aggregate rate limiter and capped Actions readiness probe; merged as `8f8d41b85864643e169108c9f94639b296e737fe`. The post-merge Smoke artifact and restart/recovery evidence are recorded above; the remaining steady/failure-injection lane is still open.
- PR #332: refresh the post-PR #331 roadmap and operations evidence; squash-merged as `314ffb581474a2e0d79b30986becd29c546aa3f3`.
- PR #285: pure branch/PR inventory reconciliation helper and schema.
- PR #286: non-interactive external-acceptance launcher terminal detection.
- PR #267 merge baseline: `ac44052a27b232b51706acb9d395b6afc6aec18b`.
- External reference image build: workflow run [#48755576684](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/48755576684) succeeded for source `ac44052a27b232b51706acb9d395b6afc6aec18b`. The external image remains an optional pull-only reproducibility artifact; physical-host execution is not required for code-level benchmark acceptance.

See [Data Enablement Adoption Roadmap](data-enablement-roadmap.md), [Single-host operational SLO contract](operations-slo.md), [Retail dataset selection protocol](benchmarks/retail-dataset-selection.md), and [ERPNext reconciliation validation runbook](erpnext-reconciliation-validation.md) for detailed procedures. Issue acceptance criteria remain authoritative for each execution workstream.
