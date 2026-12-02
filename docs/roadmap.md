# Project roadmap and milestone status

**Status date:** 2026-12-02  
**Status baseline:** `main` at `be922677a2ed9e75ef28b050618d5e1f4f658b62` (PR #193 merge commit), verified on 2026-12-02. Refresh the SHA after any subsequent merge.

This document records implementation boundaries and the next engineering priorities.
A feature is not considered production-ready merely because its unit tests pass.

## Milestone status

| Area | Status | Verified scope and remaining boundary |
| --- | --- | --- |
| Forecasting and rolling-origin evaluation | Implemented | Quantile contracts, baseline/statistical/optional ML adapters, chronological evaluation, leakage-aware model routing, deterministic evaluation artifacts. No universal accuracy claim. |
| Lead-time calibration and inventory evaluation | Implemented; independent retail evidence remains NO-GO | M5 leakage-safe calibration/holdout protocol and explicit machine-readable NO-GO gate are on `main` (PR #107). Zenodo #140 has a reproducible adapter, verified source-file integrity and descriptive diagnostics; business semantics remain unknown. The #180 contact-route investigation closed as not planned because no legitimate public creator route was available. Mendeley original-file qualification is #175. The 16-source candidate register is merged (PR #179). No candidate proves rights-cleared observed sales + on-hand + PO + physical receipt + supplier realized lead time. Keep #120/#75 open and global correction disabled. |
| Model selection and version routing | Implemented | Per-SKU out-of-sample ranking, minimum evidence, strict forecast-origin checks, exact (model_id, model_version) adapter resolution, and explicit fallback. |
| Operational API and local persistence | Alpha; single-host implementation merged | Tenant-scoped API, SQLite operational store, durable scheduler, lease fencing, model-health monitoring, retraining queue, backup/restore CLI, API readiness probes, worker heartbeat/status, Compose profile, encrypted Restic backup/retention scripts, systemd timer, SIGTERM drain and authenticated post-restore smoke checks are implemented. The real off-host backup and independent clean-host restore drill remain external acceptance work in #122; #74 tracks the supported profile. |
| ERPNext integration | Implemented, read-only; live acceptance pending | Independent tenant/warehouse/resource watermarks, bounded overlap, idempotent Bin/Invoice/Purchase Order replay, invoice edit/cancellation reconciliation, stale-source fencing, and operator-triggered double-snapshot reconciliation for hard deletes are merged. Disposable-site provisioning is #121; live validation is #73. |
| Model lifecycle and artifact persistence | Partial | Monitoring, retraining queue, stale-claim fencing, atomic baseline completion, and a content-addressed persistent ModelArtifactRegistry with explicit activation/rollback are implemented. OperationalWorker supports opt-in exact-active-version resolution through explicitly registered media-type loaders; the CLI does not dynamically import plugins. No built-in model-specific trainer is assumed. |
| Replenishment policy lifecycle | Implemented, opt-in single-host control plane | Tenant-scoped immutable Newsvendor definitions, SHA-256 identity, CAS activation, explicit rollback, append-only history, and worker enforcement/audit are implemented. Policy ranking remains advisory; no automatic promotion. SQLite is single-host. |
| Performance regression calibration | Harness implemented; hardware calibration deferred | PR #118 adds repeated samples, runner identity/environment provenance and per-workload dispersion. #31 remains open only for calibration/gate activation; #123 tracks the dedicated Linux x64 runner and ten independent runs. Do not substitute GitHub-hosted timings or enable an uncalibrated gate. |

## Current execution waves (2026-12-02)

The pre-refresh live-state snapshot (before creating this documentation PR) found **13 open issues, 0 open pull requests, and only the `main` remote branch**. PR #183 was superseded (closed without merge) by PR #184; PRs #184 and #185 both merged. The SQLite migration fix #176 was delivered by PR #178, and the 16-source register #173 by PR #179. Issue #180 was closed as not planned because no legitimate public contact route for the Zenodo creator could be established; #140 remains open with source semantics unknown. PR #187 merged and closed #186. PR #190 delivered the documentation-only CI optimization and closed #188; PR #192 verified that docs-only PRs skip Python quality, package build, and Restic/systemd integration while branch, commit, classifier and aggregate-gate checks still pass. PR #193 closed SQLite connections in test contexts and closed #191. Its exact-head CI run #1827 and optional API integration run #226 both completed successfully. No issue-specific implementation branch was waiting to merge; this roadmap-only refresh is tracked separately in PR #195. The following workstreams can progress independently:

| Wave | Parallel work | Dependency / exit condition |
| --- | --- | --- |
| A — empirical retail evidence | #175 (Mendeley original-file qualification), #172 (Shanghai archive access), #181 (MIT CTL data access), #182 (grocery research-data access), #140 (supplementary Zenodo diagnostics) | Each remaining source/contact lead is independent. #180 was closed as not planned because Zenodo provides no public creator contact route; its field semantics remain unknown in #140. #120 is the parent acceptance gate; #75 remains NO-GO until a rights-cleared independent dataset meets its full observed-stock/PO/physical-receipt/supplier-lead-time and chronology criteria. Do not count Mendeley and Zenodo as independent until lineage and row overlap are resolved. |
| B — deployment acceptance | #121 (disposable ERPNext site) and #122 (off-host backup + clean-host restore) | #121 supplies the environment for #73; #122 supplies the real recovery evidence for #74. These are separate deployment exercises. Implementation is merged; live external acceptance is still open. |
| C — performance acceptance | #123 (reference runner + ten runs) | Supplies the fixed-environment artifacts needed by #31. Keep enforcement disabled until variance supports a justified threshold. |

No implementation-only PR is currently waiting to merge. Public contact routes have been identified and recorded in comments on #172, #181 and #182; those inquiries have **not** been sent and must not be described as attempts. Do not close evidence issues from merged code, simulated fixtures, public thesis descriptions, or unverified contact routes. If an access lead has no legitimate contact route or the owner declines, record that outcome and close only that lead under its explicit fallback criteria; do not weaken #120/#75.

## Non-negotiable correctness boundaries

1. Never sum marginal daily forecast quantiles to create cumulative lead-time demand quantiles. Inventory decisions require a separately validated cumulative lead-time distribution.
2. A successful training callback or lower validation MAE does not activate a model. Candidate registration, evaluation evidence, explicit activation, and rollback are separate steps.
3. Model artifacts are opaque bytes. The registry does not unpickle, import, or execute them. A deployment must supply a reviewed loader for its artifact media type.
4. The artifact registry and operational SQLite stores are single-host components. Do not describe them as distributed coordination or multi-host SaaS infrastructure.
5. ERPNext remains read-only. Incremental sync cannot detect hard deletes; the explicit operator-triggered full-snapshot reconciliation handles that case. SQLite watermarks are not distributed locks.
6. Synthetic smoke reports prove implementation plumbing, not forecast quality, customer savings, or business impact.
7. Do not tune calibration parameters on the same chronological holdout used to report their performance.
8. Cross-domain electricity results are forecasting evidence only; never use them as retail SKU, inventory-cost, or replenishment-service evidence.

## Next engineering priorities

1. **Extend independent retail evidence (Issue #75).** The M5/Walmart runner supports training-only 7/14-day calibration and a final 28-day chronological demand holdout, but its stock/cost policy comparison is synthetic. PR #89 inspected the original Zenodo record (DOI 10.5281/zenodo.19784493): 491,857 daily store-product rows, 29 stores, 338 products, 851 observed series, and inventory/receipt/return/audit fields. The source does not identify the retailer or collection method; `QTY_ON_HAND`/`LATEST_OH_QTY` semantics and return codes need validation, and no PO/receipt quantities or supplier lead times are present. Next: validate daily stock-snapshot semantics and gross/net demand treatment, then implement a stock-aware descriptive/evaluation adapter only if the evidence supports it. Do not call this independent-retailer replication or an empirical replenishment backtest yet; keep global correction disabled.
2. **Validate ERPNext full reconciliation in a representative deployment (Issue #73).** The explicit double-snapshot operator command is implemented; exercise it against a real ERPNext test site, confirm pagination/permissions, and retain the read-only boundary.
3. **Advance operational readiness (Issue #74).** PR #72/#77 provide local SQLite backup/restore and API probes. PR #79/#80/#82 provide tenant-scoped heartbeat/isolation tests, a constrained Compose profile, encrypted Restic backup/restore, retention, and systemd scheduling. PR #87 adds a real Restic CLI round-trip in CI, graceful SIGTERM job drain, and an authenticated post-restore API/worker smoke script. Next run the documented drill on an independent host with a real off-host repository, installed systemd timer, and actual container/API/worker startup.
4. **Resume Issue #31 after external host provisioning.** Collect 10 independent full-profile artifacts on one fixed Linux x64 runner, characterize variance, and enable only an environment-matched threshold justified by the measured distribution.

See [versioned replenishment policies](policy-lifecycle.md) for validation, activation, rollback, and worker enforcement. See the [retail dataset selection protocol](benchmarks/retail-dataset-selection.md), [UCI retail benchmark](benchmarks/uci-online-retail.md), and [independent electricity benchmark](benchmarks/uci-electricity-load.md) for dataset-specific protocols and evidence.

## Recent verified delivery

- PR #106: supported single-host deployment/recovery implementation and local verification; live off-host recovery remains #122.
- PR #107: leakage-safe retail evaluation protocol and explicit NO-GO gate; independent evidence remains #120/#75.
- PR #113: fail-closed ERPNext full-snapshot reconciliation; live acceptance remains #121/#73.
- PR #118: repeated benchmark samples and environment/dispersion provenance; external calibration remains #123/#31.
- PR #171: Zenodo source-lineage/unknowns audit; unresolved semantics remain in #140. The follow-up contact-route lead #180 was closed as not planned on 2026-12-02 because no legitimate public creator contact route was available.
- PR #178: serialized concurrent SQLite schema migrations for #176.
- PR #179: 16-source retail dataset candidate register; #173 is closed.
- PR #184: refreshed roadmap, live issue waves and acceptance boundaries; PR #183 was superseded.
- PR #185: clarified the single-host implementation versus independent recovery-drill boundary.
- PR #187: refreshed this roadmap's baseline and execution-wave status; merged and closed #186.
- PR #190: adds conservative docs-only CI classification and skips runtime-heavy jobs only for verified documentation-only changes; closes #188.
- PR #192: verifies the docs-only path on a real pull request; classifier and `PR gate` passed, with Python quality, package build, and Restic/systemd integration correctly skipped.
- PR #193: deterministically closes SQLite test connections to remove Python 3.13 ResourceWarnings; exact-head CI #1827 and optional API integration #226 passed; closes #191.
- PR #195: refreshes this roadmap against the post-PR-193 repository state; documentation-only.

- PR #49: retraining claim fencing and atomic baseline completion.
- PR #50: ERPNext warehouse/Bin pagination.
- PR #51: exact model-version adapter routing.
- PR #52: scheduled-job lease fencing.
- PR #53: bounded ERPNext retries.
- PR #54: persistent model artifacts, evaluation digests, explicit activation/rollback, and immutable activation history.
- PR #62: active model artifact resolution in the operational worker and tenant-scoped versioned replenishment policy lifecycle.
- PR #67: incremental ERPNext sync with per-resource watermarks, overlap replay, invoice correction/cancellation reconciliation, and purchase-order cancellation.
- PR #70: independent UCI Electricity benchmark provenance and Issue #31 deferral decision.
- PR #71: operator-triggered ERPNext full reconciliation for hard-deleted Bin, Sales Invoice, and Purchase Order records (ADR 0013).
- PR #72: SQLite online backup, integrity verification, and controlled restore CLI (ADR 0014).
- PR #77: explicit API liveness and dependency readiness probes (ADR 0015).
- PR #78: UCI Online Retail II prequential 7/14-day lead-time calibration diagnostics; real-data benchmark run #45633743983 completed successfully.
- PR #80: single-host Compose deployment, encrypted Restic full-state backup/restore scripts, retention, and systemd daily backup timer (ADR 0017).
- PR #81: deterministic M5/Walmart local-file preprocessing adapter with source SHA-256 provenance and frozen item/store cohorts; no raw Kaggle data is stored in the repository.
- PR #79: tenant-scoped worker heartbeat/status, stale-heartbeat detection, graceful shutdown, and expanded tenant-isolation regression tests (ADR 0016).
- PR #82: CI validation of compose.yaml against .env.example when Docker Compose is available.
- PR #83/#84: change-aware UCI Online Retail benchmark gating, including merge-base detection for work branches.
- PR #85: merge-base-aware gating for the independent UCI Online Retail II benchmark.
- PR #86: M5/Walmart prequential 7/14-day calibration and chronological 28-day demand holdout runner; no M5 data result is claimed and inventory/cost policy inputs remain synthetic.
- PR #87: Restic backup/restore round-trip integration test, graceful SIGTERM worker shutdown, and authenticated post-restore API/worker smoke check. The CI drill uses a local encrypted Restic repository and mocked Compose control plane; it does not replace an independent-host recovery exercise.
- PR #88: retail dataset selection protocol separating demand-only evidence from stock-aware diagnostics and empirical replenishment evaluation.
- PR #89: reproducible Zenodo source inspection with verified MD5/SHA-256 provenance and schema/series/stock/return diagnostics. Source data is temporary-only; no forecasting or replenishment result is claimed.
- PR #90: CSV empty-field normalization to null, streaming delimiter sampling, and tests for CSV/Parquet missing-value parity and source diagnostics.
- PR #91: CI validation of the systemd backup service and timer with `systemd-analyze verify`; this validates unit configuration, not host-level scheduling or off-host recovery.

## Issue #31 deferral decision

The reference-runner calibration task is deliberately deferred, not treated as a release blocker. Continue feature development, dataset evaluation, and correctness work on GitHub-hosted CI. The performance comparator stays informational and no machine-specific regression gate is enabled. When a stable Linux x64 host becomes available, resume the issue's original acceptance criteria without substituting mismatched hosted-runner measurements.

