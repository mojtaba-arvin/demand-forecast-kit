# Project roadmap and evidence-gated execution plan

**Status date:** 2026-12-18  
**Implementation baseline:** protected `main` at `46b1ba36f3150cd3a2c08a37868a5b85e9c49fd7` (PR #495 merge commit). PR #490 upgraded the Gateway consumer pin to immutable source `607366b237f4cce3cc1905eeef4d584440a488ad` / version `0.1.0`, including GH-019 Environment lifecycle and GH-025 process-pause routing; PR #492 advanced the pin to immutable source `8aaf71fd9bdbef1464c23f9057afc19cbfd6e281` / version `0.1.1-rc.1`. Implementation baseline remains the PR #495 merge commit `46b1ba36f3150cd3a2c08a37868a5b85e9c49fd7`. The source snapshot reconciled by PR #497 was protected `main` at `d9b800203a4f8799e5bbfaf0a43231693882594c` (PR #496, documentation-only), whose exact-head CI [#50228632997](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/50228632997) and Release Candidate [#50228633078](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/50228633078) both succeeded. PR #497 delivered the reconciliation at merge commit `6dbbc41b73753f0902a59cd509277c12e85b6623`; its post-merge CI and Release Candidate evidence is recorded in the latest reconciliation section below. The complete branch inventory after PR #497 contained only protected `main` (page 1: one ref; page 2: zero refs, no continuation), and the open-PR inventory was zero. No non-default branch remains to transfer, merge, or delete.

## Latest live reconciliation — 2026-12-18

- This reconciliation closes Issue #493's remaining documentation gap: distinguish the PR #495 implementation baseline from the later PR #496 documentation head, and attach post-merge CI/Release Candidate evidence to the exact live `main` SHA.
- PR #497 merged this reconciliation at `6dbbc41b73753f0902a59cd509277c12e85b6623`. Its exact-head PR CI [#50239391444](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/50239391444) and isolated benchmark-image build [#50239391470](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/50239391470) both succeeded. Post-merge CI [#50239522475](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/50239522475) and Release Candidate [#50239522593](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/50239522593) are the terminal main-branch verification runs for that merge.
- PR #490 merged the Gateway consumer skill and repository configuration pin to Gateway version `0.1.0`, source SHA `607366b237f4cce3cc1905eeef4d584440a488ad`. Its capability-routing update documents the guarded GH-005 branch deletion contract, GH-019 Environment create/update/delete preconditions, and GH-025 fixed `NEW_WORK_PAUSED` process flag.
- PR #492 then corrected the consumer pin to Gateway version `0.1.1-rc.1`, source SHA `8aaf71fd9bdbef1464c23f9057afc19cbfd6e281`. This is the current immutable pin; do not revert to the prior `0.1.0` source.
- PR #495's implementation baseline `46b1ba36f3150cd3a2c08a37868a5b85e9c49fd7` passed CI [#50228047131](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/50228047131) and Release Candidate [#50228047144](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/50228047144). The later documentation-only PR #496 advanced protected `main` to `d9b800203a4f8799e5bbfaf0a43231693882594c`; exact-head CI [#50228632997](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/50228632997) and Release Candidate [#50228633078](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/50228633078) both succeeded on that head.
- Complete branch search returned only protected `main`; open-PR search returned zero. There are no branch-specific changes to replay and no obsolete refs to delete.
- External evidence gates remain unchanged: #31 requires an independent maintainer review before regression enforcement; #75 remains NO-GO for global retail calibration; #120 remains open for genuinely new rights-cleared full-chain evidence; #486 requires the owner to configure `DATAVERSE_API_TOKEN` securely before the metadata-only workflow can be dispatched. #73 remains optional and non-blocking.
- No dataset file was downloaded, no data licence or access right was inferred, no acceptance threshold was weakened, and no global calibration correction or regression gate was enabled.


## Latest execution checkpoint — 2026-12-17 (Fashion Retail Dataverse follow-up)

- User authorized acceptance of Harvard Dataverse API/general terms for public metadata retrieval. This authorization is limited to the API metadata lookup; it does not grant rights to download or reuse dataset files, and no dataset-specific licence is assumed.
- PR #487 merged through the normal squash-PR path at protected `main` SHA `5d3051213ed12ed9555712f4b1adb7bfd13c56c5`. It adds a metadata-only qualification script, exact persistent-identifier validation, file-manifest/restriction/format extraction, unit tests, a dedicated workflow, manual dispatch, and optional `DATAVERSE_API_TOKEN` support. The token is sent only to Harvard Dataverse dataset and unpublished-content search endpoints; doi.org and DataCite never receive it. No raw files are downloaded.
- Publisher PDF page 1 visually appears to show `10.7910/DVN/PZC0N9` (digit zero), while text extraction renders the ambiguous glyph as O. Both variants were tested: the zero variant returned HTTP 401 from the native endpoint; the letter-O variant returned HTTP 404. The zero variant is the working primary identifier, but the visual glyph should remain noted as an ambiguity until an authenticated record confirms it.
- PR #487's script and tests now use the visually supported zero variant, probe public search by DOI/article DOI/title, and query DOI resolution and DataCite independently. Optional `DATAVERSE_API_TOKEN` support is implemented for the Harvard Dataverse dataset and search endpoints only; it is never sent to doi.org or DataCite.
- Corrected-variant run [#50079228923](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/50079228923) passed code tests but tested the letter-O variant and received HTTP 404. The zero variant returned HTTP 401 with `User :guest is not permitted to perform requested action`. Dataverse's Search API documentation says unpublished-content searches require an API token. The multi-route probe [#50079532300](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/50079532300) was cancelled after exceeding the initial lookup window; [#50079733064](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/50079733064) was superseded. Metadata workflow [#50080280344](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/50080280344) completed and uploaded artifact #17130016460: native endpoint HTTP 401; all three anonymous Dataverse search queries timed out; doi.org and DataCite returned HTTP 404. No version, manifest, licence, or restrictions were retrieved. This is consistent with a private/unpublished record or an unregistered/incorrect DOI; it does not prove which. Owner must configure `DATAVERSE_API_TOKEN` as a repository secret before manual workflow dispatch; see [Issue #486](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/486).
- [Issue #486](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/486) tracks the owner action to configure `DATAVERSE_API_TOKEN` securely. The token is sent only to Harvard Dataverse for dataset and unpublished-content search requests; never disclose its value in issues, PRs, chat, commits, or logs. Manual workflow dispatch is available after the secret is configured.
- The workflow retains only a metadata report artifact for 14 days. No dataset files are downloaded and no dataset-specific reuse permission is inferred from API-term acceptance or the article licence.
- Until the metadata report is reviewed, the Fashion Retail source remains an unqualified #75 candidate. Per-series 614-day coverage, missingness, SKU/store continuity, stockout semantics, and inferred-sales bias still require raw-file review after rights are established. The source cannot satisfy #120's PO/physical-receipt/realized-lead-time evidence gate.
- No thresholds, holdouts, acceptance criteria, or production correction were changed.

## Latest execution checkpoint — 2026-12-17

- The Sweeney (2015) Shanghai retailer source was already candidate #5; a detailed re-check is recorded in [Issue #120](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/120#issuecomment-7808936666). PR #482 briefly appended a duplicate register section, and PR #483 removed it, preserving the original single row and the 20-record inventory. Both PRs followed the normal squash-merge path; both topic branches were automatically deleted.
- PR #482 exact-head CI [#50074535518](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/50074535518) and isolated benchmark-image build [#50074535490](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/50074535490) succeeded; its post-merge CI [#50075045992](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/50075045992) and Release Candidate [#50075045899](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/50075045899) succeeded on merge SHA `1e2910d7019c15f275731044d9ef7328c78a6d20`.
- PR #483 exact-head PR gate [#50075219060](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/50075219060) and isolated benchmark-image build [#50075219594](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/50075219594) succeeded; its post-merge CI [#50075491776](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/50075491776) and Release Candidate [#50075491708](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/50075491708) succeeded on exact main SHA `626b37b692e81fb445b2ae9e0a2d8d38ac21966a`.
- The new #75 lead, *The Resilience of Fashion Retail Stores* (2025; Harvard Dataverse DOI `10.7910/DVN/PZCON9`), is recorded in [Issue #75](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/75#issuecomment-7809013057) for raw-file/per-series qualification only. The paper describes 630 collection days of web-scraped inventory and sales inferred from inventory changes. Dataverse files, version, licence, and per-series chronology remain unverified; it has no PO/physical-receipt/realized-lead-time chain. Do not treat it as accepted independent replication or #120 evidence.
- The Sweeney candidate #5 remains a non-public academic lead: its underlying retailer files and reuse rights are unavailable, and inventory/sales span only seven months. Additional synthetic-source and unlicensed/unprovenanced CSV screens are recorded in [Issue #120](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/120); none changes the full-chain acceptance decision.
- Open evidence gates remain unchanged: #31 requires an independent maintainer review before regression enforcement; #73 is optional owner-controlled live ERPNext validation; #75 remains NO-GO pending qualifying independent outcome data; #120 remains NO-GO pending public, rights-cleared full-chain evidence. Global correction remains disabled.
- Terminal read-back confirms only protected `main` remains and there are zero open PRs. No implementation code, thresholds, or acceptance criteria changed in PRs #482–#483.

## Latest execution checkpoint — 2026-12-16

- PR #473 (`docs/issue-120-hf-setc-row-audit`) merged through the normal protected PR path at `80fbef48c79a784b4f72c26a1ec779cc06a00367`; the branch was automatically deleted.
- The row-level Set C audit is recorded in `docs/benchmarks/retail-dataset-candidate-register.md`. It confirms that Set C is a derivative of the existing Zenodo source, not independent replication; sparse per-series coverage, audit-flagged zero balances, null receipt-recency values, and missing PO/physical-receipt/supplier/realized-lead-time fields prevent acceptance.
- Exact post-merge CI [#49743302183](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/49743302183) and Release Candidate [#49743302219](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/49743302219) both succeeded.
- At the PR #473 merge checkpoint, live read-back contained only protected `main` and zero open PRs; no unmerged branch work remained to transfer, merge, or delete. The subsequent roadmap reconciliation was delivered through PR #475, merged at `9c50d4921ec34b57483e6a3694a04358049e004a`.
- Remaining work is evidence-gated rather than repository implementation: #31 needs an independent maintainer review; #75/#120 need genuinely independent, rights-cleared observed retail evidence; #73 is optional and requires owner-controlled ERPNext access. Keep global calibration correction disabled and do not weaken thresholds or substitute synthetic/derived data.

## Current milestone status

- **Confirmatory MLForecast research gate (#402): COMPLETE — retain research-only status.** The UCI Electricity and Online Retail comparisons, deterministic cold-start evaluation, and isolated resource measurement do not establish consistent superiority. Keep MLForecast optional and experimental; do not change production defaults.
- **Branch lifecycle: COMPLETE at the current checkpoint.** PR #470 merged through the normal protected PR path at `e7a8c800cc02c1a3551725f0e9b8d2e4450b6e4c`; only protected `main` remains and there are zero open PRs.
- **Promotion causal analysis (#377): COMPLETE for repository-owned protocol and synthetic implementation.** PR #449 established the design contract; PR #468 added the predeclared DiD sensitivity grid; PR #469 implemented matching diagnostics; PR #470 implemented frozen category membership, separate SKU/category units/revenue/contribution-margin estimands, and purchase pull-forward/washout with retained replenishment-cycle rationale. Issues #377, #452, #455, #456, and #457 are closed. Synthetic validation does not authorize real-campaign causal claims.
- **Performance calibration (#31): OPEN — independent maintainer review required.** The compatible Parquet follow-up and canonical ten-run baseline are recorded. Keep regression enforcement disabled until a genuinely independent maintainer review is recorded.
- **Retail stock-out replication and full-chain evidence (#75/#120): OPEN — NO-GO.** The 2025 *Resilience of Fashion Retail Stores* replication-data DOI is the newest #75 lead, but its Dataverse file manifest, exact licence, and per-series chronology remain unverified; its sales are inferred from inventory changes. It cannot satisfy #120 because it has no supplier PO/physical-receipt/realized-lead-time chain. Dryad Avlijas remains an unqualified stock-out lead; BPI Challenge 2019 remains a purchase-to-pay process-event supplement only. No candidate satisfies the independent retail outcome and full-chain gates. Keep global correction disabled.
- **ERPNext live validation (#73): OPTIONAL and non-blocking.** It remains owner-controlled and requires a disposable synthetic-only site and protected read-only credentials; it is not a release blocker.
- **Roadmap coordination (#369): CLOSED.** The RFS/shared-product boundary and stage decisions are recorded; external evidence gates remain tracked independently in #31, #73, #75, and #120.
- **Post-merge verification (#466): COMPLETE.** On exact main SHA `e7a8c800cc02c1a3551725f0e9b8d2e4450b6e4c`, CI [#49739309121](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/49739309121), Release candidate [#49739309075](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/49739309075), external acceptance image [#49739309082](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/49739309082), and UCI benchmark [#49739309256](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/49739309256) all succeeded. The immutable reference image was published and verified as `ghcr.io/mojtaba-arvin/demand-forecast-kit-reference-runner@sha256:c33bcbd5105ceabefe07b72480cfd678f59e4a273d44cbed72d531a32941be03`; release [reference-image-e7a8c800cc02c1a3551725f0e9b8d2e4450b6e4c](https://github.com/mojtaba-arvin/demand-forecast-kit/releases/tag/reference-image-e7a8c800cc02c1a3551725f0e9b8d2e4450b6e4c) records the artifact. Issue #466 is closed after terminal read-back.

## Branch-lifecycle status

- PR #470 (`feat/issue-456-promotion-outcome-contract`) merged through the normal PR path. Exact PR head: `9fef5c9d8709723d86e137fae9de25cc264f4d99`; merge commit and new protected `main`: `e7a8c800cc02c1a3551725f0e9b8d2e4450b6e4c`.
- The roadmap reconciliation was delivered in [PR #471](https://github.com/mojtaba-arvin/demand-forecast-kit/pull/471) from `docs/issue-470-roadmap-checkpoint`, merged at `28ab48aa8cc742a4215ca3a103b9e859d0aff751`. The consumed documentation branch was automatically deleted; post-merge inventory returned to protected `main` only with zero open PRs.
- Exact-head CI [#49738831796](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/49738831796), including the aggregate PR gate, passed. Ruff lint/format, Pyright, full pytest/coverage, synthetic evaluation, REUSE, Restic backup/restore, distribution build/install, and commit/branch policies all passed.
- Exact-head UCI real-data benchmark [#49738831966](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/49738831966) passed, including dataset acquisition, forecast-to-inventory pipeline, calibration benchmark, reproducible report, and global MLForecast comparison. This benchmark does not change #75's evidence decision.
- Exact-head external acceptance image [#49738831915](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/49738831915) built and passed its runtime smoke; publishing was correctly skipped for the PR event. Reproducible benchmark image [#49738832094](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/49738832094) succeeded.
- Live read-back after merge confirms the complete branch collection contains only protected `main` at the merge SHA and the open-PR collection is empty. The consumed feature branch was automatically deleted; no branch remains to transfer, merge, archive, or delete.
- Post-merge Actions on exact main SHA `e7a8c800cc02c1a3551725f0e9b8d2e4450b6e4c` all succeeded: CI [#49739309121](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/49739309121), Release candidate [#49739309075](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/49739309075), external acceptance image [#49739309082](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/49739309082), and UCI benchmark [#49739309256](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/49739309256). The reference OCI image was published at digest `sha256:c33bcbd5105ceabefe07b72480cfd678f59e4a273d44cbed72d531a32941be03` and its GitHub Release is linked above.
- No direct write to protected `main`, force-push, history rewrite, required-check bypass, or protection weakening occurred.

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
   - The one-hour `steady` profile is complete: run [#49062528046](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/49062528046) passed 360,000/360,000 HTTP 200 over one hour at 100 rps, with zero failed requests, p95 3.499 ms and p99 4.718 ms. API restart and Worker stale/recovery checks also passed; artifact #16656731200 preserves provenance and telemetry.
   - The `faults` profile is complete on main SHA `5a811e845e8dd5ebb4bd50c6409bba9cc426abaa`: run [#49113472121](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/49113472121) passed durable scheduled-job crash/retry idempotency (exit 86 after persistence, same run/artifact on retry, one forecast-run row, expired+completed lease history, lease cleared), SQLite busy/locked detection and recovery (`database is locked`, one busy error, successful write after release), artifact-store 503/200 outage recovery, and bounded 16-MiB tmpfs disk-full recovery (ENOSPC errno 28, no partial temp files, successful write/read after space recovery). Artifact #16675144983; ZIP SHA-256 `19559b92ab5608a84539493372f52e22c128fbfc4c57439486cf421ba7bec3ed`.
   - The diagnostic `stress` profile is complete on the same exact main SHA: run [#49114451741](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/49114451741) passed 60,000/60,000 HTTP 200 over 300 seconds at 200 rps with concurrency 16, zero failed requests, p95 1.722 ms, p99 1.819 ms and max 4.905 ms. The 4-vCPU GitHub-hosted runner recorded 61 host samples (CPU p95/max 11.77%/11.79%; memory p95/max 6.59%/6.60%); API restart recovered in two attempts and Worker stale detection/recovery passed. The fixture is synthetic (10,000 series, one tenant/warehouse); artifact #16676274191 ZIP SHA-256 `380de6154a1848902cf2c3ac3cb3a93b4de6dcb49663b5c19cf3c0db2a151ff9`. `thresholds_enforced=false`; this is diagnostic runner evidence only, not a production-capacity or SLO claim.
   - All mandatory #205 Actions drills are complete. The 24-hour soak remains optional; no separate native Linux host or external service is required. Close #205 as completed; preserve candidate objectives as unenforced.
   - Preserve source/image identity, runner/kernel/CPU/memory, workload parameters, machine-readable artifacts, percentiles, and restart/recovery observations. The 24-hour soak is optional; candidate objectives remain unenforced.

4. **GitHub-hosted performance calibration (#123 → #31).**
   - **Baseline complete:** thirty-three successful runs were screened across six CPU cohorts; ten AMD EPYC 7763 runs form the selected cohort. The canonical baseline is `benchmarks/baselines/github-hosted-epyc-7763-2026-12-12.json` (PR #323), with manifest, internal comparison, raw checksums, and follow-up records in `docs/benchmarks/calibration/2026-12-12/` (PR #322).
   - **Compatible follow-up complete:** PR #341 pins the canonical `python:3.13-slim` base-image digest and all 87 dependency versions, and adds immutable `source_ref` dispatch. Gateway run #49126466371 measured the exact source tag/workload/seed on AMD EPYC 7763 / 4 vCPU, with exact memory, OS/kernel, Python 3.13.18, image digest, and dependency cohort. Its 10M-row Parquet median is 2.286884778 s, 1.8040% below the 2.328898798 s baseline and inside the 10.9139% robust tolerance. The original +15.555% in-sample observation was not reproduced; four incompatible follow-ups remain recorded and excluded from comparison.
   - **Only remaining action:** independent maintainer review of the outlier and compatible follow-up. Keep the observation visible, do not widen tolerance, and leave regression enforcement disabled until that review is recorded. Issue #31 remains open for this review only.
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

## Branch-lifecycle snapshot — 2026-12-13 (post PR #336 merge, PR #337 preparation)

The protected default branch `main` is at `0425c4641aeb64a5a098824fde82f2f19348221a`. Post-merge CI #49112400557 and Release candidate #49112400588 both completed successfully on this exact SHA. The latest UCI Online Retail benchmark #49110626571 remains tied to the prior main SHA `690fc7f170691392aa539e13501efe73a5097d23`. The immutable benchmark source tag `benchmark-reference-2026-12-12` remains pinned to `5d7606121ea72d739f4c770eacad8b9fec5063da`.

At PR #337 preparation, the complete live branch inventory contains exactly two refs: protected `main` and active `fix/issue-205-disk-full-permissions`. PR #335 and PR #336 are merged and their head branches were automatically deleted; issue #333 is closed. No other open PR existed when this branch was created. Branch inventory pagination was exhausted. 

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
- Issue #120 remains open for independent, rights-cleared retail dataset qualification. Its Mendeley chronology branch was terminal and no longer carried unique tree content; the remaining #120 work continues on `main`, not on the deleted branch. Issue #31 remains open for independent maintainer review only; its compatible Parquet follow-up is complete. Issue #75 remains NO-GO for global correction until eligible evidence exists.
- The temporary branch for PR #326 is intentionally excluded from the post-migration legacy inventory and will auto-delete after merge. No direct write to protected `main`, force-push, required-check bypass, or weakening of acceptance gates was used.

## Branch-lifecycle snapshot — 2026-12-13 (post PR #337 merge)

The current complete branch inventory contains exactly one ref: protected `main` at `5a811e845e8dd5ebb4bd50c6409bba9cc426abaa`; the API page (`per_page=100`, page 1) is terminal. The open-PR inventory is empty (one page, zero results). PR #337 merged at this SHA and its `fix/issue-205-disk-full-permissions` head ref was automatically deleted; exact lookup of that ref returns authoritative 404. PR #336 and its `test/issue-205-failure-recovery-drills` branch were likewise merged/deleted earlier. All branch/PR workflow runs observed in this reconciliation are terminal. No non-default branch remains to merge, preserve, archive, or delete. No protected default branch was rewritten, no force-push/history rewrite occurred, and no required check was bypassed.

## Branch-lifecycle snapshot — 2026-12-13 (post PR #338 merge)

After PR #338 merged as `1333482e51706bb1308efa29e9e77899443e90f3`, the complete branch inventory again contained exactly one ref: protected `main` at that SHA; the one-page `per_page=100` inventory was terminal. The open-PR inventory was empty. Exact ref lookup for `docs/issue-205-finalize-operations-drills`, `fix/issue-205-disk-full-permissions`, and `test/issue-205-failure-recovery-drills` returned authoritative 404. PR #338's branch was automatically deleted. Post-merge CI #49123997168 and Release candidate #49123997180 both succeeded on the exact merge SHA. No non-default branch remains to merge, preserve, archive, or delete; no default-branch rewrite, force-push, required-check bypass, or protection bypass occurred.

## Branch-lifecycle snapshot — 2026-12-13 (post PR #340 merge, pre PR #341)

Immediately after PR #340 merged at `0400be2229a2360c1571847cd849f4654c916063`, the complete branch inventory contained protected `main` plus the superseded `docs/roadmap-post-pr-338-refresh` ref at `412afe43035adf70dfaccf9a0ce2a5b713c29514`; open PR inventory was empty. PR #340's valid `docs/issue-31-roadmap-refresh` branch was automatically deleted and exact lookup returned 404. PR #339 is closed as superseded; its older docs branch is being retired through Gateway GH-005 request [#5053](https://github.com/mojtaba-arvin/github-agent-gateway/issues/5053) with explicit `DISCARD` because the newer PR #340 content supersedes it. The active PR #341 branch `fix/issue-31-pin-benchmark-dependencies` was created afterward from this main SHA. No protected default branch was rewritten, no force-push occurred, and no required check was bypassed.

## Branch-lifecycle snapshot — 2026-12-13 (after Gateway GH-005 cleanup)

Gateway GH-005 request [#5053](https://github.com/mojtaba-arvin/github-agent-gateway/issues/5053) successfully deleted the superseded `docs/roadmap-post-pr-338-refresh` branch at its precondition SHA `412afe43035adf70dfaccf9a0ce2a5b713c29514`, after independently validating the target and explicit `DISCARD` evidence. The source request is closed; exact lookup of the deleted ref returns 404. PR #339 remains closed as superseded, PR #340 is merged, and PR #340's valid head branch was automatically deleted. The complete current inventory contains protected `main` at `0400be2229a2360c1571847cd849f4654c916063` and the active PR #341 branch `fix/issue-31-pin-benchmark-dependencies` at `4305d51de1f9c4000a83a2e121e3e2771a1081d9`; the only open PR is #341. No default-branch rewrite, force-push, or protection bypass occurred.

## Branch-lifecycle snapshot — 2026-12-13 (post PR #341 merge)

PR #341 merged as `7df4e6382c25d19ed6410449fd7915df8e2fcdd4`; its `fix/issue-31-pin-benchmark-dependencies` branch was automatically deleted and exact ref lookup returned 404. The complete branch inventory now contains exactly one ref: protected `main` at `7df4e6382c25d19ed6410449fd7915df8e2fcdd4`; the one-page inventory is terminal. The open-PR inventory is empty. Post-merge CI #49126150221 and Release candidate #49126150217 succeeded; the pinned-environment smoke and external acceptance image runs #49126150253 and #49126150209 also succeeded. The superseded PR #339 branch was separately deleted through Gateway GH-005 #5053. No default-branch rewrite, force-push, or protection bypass occurred.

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
- PR #331: merge the aggregate rate limiter and capped Actions readiness probe; merged as `8f8d41b85864643e169108c9f94639b296e737fe`.
- PR #337: fix disk-full drill permissions and privileged disposable cleanup; merged as `5a811e845e8dd5ebb4bd50c6409bba9cc426abaa`. Post-merge CI #49113265224 and Release candidate #49113265193 passed on this exact SHA. The Smoke, Steady, Faults, and Stress operational profiles are now complete; run #49114451741 and artifact #16676274191 provide the bounded 200-rps diagnostic result. Issue #205 is complete and closed; candidate thresholds remain unenforced.
- PR #338: finalize the operations evidence, close the completed #205 lane, and reconcile post-PR #337 branch inventory; merged as `1333482e51706bb1308efa29e9e77899443e90f3`. Post-merge CI #49123997168 and Release candidate #49123997180 both succeeded. The only remaining non-blocking performance gate is #31's compatible Parquet follow-up and independent maintainer review.
- PR #340: refresh the roadmap after PR #338 with the second Parquet follow-up classification and current branch lifecycle; merged as `0400be2229a2360c1571847cd849f4654c916063`. Post-merge Release candidate #49124719812 and CI #49124719813 both succeeded.
- PR #341: pin the exact reference image/dependency cohort and add immutable historical `source_ref` workflow support; merged as `7df4e6382c25d19ed6410449fd7915df8e2fcdd4`. Post-merge CI/Release and the pinned-environment smoke passed. Gateway run #49126466371 then produced a compatible three-repeat Parquet follow-up within the calibrated tolerance; independent maintainer review remains outstanding.
- PR #435: add the independent UCI Electricity replication, SKU-level paired resampling and Holm-adjusted primary comparison family; merged as `b2b367307afe84807ffc1c8f9ef76ec7cbceee02`. The confirmatory evidence does not establish a general global-model winner.
- PR #441: define the research-only panel lifecycle, explicit insufficient-history/fallback outcomes, provenance and model-version contract; merged as `95bec508cfd0ac029a6c39583c37a1a245cbf025`.
- PR #442: reconcile the roadmap and branch inventory after the panel lifecycle contract; merged as `590e312270c7aabf6097cbadfcb985e06dae8e5d`.
- PR #445: isolate each MLForecast candidate in a fresh child process, sample current RSS independently, and report timing/termination/serialization evidence; merged as `5020dc68e5e5422c4abae843bfe0b5424b07b79e`. Exact-head CI #49593736062, UCI Online Retail #49593735890 and UCI Electricity #49593735869 succeeded.
- PR #446: add deterministic 1/7/14/30-day cold-start cohorts, eligibility/exclusion accounting, per-fold MASE/WAPE denominators and explicit global-panel/fallback/unavailable outcomes; merged as `f2b136ee36e160a7d85eebfa6810f3e9318efafb`. Exact post-main-sync CI #49595130961 passed; UCI Electricity/cold-start artifact run #49592952667 succeeded.
- PR #332: refresh the post-PR #331 roadmap and operations evidence; squash-merged as `314ffb581474a2e0d79b30986becd29c546aa3f3`.
- PR #285: pure branch/PR inventory reconciliation helper and schema.
- PR #286: non-interactive external-acceptance launcher terminal detection.
- PR #267 merge baseline: `ac44052a27b232b51706acb9d395b6afc6aec18b`.
- External reference image build: workflow run [#48755576684](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/48755576684) succeeded for source `ac44052a27b232b51706acb9d395b6afc6aec18b`. The external image remains an optional pull-only reproducibility artifact; physical-host execution is not required for code-level benchmark acceptance.

See [Data Enablement Adoption Roadmap](data-enablement-roadmap.md), [Single-host operational SLO contract](operations-slo.md), [Retail dataset selection protocol](benchmarks/retail-dataset-selection.md), and [ERPNext reconciliation validation runbook](erpnext-reconciliation-validation.md) for detailed procedures. Issue acceptance criteria remain authoritative for each execution workstream.


## Branch-lifecycle snapshot — 2026-12-13 (post PR #342, before PR #343)

The complete live branch inventory contains exactly one ref: protected `main` at `481f2677327be53956226c200389c42a5f2af8ba`; the one-page `per_page=100` branch response is terminal. The open-PR inventory is empty. PR #342 merged the compatible Parquet follow-up records, refreshed calibration README/checksums and roadmap at this SHA; its head branch was automatically deleted. Exact ref lookup for `docs/issue-31-compatible-followup` confirms absence. No non-default branch remains to merge, preserve, archive, or delete. No protected default branch was rewritten, no force-push/history rewrite occurred, and no required check was bypassed.

## Retail evidence update — Avlijas/Dryad scope clarification

The published Avlijas et al. (2021) article reports 2,318,693 SKU/store/day observations across 85 stores, 95 SKUs and 365 days in 2018. Its perpetual-inventory stock-out outcome is a binary **store-availability** measure: a product is unavailable when no unit is available in the store. The authors explicitly distinguish this from shelf availability. This narrows the candidate's valid use to a separately scoped store-level stock-out/replenishment-outcome replication; it is not shelf-availability evidence and does not establish PO creation, physical receipts, supplier identity, or realized lead times. The article's CC BY 4.0 licence does not establish the Dryad data-file licence. The canonical Dryad DOI record/version, file inventory, README, file-level licence and row-level schema remain unverified; do not mark #120 accepted or download/commit raw data without the issue-scoped rights and privacy checks. The 365-day chronology cannot satisfy #75's frozen 30 non-overlapping holdout windows for 7- and 14-day horizons after training/purge (upper bounds 24 and 12 even before calibration).

Issue #31 now has an explicit independent-maintainer review request, including the canonical ten-run baseline, original outlier, compatible artifact and acceptance boundary. This is a request, not a review or approval; regression enforcement remains disabled until a genuinely independent review is recorded. Issue #120 records the Dryad scope clarification and unresolved publisher-package qualification.


## Branch-lifecycle snapshot — 2026-12-13 (post PR #343)

The live default branch is protected `main` at `cf73ab390e04a7caf90c1828de7338fa3fcfa232`. The complete one-page branch inventory (`per_page=100`) contains only `main`; the independently queried open-PR inventory contains zero PRs. PR #343 merged the Dryad stock-out evidence-scope clarification and roadmap refresh; its head branch was automatically deleted. CI #49128401897 and Release candidate #49128401951 both succeeded on this exact main SHA. The latest Agent task run #49128557871 was skipped by its workflow condition and is not a failed required check. No non-default branch remains to merge, preserve, archive, or delete. No protected default branch was rewritten, no force-push/history rewrite occurred, and no required check was bypassed.

## Historical roadmap gates — post PR #446 (superseded by the 2026-12-16 status above)

- **Issue #31 — performance calibration:** the compatible three-repeat Parquet follow-up is recorded and checksummed. The remaining acceptance item is a genuinely independent maintainer review. Keep regression enforcement disabled until that review is recorded; do not widen tolerance or treat the original in-sample outlier as erased.
- **Issue #120 — independent retail source:** the Avlijas/Dryad article supports only a potential store-level stock-out/replenishment-outcome replication. The canonical Dryad package/version, exact files, README, file-level licence, and row-level schema remain unverified. Do not download, commit, or claim acceptance of raw data until rights, privacy, and schema qualification are complete. This candidate does not satisfy full PO/physical-receipt/realized-lead-time evidence.
- **Issue #75 — retail calibration:** remain NO-GO for global correction. Advance only after rights-cleared row-level evidence satisfies the frozen chronological windows, cohort minima, and independent outcome protocol; keep daily marginal coverage, cumulative lead-time demand, and inventory/service outcomes separate.
- **Issue #73 — live ERPNext validation:** optional and non-blocking. Proceed only with explicit owner confirmation of a disposable synthetic-only site, a dedicated read-only credential delivered through protected secret handling, an independently generated five-resource manifest, and an owner-supervised quiet window. Otherwise preserve the open issue without inventing access or treating it as a release blocker.
- **Issue #377 — promotion causal analysis:** this was the state at the post-PR-#446 checkpoint. It is now complete for repository-owned protocol and synthetic implementation through PRs #449, #468, #469, and #470; external real-campaign evidence remains separate.

Issues #402, #443 and #444 are complete with a research-only decision; the production adoption gate was not met. At that historical checkpoint, external evidence/review qualification and promotion analysis remained. The 2026-12-16 status above supersedes it: repository-owned promotion implementation is complete; only the independent review and external evidence gates remain. No synthetic, sales-only, assumed-lead-time, or inaccessible-source evidence may be promoted to observed full-chain retail validation.



## Branch-lifecycle snapshot — 2026-12-13 (post PR #346)

The protected default branch is `main` at `7395253079aabdd807a3ece3ba7258e1cbd808be`. PR #346 merged the anonymous Dryad DOI metadata qualification workflow and redacted report script by squash merge. Its exact-head CI run #49139934423 and reproducible benchmark reference-image build #49139934443 succeeded. The post-merge CI run #49140141640 was triggered on this exact main SHA and its result is being tracked separately.

The live branch inventory contains protected `main` and one stale non-default ref, `work/dryad-doi-source-inspection` at `a07f9e3fb5991c325c7f7b4514ff60500a2b3d49`. That ref belongs to superseded, unmerged PR #345 and its changes are subsumed by merged PR #346; it contains no remaining unique work. The current connector cannot delete a Git ref, so the stale ref is recorded for cleanup through the branch-delete operation rather than rewritten or force-updated. The successfully merged `feat/issue-120-dryad-metadata-inspection` branch is absent from the live inventory. There are zero open PRs. No protected default branch rewrite, force-push, or required-check bypass occurred.

## Retail source qualification — canonical Dryad API re-check

The bounded, anonymous inspection workflow was run repeatedly for DOI `10.5061/dryad.dr7sqv9x7`:

- Workflow #49139234430 and repeat #49139929650 both completed successfully as inspection jobs.
- The canonical anonymous Dryad dataset metadata endpoint returned HTTP 404. Metadata-only artifact #16687280316 records the stop result.
- No dataset version, file inventory, dataset licence, README, row-level schema, or raw data was retrieved. No credentials or reviewer-share URL was used.
- This is not proof that the dataset does not exist; it means its canonical public API record was not retrievable in the bounded run. Issue #120 records the result and remains open pending a publisher-confirmed public DOI/version or another authorized public metadata route.

Do not infer the Dryad data-file licence from the article's CC BY 4.0 licence, and do not mark the candidate accepted or advance it into empirical replication without the exact package, rights, privacy and schema evidence.

## Remaining roadmap gates — post PR #346

- **Issue #31 — performance calibration:** the compatible three-repeat Parquet follow-up remains recorded and checksummed. A genuinely independent maintainer review is still outstanding. Keep regression enforcement disabled until that review is recorded; do not widen tolerance or treat the original in-sample outlier as erased.
- **Issue #120 — independent retail source:** the Avlijas/Dryad article remains a potential store-level stock-out/outcome source only. Canonical package metadata returned 404 in the anonymous API re-check; exact files, README, dataset licence and row-level schema are unavailable. Full PO/physical-receipt/realized-lead-time evidence remains absent.
- **Issue #75 — retail calibration:** remain NO-GO for global correction. Advance only after rights-cleared row-level independent evidence satisfies frozen chronological windows, cohort minima and the outcome protocol. Keep daily marginal coverage, cumulative lead-time demand, and inventory/service outcomes separate.
- **Issue #73 — live ERPNext validation:** optional and non-blocking. Proceed only after explicit owner confirmation of a disposable synthetic-only site, dedicated read-only credential via protected secret handling, independently generated five-resource manifest, and owner-supervised quiet window.

The current actionable work remains external evidence/review qualification and cleanup of the one stale superseded branch, not unmerged application-code work. No synthetic, sales-only, assumed-lead-time or inaccessible-source evidence may be promoted to observed full-chain retail validation.



## Post-GH-005 stale branch cleanup — 2026-12-13

The superseded `work/dryad-doi-source-inspection` ref was deleted through the qualified central Gateway GH-005 operation after its exact commit was preserved as an annotated, non-release archive tag:

- Deleted branch ref: `refs/heads/work/dryad-doi-source-inspection`
- Previous branch SHA: `a07f9e3fb5991c325c7f7b4514ff60500a2b3d49`
- Archive tag: `archive/branch-lifecycle-2026-12-13/work-dryad-doi-source-inspection-a07f9e3`
- Annotated tag object SHA: `2bc7dc1d120d08e9761d04f711a5d641e2955798`; it targets the exact previous branch commit and explicitly states `Disposition: archive` and `Release: false`.
- Gateway request [#5172](https://github.com/mojtaba-arvin/github-agent-gateway/issues/5172) completed with status `ok` in workflow [#49140928130](https://github.com/mojtaba-arvin/github-agent-gateway/actions/runs/49140928130). The independent lifecycle preflight confirmed complete branch, open-Issue, and active-workflow inventories; no unique content was discarded.
- Read-back verification confirms the archive tag exists at the expected annotated tag-object SHA and the complete branch inventory now contains only protected `main` at `f7eb63fb24444208b32243a4ac7efc6b6e98d055`. The open-PR inventory is empty.
- PR #347's post-merge CI [#49140305165](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/49140305165) and Release candidate [#49140305148](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/49140305148) both succeeded on that exact main SHA.

This supersedes the immediately preceding note that the stale branch remained pending deletion. The archived commit is retained for audit/recovery; it is not a release tag and is not an active development branch.


## Branch-lifecycle and roadmap checkpoint — 2026-12-13 (post PR #350)

PR #350 merged the Issue #349 roadmap baseline reconciliation by squash merge. The protected default branch is now `main` at `868de383a4a6e344aa7178130e844393258f9cba`. Post-merge CI [#49150260523](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/49150260523) and Release candidate [#49150260522](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/49150260522) both completed successfully on that exact SHA. CI passed the applicable Python 3.13 lint, formatting, strict typing, coverage, synthetic end-to-end evaluation, distribution build/install, and Restic backup/restore integration jobs. Release candidate compatibility tests passed on Python 3.13 and 3.14.

The live one-page branch inventory contains exactly the protected `main` ref at this SHA; the open-PR inventory is empty. PR #350's head branch was removed after merge. There are no remaining non-default branches or open PRs to integrate. No direct write to protected `main`, force-push, history rewrite, or required-check bypass occurred.

### Remaining evidence gates — post PR #350

- **Issue #31 — performance calibration:** the ten-run baseline, provenance/checksum manifest, and compatible three-repeat Parquet follow-up are published. The compatible follow-up is within the calibrated tolerance and did not reproduce the original high-side in-sample observation. A genuinely independent maintainer review remains outstanding. Keep regression enforcement disabled; do not widen tolerance or self-approve the baseline.
- **Issue #120 — independent observed retail source:** the bounded anonymous Dryad DOI metadata workflow returned HTTP 404 for the canonical public API record and retrieved no package/version, files, README, file-level licence, or schema; this does not prove the dataset is absent. FreshRetailNet-50K (Dingdong-Inc, CC BY 4.0) was already integrated and evaluated under completed Issue #136: PR #162 merged the adapter/hourly stock-status contract, PR #166 merged the pinned fold-causal comparison, and source diagnostics run #46471809776 verified the immutable dataset revision and both file SHA-256 values. The 1,500-series comparison targets observed sales under censoring (WAPE 32.66% observed-sales-only vs 32.52% published heuristic_imr); it is not latent-demand ground truth or inventory-profit validation. The dataset remains supplementary only: no numeric on-hand snapshots, PO/receipt events, supplier identities, or realized lead times, and 90 days cannot satisfy #75's frozen global-correction protocol. PR #353 corrects the candidate register and this roadmap to restore the missing cross-reference; it does not claim a new dataset acquisition. Continue full-chain qualification only through a publisher-confirmed public metadata route or another authorized rights-cleared source; do not infer fields or promote synthetic/sales-only data.
- **Issue #75 — retail lead-time calibration:** retain NO-GO for global correction. Independent rights-cleared row-level outcome evidence, frozen chronological windows, cohort minima, and the separate full-chain supplier lead-time evidence are still required. Keep daily marginal coverage, cumulative lead-time demand, and inventory/service outcomes as separate evidence lanes.
- **Issue #73 — live ERPNext validation:** repository-owned disposable integration is complete. Live-site validation remains optional and non-blocking, requiring explicit site-owner authorization, a disposable synthetic-only site, a dedicated read-only credential via protected secret handling, a five-resource manifest, and an owner-supervised quiet window.

The current remaining work is independent review and external data/owner evidence qualification, not an unmerged code branch. These gates must not be bypassed by changing thresholds, inventing evidence, or treating optional live validation as a release blocker.


## Post-PR #353 live checkpoint — 2026-12-14

- PR #353 merged through the protected PR path using squash after all required checks, including `PR gate`, completed successfully on head `19c0d52261371551534b0300e96dd5677923b377`. Merge commit and resulting `main` SHA: `61de4bf4e5e89263fae066179f766cdd0f819305`.
- Immediate live read-back confirmed PR #353 is closed/merged, `main` points to the merge SHA, and the temporary PR branch was automatically deleted. Complete current inventories: one branch (`main`), zero open PRs.
- Open repository-owned evidence issues remain #120, #75, #73 and #31. #120 still has no verified public package inventory for Dryad DOI `10.5061/dryad.dr7sqv9x7`; the article's CC BY 4.0 licence is not the dataset file licence. The article reports a 2018 SKU/store/day binary perpetual-inventory stock-out outcome only; this cannot establish numeric on-hand, PO/physical-receipt events or realized supplier lead times, and its 365-day chronology cannot satisfy #75's frozen 30-window requirement at either horizon.
- #31's ten-run baseline, provenance, tolerance and compatible follow-up are complete, but independent maintainer review remains outstanding; regression enforcement stays disabled. #73 remains optional owner-controlled live ERPNext acceptance, not a repository-owned blocker.
- Next actions: continue authorized public-source qualification for #120 and preserve the #75 NO-GO boundary; obtain an independent maintainer review for #31 before enabling any regression gate. Do not invent review approval, relax thresholds, or bypass required checks.

- Branch policy validation: the canonical human-authored branch format is `<type>/issue-<number>-<lowercase-kebab-slug>`; this checkpoint is carried by `docs/issue-354-roadmap-checkpoint` and its validator check must pass before merge.


## Live branch-lifecycle checkpoint — 2026-12-14 (post PR #364)

- Default branch: protected `main`, exact SHA `95984872854cb1ed44e31f47753c081d4dd22c28`.
- Branch inventory: complete first page (`per_page=100`, page 1), one ref total (`main`); no continuation page indicated by the REST collection response.
- Open pull requests: zero, independently confirmed by the repository-scoped open-PR inventory.
- Open Issues: #31 (independent maintainer review of the fixed benchmark cohort), #73 (optional owner-controlled live ERPNext acceptance), #75 (independent retail outcome replication under the frozen evidence protocol), and #120 (new rights-cleared full-chain evidence). Their open state does not imply agent-owned implementation is waiting.
- Post-merge CI #49358081732 and Release candidate #49358081710 both succeeded on the exact default-branch SHA above.
- Disposition: no non-default refs exist, so no branch transfer, merge, archive, or deletion action is applicable. Historical archive tags and evidence remain preserved. No default-branch rewrite, force-push, or protection bypass occurred.
- Repository-owned follow-up: no additional implementation can honestly close #31, #73, #75, or #120 without an independent maintainer review, owner-supplied live-site inputs, or newly qualified external evidence. Existing code, disposable integration tests, and public-source qualification are complete within their recorded boundaries.


## Live branch-lifecycle checkpoint — 2026-12-14 (post PR #365)

- PR #365 (`docs(roadmap): reconcile post-PR-364 state`) merged through the normal squash-PR path after all applicable PR checks succeeded; head `bba8b234f1988fe68148b8111efa8f92229cc89d`, merge commit and resulting protected `main` SHA `b35706e53a4fba3be6d44bd164395720ffd67010`.
- The complete live branch inventory contains only protected `main`; the open-PR inventory is empty. The PR head branch was automatically deleted. No non-default branch remains to merge, transfer, preserve, archive, or delete.
- PR CI #49361006763 and benchmark workflow #49361006565 both completed successfully. Post-merge CI #49361518222 was queued and Release candidate #49361518284 was in progress when this checkpoint was written; terminal results must be read from Actions rather than inferred.
- Remaining open Issues are #31 (independent maintainer review; regression enforcement stays disabled), #73 (optional owner-controlled live ERPNext acceptance; non-blocking), #75 (independent retail outcome replication; retain NO-GO and keep global correction disabled), and #120 (new rights-cleared full-chain retail evidence). No repository-owned implementation is waiting in an unmerged branch; these gates require independent review, owner-supplied inputs, or genuinely qualifying external evidence.
- No default-branch bypass, force-push, or history rewrite occurred.


## Live branch-lifecycle and evidence checkpoint — 2026-12-14 (post PR #366)

- PR #366 corrected the stale post-PR-365 baseline through the normal squash-PR path. Merge commit and protected `main` SHA: `cd7250838b821a7230237f49c25f4e3a8798d161`.
- Exact-head PR checks, including the PR gate and isolated reference benchmark image build, succeeded. Post-merge CI #49361903890 and Release candidate #49361904046 both succeeded on the exact main SHA.
- Live inventory immediately after merge: only protected `main`; zero open PRs. The PR head branch was automatically deleted.
- A new public-source screen of LemeBase Hackathon Retail Sets found no new independent source: its attribution lists previously assessed source families (Mancino synthetic, Mendeley V1, VN2 and Zenodo); Set C/D row counts align with the existing Zenodo/Mendeley records. Its separate test-shop extract is a limited single-shop weekly sales/on-hand signal with shifted dates, randomized article IDs, unclear original lineage and a stock ledger that reconciles on only about 56% of rows. It has no PO/physical-receipt/supplier lead-time chain and does not pass #75.
- #120 remains open for a genuinely rights-cleared full observed chain; #75 remains NO-GO and global correction stays disabled. #31 still requires an independent maintainer review before regression enforcement; #73 remains optional owner-controlled live validation. No evidence or approval was fabricated.
- No repository-owned implementation is waiting in an unmerged branch. No default-branch bypass, force-push or history rewrite occurred.


## Live branch-lifecycle and roadmap checkpoint — 2026-12-15 (post PR #367)

- Live repository metadata confirms protected default branch `main` at exact SHA `f4b182adac3a54fc753f42a58418156f0dd83e95`; the complete branch collection contains one ref and the open-PR collection is empty. The branch inventory query returned the full collection on its first page (100-item page size; no continuation page), and the independent PR query returned zero open PRs.
- PR #367 (`docs(data): qualify LemeBase retail mirror collection`) merged through the normal squash-PR path at `f4b182adac3a54fc753f42a58418156f0dd83e95`; its temporary branch `docs/issue-120-lemebase-mirror-screen` is absent from the complete branch inventory. Exact-head PR CI and performance benchmark runs #49363029651 and #49363029542 succeeded. Post-merge CI #49363249622 and Release candidate #49363249695 succeeded; scheduled benchmark #49367557339 also succeeded on the exact main SHA.
- The LemeBase screen is a qualification update only. It adds no independent full-chain retail source and does not change #120's provenance/rights/PO/physical-receipt/realized-lead-time gate or #75's frozen NO-GO decision.
- Open Issues remain #31 (independent maintainer review of the ten-run benchmark baseline; regression enforcement remains disabled), #73 (optional owner-controlled live ERPNext validation; non-blocking), #75 (independent retail outcome replication under the frozen protocol; global correction remains disabled), and #120 (new rights-cleared full-chain retail evidence). No repository-owned implementation is waiting in an unmerged branch.
- Branch disposition: no non-default branches exist; therefore no merge, transfer, archive, or deletion action is applicable. Historical archive tags and evidence remain preserved. No protected default-branch write, force-push, history rewrite, or required-check bypass occurred.
- Next actions remain evidence/authority-bound: obtain an independent maintainer review for #31; pursue only genuinely new public rights-cleared evidence for #120/#75; and leave #73 optional until the site owner supplies its documented inputs. Do not self-approve, invent external evidence, or relax acceptance gates.


## RFS research and shared-project alignment — 2026-12-15

The original five-stage execution plan was governed by [Issue #369](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/369), now closed after its scope and boundary decisions were recorded. The seven independently testable workstreams are #371 (MLForecast), #372 (MinT conformance), #373 (OR-Tools allocation), #374 (Stockpyl safety stock), #375 (Data-to-Decision fit), #376 (ERP/WMS/MES contracts), and #377 (promotion causality). Stage 1 freezes baselines; Stage 5 integrates accepted results and verifies release evidence. Each child Issue carries its own scope, exclusions, acceptance criteria, verification method, dependencies, and completion boundary.


- Issue #369 records the relevant RFS-008 and #013 findings and the shared-project boundary decisions derived from internal research. The detailed implementation boundary, dataset evidence, open-source candidates and reuse decisions are in [RFS research and shared-project alignment](architecture/rfs-shared-project-alignment.md).
- RFS-008 is the direct product match. RFS-013 is a separate customer-level next-order intelligence problem; its customer-event labels must not be mixed into SKU/location demand series.
- The research confirms that StatsForecast adapters, rolling-origin evaluation, hierarchy construction/MinT reconciliation and FreshRetailNet-50K work are already present. Do not duplicate them. Evaluate optional MLForecast against the current stack and compare MinT with HierarchicalForecast before any replacement.
- Shared-project decision: maintain two independent shared projects. Demand Forecasting & Planning (Demand Forecast Kit) owns forecast execution, evaluation, calibration and replenishment planning. Data-to-Decision Intelligence (Data-to-Decision Copilot) owns bounded read-only analytics, evidence and decision traces; its current public API is not a forecasting or lead-time planning API. Their integration remains optional and contract-gated. Integration & Connector and Optimization & Simulation remain proposed specifications without repositories; Experimentation & Incrementality is only a future fit for causal promotion analysis.
- No dataset rights, source-independence, chronology, physical-receipt or realized-lead-time gate is relaxed. #75 remains NO-GO and #120 remains open.


## Live roadmap and branch-lifecycle checkpoint — 2026-12-16 (post PR #447)

- The current default-branch head observed before this reconciliation is `1f22aabe65c0bd40d3c0c328e731e427e9ac91bc` (PR #447's merge commit). The complete branch inventory was exhausted across both cursor pages: page 1 returned `main` and continuation cursor `MQ`; page 2 returned zero refs and no continuation. The independently queried open-PR inventory returned zero PRs. No non-default branch or open PR remains to transfer, merge, preserve, archive, or delete; there is no authorized deletion target in the current inventory.
- Exact-head push workflows for `1f22aabe65c0bd40d3c0c328e731e427e9ac91bc` completed successfully: CI run [#49596818747](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/49596818747) and Release candidate run [#49596818739](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/49596818739).
- **Stage 2 / P1:** all four evaluations are complete. #371 and #402 retain the MLForecast research-only decision; #372 retains the existing MinT implementation; #373 retains the optional recommendation-only allocator; #374 retains the existing service-quantile default. No unsupported production adoption or performance claim is made.
- **Stage 3 / P2:** both workstreams are complete. #375 explicitly defers runtime integration because no compatible versioned forecast/model API is published; #376's versioned ERP/WMS/MES contracts, fixture adapter, and contract tests are merged. No external service dependency or live-provider acceptance is implied.
- **Stage 4 / P3:** the randomized complete-randomization ITT path is merged through PR #432. The subsequent DiD sensitivity, matching, category portfolio, revenue/margin, and purchase pull-forward/washout slices are complete through PRs #468–#470. Issue #377 and its implementation children are closed. These remain synthetic/design-validated diagnostics; no real-campaign causal-lift claim is made, and associative OLS diagnostics remain associative.
- **Independent gates remain unchanged:** #31 still requires genuinely independent maintainer review before regression enforcement; #73 remains optional and owner-controlled; #75 remains NO-GO for global retail correction; #120 remains open for rights-cleared full-chain observed retail evidence. These are not unmerged code work and must not be bypassed with synthetic, sales-only, or assumed-lead-time evidence.
- PR #447 reconciled the MLForecast research and branch inventory; this checkpoint records the subsequent live state and the completed P1/P2 decisions. No direct write to protected `main`, force-push, history rewrite, required-check bypass, or protection weakening was used.


## Historical Stage 4 implementation boundary — before PRs #468–#470 (superseded)

At this historical checkpoint the randomized complete-randomization ITT estimator was the only implemented path and the DiD/matching/category/pull-forward methods were design-only. This boundary was superseded by PRs #468–#470, which added the corresponding sensitivity, matching, portfolio, revenue/margin, and washout implementations with synthetic tests. Their results remain bounded by declared diagnostics and do not authorize real-campaign causal claims.



## Live roadmap and branch-lifecycle checkpoint — 2026-12-16 (post PR #449)

- PR #449 (quasi-experimental promotion design contract) merged through the normal squash-PR path at `3a90ab0f91e7120e79f0252ed3c1f41119879752`. The merge included the specification in `docs/research/causal-promotion-evaluation.md` and the Stage 4 implementation boundary in this roadmap.
- Exact-head PR gate and isolated reference benchmark build succeeded on PR head `42ad1339c37cc84322643e03474ed2018dffd235`; documentation-only quality, distribution, backup/restore and unrelated benchmark jobs were correctly skipped by the change-scope policy.
- Live read-back after merge confirms protected `main` is the only branch at the merge SHA and the open-PR inventory is empty. PR #449's consumed branch `docs/issue-377-quasi-experimental-design` was automatically deleted. No additional branch deletion or preservation action is applicable.
- Post-merge CI run [#49693667674](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/49693667674) was queued and Release candidate run [#49693667591](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/49693667591) was in progress at checkpoint time; terminal results must be read from Actions and are not inferred here.
- At the PR #449 checkpoint, Issue #377's design gap was resolved but implementation remained open under child #452. That remaining scope was completed by PRs #468–#470; #377, #452, #455, #456, and #457 are now closed.
- Independent gates remain unchanged: #31 requires independent maintainer review before regression enforcement; #73 remains optional and owner-controlled; #75 remains NO-GO for global retail correction; #120 remains open for rights-cleared full-chain observed retail evidence. No synthetic or sales-only evidence is promoted to real-world full-chain validation.
- No direct write to protected `main`, force-push, history rewrite, required-check bypass, or protection weakening occurred.


## Live roadmap and branch-lifecycle checkpoint — 2026-12-16 (post PR #475 and GH-005 retirement)

- PR #475 (`docs(roadmap): record post-PR-473 execution checkpoint`) merged through the normal protected PR path at exact `main` SHA `9c50d4921ec34b57483e6a3694a04358049e004a`.
- The superseded documentation-only ref `docs/roadmap-checkpoint-2026-12-16` at expected SHA `041eb4f0485652924f62f0045434b72b4dc20a12` was retired through Gateway GH-005 request [#7142](https://github.com/mojtaba-arvin/github-agent-gateway/issues/7142). The terminal `gateway-result:v1` reported `status: ok`, `lifecycle_disposition: DISCARD`, and the discarded unique path `docs/roadmap.md`; independent target ref read-back returned HTTP 404. The Gateway's expected-SHA preflight is not an atomic compare-and-delete.
- Complete live branch inventory contains exactly protected `main` at `9c50d4921ec34b57483e6a3694a04358049e004a`; the open-PR inventory contains zero PRs. No non-default branch remains to merge, transfer, preserve, archive, or delete.
- Exact-main CI [#49745436524](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/49745436524) and Release candidate [#49745436506](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/49745436506) both succeeded on this SHA.
- The FreshRetailNet-LT related-source screen is recorded in #75 and #120. It is a same-publisher Dingdong-Inc release with stock-status outcomes but no on-hand, PO, supplier, or physical-receipt chain; it does not qualify as independent replication or #120 full-chain evidence.
- Remaining evidence gates are unchanged: #31 requires an independent maintainer review before regression enforcement; #75 remains NO-GO for global correction; #120 remains open for genuinely new rights-cleared full-chain evidence; #73 remains optional and owner-controlled. No threshold, acceptance criterion, or production claim was weakened.
- No direct write to protected `main`, force-push, history rewrite, required-check bypass, or protection weakening occurred.


## Live roadmap and branch-lifecycle checkpoint — 2026-12-17 (post PR #478)

- PR #478 (`test(performance): verify calibrated workload thresholds`) merged through the normal squash-PR path at exact protected `main` SHA `8e28a7d5fbf9bbcb04b894e1a199269f15efec2a`. Its two-commit head `28c366d159c92c0c2cf686e7177889125bb5fbe8` was two commits ahead of main with no divergence; its only changed file was `tests/test_benchmark_comparison.py` (+39 lines).
- Exact-head PR checks completed successfully: CI run [#49850168950](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/49850168950) and reproducible performance benchmark run [#49850168842](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/49850168842). Combined PR status was success. The tests cover per-workload calibrated tolerance precedence over the generic CLI tolerance, regression classification on either side of the calibrated threshold, and rejection of changed workload fingerprints or seeds.
- The change does not enable CI regression enforcement or change the calibrated baseline. Issue #31 remains open solely for an independent maintainer review; preserve the compatible follow-up evidence and keep enforcement disabled until that review is recorded.
- Terminal live read-back confirms the complete branch collection contains only protected `main` at `8e28a7d5fbf9bbcb04b894e1a199269f15efec2a`, and the open-PR collection is empty. The consumed branch `ci/issue-31-compatible-performance-regression-gate` was automatically deleted after merge. No other branch remains to transfer, merge, or delete.
- Default branch remains `main`. No direct protected-branch write, force-push, history rewrite, required-check bypass, or protection weakening occurred.
- Independent gates remain unchanged: #31 requires independent review; #73 is optional owner-controlled live ERPNext validation and non-blocking; #75 remains NO-GO for global retail calibration; #120 remains open only for genuinely new rights-cleared full-chain retail evidence. No external evidence or approval is fabricated.
- Post-merge workflow discovery for the exact merge SHA returned no push-triggered runs at read time; do not infer post-merge CI/Release success from PR checks. Re-read Actions if a post-merge workflow is expected.
