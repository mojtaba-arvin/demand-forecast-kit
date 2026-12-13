# Single-host operational SLO and capacity profile

**Status:** proposed measurement contract; no production SLO or capacity claim is approved yet.

Issue #205 defines the evidence needed before the supported single-host Compose profile can be described as production-capable. The profile is one API process, one tenant-scoped worker, and one host-local SQLite state directory. Multi-host operation, HA, and horizontally scaled workers are excluded.

## Workload envelope to measure

The first acceptance profile is intentionally bounded and must be recorded with every run:

| Dimension | Initial profile | Required provenance |
| --- | ---: | --- |
| Tenants | 1 | tenant count and isolation fixture |
| Active series | 10,000 | generated/fixture dataset fingerprint |
| Forecast horizon | 14 days | API request payload |
| Refresh cadence | 15 minutes | scheduler configuration |
| Concurrent API requests | 8 | client concurrency |
| Retention | 30 days of operational history | database row counts and configured policy |
| API/worker processes | 1 API + 1 worker | deployment revision and process inventory |
| Host | single Linux x64 host | CPU, memory, kernel, storage and container limits |

This is a test target, not a claim that the current implementation can sustain it. Record deviations rather than silently shrinking the workload.

## Candidate objectives (not yet enforced)

The following are proposed acceptance objectives for the initial profile. They become release SLOs only after repeatable measurements and failure testing justify them.

| Signal | Candidate objective | Measurement |
| --- | --- | --- |
| API availability | >= 99.5% successful requests during a 24-hour steady-state run | successful 2xx responses / all requests |
| Read API latency | p95 <= 500 ms; p99 <= 1,000 ms | per-request wall-clock latency |
| Worker freshness | heartbeat age <= 90 seconds while worker is healthy | tenant-scoped worker status |
| Scheduler lateness | p95 <= 60 seconds; no silently lost durable jobs | scheduled due time versus claim/start time |
| API error rate | < 0.5% excluding expected client 4xx responses | status-classified request outcomes |
| Resource headroom | CPU < 80% sustained; memory < 80% of configured limit | host/container telemetry |
| Recovery | no acknowledged durable job silently lost or duplicated after restart | job IDs, lease transitions and result audit |

Do not treat HTTP readiness as worker health. The API's `/health/ready` checks local registry/database/artifact dependencies only. The tenant-scoped `/v1/ops/worker/status` endpoint requires an `ops:read` bearer token and reports worker heartbeat freshness. The tenant-scoped `/v1/ops/scheduler/status` endpoint (also requiring `ops:read`) reports bounded scheduler-run history, p50/p95/max due-time lateness, execution duration, overdue jobs, and failed/expired leases. These summaries are tenant-filtered. The Linux host collector below records host CPU, memory, disk I/O and durable-state filesystem capacity; SQLite transaction/lock health and deployment-specific container limits still require operational observation.

## Reproducible load/soak probe

The dependency-free probe sends bounded concurrent GET requests and emits JSON with p50/p95/p99 latency, status counts, throughput, target, request profile, Python/platform/CPU/host provenance, and an explicit `thresholds_enforced: false` marker.

Run from a checked-out source tree after installing the project's API extra:

```bash
python bench/run_operations_load.py \
  --base-url http://127.0.0.1:8000 \
  --path /health/ready \
  --duration-seconds 300 \
  --concurrency 8 \
  --timeout-seconds 5 \
  --token-env DEMAND_FORECAST_ADMIN_TOKEN \
  --include-sqlite-status \
  --output artifacts/operations-readiness.json
```

For worker heartbeat observation, supply a token with `ops:read` and use the worker status route:

```bash
DEMAND_FORECAST_API_TOKEN='...' python bench/run_operations_load.py \
  --base-url http://127.0.0.1:8000 \
  --path /v1/ops/worker/status \
  --duration-seconds 300 \
  --concurrency 2 \
  --output artifacts/worker-heartbeat-load.json
```

The bearer token is read from the environment and is never written to the report. The runner is a GET-only client and does not create, mutate, or delete operational data.

Use GitHub-hosted Linux x64 Actions runners as the default execution environment for reproducible benchmark and operational-test evidence. Run the 5-minute smoke, 1-hour steady-state window, and disposable failure/recovery drills in Actions where job limits permit. Preserve raw JSON artifacts, deployment commit SHA, container image digest, database size before/after, and runner/kernel/CPU/memory provenance. Run one target at a time to avoid conflating readiness and worker route contention. A 24-hour continuous soak may be run as an optional operational exercise when a suitable long-lived environment is available; it is not a prerequisite for code-level benchmark acceptance.

## Host resource telemetry

Run the standard-library Linux collector on the deployment host during the same
load window as the HTTP probe. It records host CPU utilization, available memory,
per-device disk read/write throughput, filesystem capacity for the durable
state directory, and cgroup CPU/memory/PID limits and usage when cgroup v2 is
visible. Raw samples and derived p50/p95/max summaries are written to JSON.
No thresholds are enforced.

```bash
python bench/collect_host_metrics.py \
  --state-dir ./state \
  --duration-seconds 3600 \
  --interval-seconds 5 \
  --output artifacts/host-resource-metrics.json
```

Run it on the GitHub-hosted Linux runner (outside the application container) when host-wide CPU, memory, and block-device measurements are required. The cgroup fields are supplemental and may be absent when the collector is outside a container. Preserve this artifact beside the HTTP load report, scheduler status samples, deployment commit/image digest, and runner inventory. A short sample is not a 24-hour SLO result, but it is valid benchmark and diagnostic evidence for the measured window.

