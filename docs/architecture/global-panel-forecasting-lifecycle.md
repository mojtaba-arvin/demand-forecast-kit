# Global panel forecasting lifecycle and fallback contract

**Status:** research proposal for Issue #402; not a production integration approval.
**Decision boundary:** MLForecast remains an optional research dependency. The existing per-series `ForecastAdapter` contract and production defaults do not change.

## 1. Scope and invariants

A global panel model is a separate execution mode, not a drop-in per-series adapter. It learns shared parameters from multiple series and therefore has a panel-level fit boundary.

The following invariants are mandatory for any future implementation:

1. **Panel membership is explicit and reproducible.** Persist the ordered series identifiers, cohort assignment, eligibility reasons, snapshot fingerprint, and selection protocol with every evaluation or model artifact. Cohorts and membership must be frozen using data available at the training cutoff only.
2. **One origin, one information boundary.** Every panel fit receives only observations timestamped at or before that origin. Future targets, post-origin revisions, and features without an availability timestamp are excluded. All compared models use the same origin and horizon.
3. **Fit scope is panel-wide.** A model instance is fit once for the eligible panel at a given origin (or production retraining snapshot), not once per requested series. Prediction requests may select a subset of already-fitted panel members but cannot silently refit or expand the training panel.
4. **No implicit cross-tenant pooling.** A panel is tenant-scoped unless a separately reviewed data-governance contract explicitly authorizes cross-tenant training, retention, and deletion semantics.
5. **No silent model substitution.** A global-model failure, missing optional dependency, unsupported series, or cold-start case must produce an explicit routing/fallback outcome. It must not be reported as a successful global prediction.
6. **Optionality is preserved.** Base installation and existing per-series adapters remain usable without MLForecast, LightGBM, or panel-specific extras.

## 2. Lifecycle

### 2.1 Qualification and panel construction

Before fitting, validate canonical `series_id`, `timestamp`, and `demand` history; uniqueness and chronology; complete calendar requirements; minimum history; and panel cardinality. Record each series as eligible, excluded, or insufficient-history with a stable reason code.

The current UCI Electricity and Online Retail research protocols use long initial windows (365 and 180 days respectively). They do not characterize 1–30 day cold-start behavior. Do not extrapolate their results to short-history series.

### 2.2 Fit and predict

For each rolling origin:

- construct the training panel strictly through the origin;
- instantiate a fresh model/forecaster for that fit;
- fit only on the frozen eligible panel;
- predict the declared horizon for the declared series set;
- validate prediction keys, cardinality, timestamps, finiteness, and non-negative demand policy before scoring;
- retain per-origin fit/predict duration and failures separately.

The research implementation currently follows the fresh-forecaster-per-origin pattern in `evals/run_mlforecast_panel_comparison.py`. That is evaluation code, not a persisted production lifecycle.

### 2.3 Artifact identity and serialization

Any future persisted panel artifact must bind at minimum:

- artifact schema version and immutable content digest;
- model family and model version;
- MLForecast, LightGBM, Python, and relevant numerical-library versions;
- training dataset fingerprint and ordered panel membership;
- cohort/eligibility protocol version;
- training cutoff, frequency, horizon, lag/date-feature definitions, and random seed;
- tenant/scope identifier and creation timestamp;
- serialization format and loader compatibility identifier.

Loading must use an explicitly registered, version-compatible loader. Do not dynamically import arbitrary modules, deserialize untrusted pickle/joblib payloads, or infer compatibility from a model name. A missing/incompatible artifact is a typed load failure, not permission to retrain implicitly.

### 2.4 Activation, replacement, and rollback

Panel artifacts are immutable after publication. Candidate training and evaluation do not activate a model. Activation must be an explicit compare-and-swap against the currently active artifact version, scoped to the owning tenant/panel. Preserve the prior active version for explicit rollback. A failed candidate, partial fit, or stale activation precondition leaves the active version unchanged.

No global panel activation API is proposed by this document; this section defines acceptance requirements only.

## 3. Routing and fallback contract

Routing is explicit and returns both a prediction outcome and a machine-readable route reason.

| Condition | Required behavior |
| --- | --- |
| Eligible series and compatible active panel artifact | Use the panel model; record artifact identity and panel version. |
| Series absent from frozen panel membership | Route to an eligible per-series adapter if one is configured; otherwise return `not_supported_by_panel`. Never expand membership during predict. |
| Insufficient history / cold start (including 1–30 day cohort until separately qualified) | Use only a specifically qualified short-history fallback; otherwise return `insufficient_history`. Do not claim a panel prediction. |
| Panel artifact missing, corrupt, or version-incompatible | Route to the configured per-series fallback if available; otherwise fail closed with `panel_artifact_unavailable`. |
| Panel fit/predict fails or output validation fails | Mark the panel attempt failed, use the configured fallback if available, and preserve both failure and fallback provenance. |
| Optional panel dependency is not installed | Keep the base application operational; do not import panel extras on the base path. Research command reports dependency unavailable. |
| No valid fallback exists | Return a typed unavailable result; never synthesize zero demand or silently select another model. |

A fallback is not evidence that the panel model succeeded. Responses and artifacts must distinguish `panel`, `per_series_fallback`, and `unavailable` routes.

## 4. Resource isolation and measurement

The current benchmark records elapsed fit/predict time and process peak RSS, but an in-process peak RSS value is cumulative and cannot attribute memory to one model when several candidates run sequentially.

Before any resource claim, run each model/candidate in a fresh child process with:

- identical immutable input snapshot, origin schedule, and resource limits;
- wall-clock fit and predict durations reported separately;
- peak resident memory measured per child process;
- exit status, timeout, OOM/termination, and stderr captured;
- model/library versions and input fingerprint recorded;
- at least one warm-up policy and repeated measurements declared in advance.

Do not compare a process-isolated measurement with the existing cumulative in-process RSS field as if they were equivalent. Memory measurement must not be used to claim production capacity without a separate representative deployment workload.

## 5. Required validation before production proposal

- Contract tests for frozen panel membership, no future leakage, exact prediction key/cardinality validation, tenant isolation, and deterministic provenance.
- Failure-injection tests for fit failure, predict failure, invalid output, missing/corrupt/incompatible artifact, unavailable optional dependency, and fallback failure.
- Cold-start/short-history characterization on explicitly defined 1–30 day cohorts, separate from the existing 180/365-day experiments.
- Process-isolated runtime and peak-memory measurements for global and per-series candidates on the same snapshots and resource limits.
- Explicit serialization compatibility, activation compare-and-swap, and rollback tests before any production persistence is implemented.
- Independent review of the contract and empirical results; no production default change under Issue #402.

## 6. Current disposition

This proposal narrows the remaining Issue #402 work into three independently verifiable tracks:

1. cold-start/short-history cohort evaluation;
2. process-isolated resource measurement;
3. contract review and tests for panel lifecycle/routing/fallback.

The existing UCI Electricity replication is supplementary cross-domain evidence. It does not complete these tracks, establish universal superiority, or authorize production integration.