## SQLite storage diagnostics

The admin-only `GET /v1/ops/sqlite/status` endpoint returns tenant-neutral,
read-only snapshots for the known application databases (runs, operations,
policies, and model artifacts). It reports database/WAL/SHM file bytes,
logical page bytes, free pages, journal mode, WAL auto-checkpoint configuration,
and WAL checkpoint progress read directly from the first 136 bytes of SQLite's
`-shm` WAL-index file. The two checksummed `WalIndexHdr` copies provide
`mxFrame`; `WalCkptInfo` provides `nBackfill` and `nBackfillAttempted` (see
[SQLite WAL-mode file format](https://www.sqlite.org/walformat.html)). The
collector never reads the OS-managed lock bytes at offsets 120–127, never issues
`PRAGMA wal_checkpoint`, and never opens a read-write connection.
It reports pending frames as `mxFrame - nBackfill`; OS-level busy-lock state is
not read and is reported as unavailable. Missing, unstable, or unsupported
WAL-index data is reported as unavailable rather than triggering a checkpoint.
Health reads never run VACUUM, checkpoint, or integrity repair. The collector
intentionally avoids `PRAGMA wal_checkpoint(NOOP)`: that mode was added in
SQLite 3.51.3, while Python 3.13 runtimes commonly bundle older SQLite builds;
unknown checkpoint modes must never be treated as non-mutating.

The endpoint also exposes bounded connection and transaction counters by fixed
database role: committed/rolled-back transactions, operation errors, SQLite
busy/locked errors, and transaction/connection duration count/sum/min/max.
The API process reports its in-memory counters; the worker publishes a hashed,
tenant-neutral counter snapshot with its heartbeat, including a freshness flag.
API counters reset on process restart, and worker snapshots are refreshed only
when the worker heartbeats; neither is a durable billing or audit record. The
endpoint requires `ops:admin`; it never returns
tenant identifiers, SQL text, parameters, credentials, or row contents.
Thresholds remain informational until reference-host load and soak evidence
justifies them.

## Acceptance gaps

- Scheduler due/claim/start/finish timestamps and tenant-safe lag summaries are implemented by PR #215, including lateness percentiles, overdue jobs, and failed/expired attempt counts. Continue validating delayed, retried, expired and permanently failed jobs during the operational drill.
- Run the new Linux host resource collector alongside the HTTP probe to record host CPU, memory, per-device disk I/O, state-filesystem capacity, and available cgroup usage/limits. SQLite size/transaction health and container-specific saturation still require deployment-side observation; do not infer host saturation from API latency alone.
- Exercise worker crash/restart, API restart, SQLite busy/locked behavior, disk-full and dependency-unavailable cases. Confirm durable jobs remain idempotent and recover through lease fencing.
- Collect repeated measurements on documented GitHub-hosted Linux x64 runners before converting candidate objectives into enforced CI or release gates. Use an owner-controlled deployment host only when the claim being tested specifically concerns that deployment's hardware, storage, network, or hosting configuration.
- Document the measured safe operating envelope and saturation behavior; do not extrapolate beyond the tested host and workload.

## Evidence boundaries

GitHub-hosted CI is the default reproducible environment for code-level benchmarks, load tests, and disposable failure/recovery drills. Its measurements characterize the hosted runner class and the tested workload; they do not establish the capacity or SLO of a different production host, multi-host support, or business forecasting quality. Claims about a particular deployment must be measured on that deployment. Performance enforcement remains disabled until repeated measurements justify environment-matched thresholds.


## GitHub Actions disposable drill workflow

The manually dispatched `.github/workflows/operations-slo-drills.yml` workflow runs on
GitHub-hosted `ubuntu-24.04` Linux x64 and builds the repository's Compose API
and worker from the exact workflow source SHA. It creates a disposable tenant
and an ephemeral API key whose SHA-256 digest is stored only in the runner's
temporary Compose environment; the raw key is masked and is not uploaded.

The workflow seeds 10,000 deterministic SKU demand-series identifiers (one
synthetic observation per series), records a fixture fingerprint, and runs
either a 5-minute smoke or a 1-hour steady-state GET-only readiness probe with
eight concurrent clients and a shared aggregate rate cap (50 requests/second
for smoke; 100 requests/second for steady) while collecting host CPU, memory,
disk and filesystem telemetry. These are diagnostic harness caps, not approved
product SLOs or capacity claims. It captures read-only SQLite diagnostics, restarts the
API, pauses the worker long enough to cross the documented 90-second stale
threshold, verifies outage detection, resumes the worker, and verifies its
heartbeat recovers. Machine-readable reports, runner/image provenance and
bounded Compose diagnostics are retained as a 14-day Actions artifact.

Dispatch the workflow from the Actions tab with profile `smoke` or `steady`. Gateway GH-001 dispatch injects a reserved `request_id`; the run provenance and artifact name retain that correlation ID.
The workflow has no production credentials, uses only disposable local state,
and destroys its Compose services and disposable state at the end. Candidate SLOs remain
unenforced; this workflow is measurement evidence, not a capacity claim.

This first automated slice does **not** yet prove acknowledged scheduled work
survives restart without loss/duplication, nor does it inject SQLite busy/locked,
disk-full, or external dependency failures. Those remain explicit #205 follow-up
drills. It also does not constitute a 24-hour soak or a forecast-accuracy test.
