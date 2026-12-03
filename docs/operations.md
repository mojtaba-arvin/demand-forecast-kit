# Operational planning API and worker

This layer adds tenant-scoped operational inputs around the forecasting library:
warehouses, stock snapshots, purchase orders, receipts, demand observations,
model-quality telemetry, retraining requests, and durable scheduled jobs.

The operational store is SQLite-backed and single-machine. It is suitable for
a local installation or a single-host service with durable storage. It is not
a distributed database, multi-host lock service, or high-availability SaaS
control plane.

## Supported single-host Docker Compose deployment

The supported alpha deployment runs one API process and one worker process on
one host, sharing one durable state directory. It is not a multi-host or HA
profile. The worker is configured for one tenant; use a separate worker
service instance per tenant rather than a multi-tenant worker process.

Prepare the host:

```bash
cp .env.example .env
mkdir -p state backups
sudo chown -R 10001:10001 state
```

Generate a random bearer token and its SHA-256 digest. Keep the raw token in
your password manager/client secret store and place only the digest in .env:

```bash
TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
printf 'Client bearer token: %s\\n' "$TOKEN"
TOKEN="$TOKEN" python -c 'import hashlib, os; print("SHA-256:", hashlib.sha256(os.environ["TOKEN"].encode()).hexdigest())'
```

Replace the all-zero digest in .env with the generated digest, then validate
and start the services:

```bash
docker compose config
docker compose up --build -d
docker compose ps
curl --fail http://127.0.0.1:8000/health/ready
```

The API port is published on loopback only. Put a separately managed TLS
reverse proxy in front of it; do not expose the unauthenticated health probes
as a public status page unless that is intentional. Containers run as UID
10001 with read-only root filesystems, dropped Linux capabilities, and only
the state directory writable. Keep state/ on a local filesystem with reliable
POSIX locking. NFS, SMB, object-store mounts, and multi-host shared SQLite are
unsupported. The worker process is responsible for one tenant; do not scale
the worker service horizontally against the same SQLite file.

### Process ownership and durable state layout

The API and worker containers both run as UID/GID `10001:10001` and mount
the same host-local `./state` directory at
`/var/lib/demand-forecast-kit`. The API owns HTTP request handling and
run/artifact writes; the single worker owns polling and execution for the
tenant configured by `DEMAND_FORECAST_TENANT_ID`. The worker is also the
scheduler poller; there is no separate scheduler service.

The durable state directory contains the SQLite registries and artifacts,
including `runs.sqlite`, `operations.sqlite`, `models.sqlite`,
`policies.sqlite`, `artifacts/`, and `model-artifacts/` when those
components are enabled. Treat the complete directory as one recovery unit.
Do not place it on NFS, SMB, an object-store mount, or a filesystem without
reliable local POSIX locking. Keep deployment configuration and credentials
outside this directory: `.env` contains API-key digests and the worker tenant
configuration; Restic credentials belong under
`/etc/demand-forecast-kit/` with root-only permissions.

Compose-managed startup waits for API `/health/ready` before starting the
worker, and Compose-managed shutdown stops the worker before the API. Docker's
`unless-stopped` policy can restart containers independently after a daemon
or host restart; it does not guarantee API-first restart ordering. The worker
must tolerate API startup lag while reopening the same durable SQLite state.
Interrupted scheduled work is recovered by expiring leases and fencing tokens;
operators must not clear lease state manually.


Useful operator commands:

```bash
docker compose ps
docker compose logs --tail=200 api worker
docker compose restart worker
docker compose stop api worker
docker compose up -d api worker
```

API readiness does not prove worker liveness or scheduled-job throughput.
Check the worker container state and logs separately. Worker restart recovery
uses expiring scheduler leases; do not manually clear lease tokens.

## Encrypted off-host backup and restore

The backup scripts use Restic, which encrypts repository contents before
upload. Configure a Restic repository and password file outside the repository
(for example, in /etc/demand-forecast-kit/restic.env and a root-readable
password file with mode 0600). For an S3-compatible repository, also provide
the provider credentials through the host's protected environment. Initialize
the repository once:

```bash
export RESTIC_REPOSITORY='your-restic-repository'
export RESTIC_PASSWORD_FILE='/etc/demand-forecast-kit/restic-password'
restic init
```

Run a backup manually:

```bash
sudo env RESTIC_REPOSITORY="$RESTIC_REPOSITORY" \
  RESTIC_PASSWORD_FILE="$RESTIC_PASSWORD_FILE" \
  ./scripts/backup-restic.sh
```

The script requires both Compose services to be running, stops them so every
SQLite database and artifact file is captured consistently, archives the
complete state/ directory, and uploads the archive to Restic. It restarts both
services immediately after the upload, before running the potentially slow
retention prune (7 daily, 5 weekly, 12 monthly snapshots). An EXIT trap attempts
to restart services if snapshot creation or upload fails. This limits the
maintenance interruption to the consistent snapshot/upload window. Never back
up only operations.sqlite: run registry, model/policy registries, and immutable
artifact files are also part of the state.

For daily scheduling, create a root-only environment file first. It is read by
the systemd unit and must contain the Restic repository, password-file path,
and any provider credentials (for example, AWS_ACCESS_KEY_ID and
AWS_SECRET_ACCESS_KEY for S3-compatible storage):

```bash
sudo install -d -m 0700 /etc/demand-forecast-kit
sudo install -m 0600 /dev/null /etc/demand-forecast-kit/restic.env
sudoedit /etc/demand-forecast-kit/restic.env
```

Example file contents (replace every placeholder; do not commit this file):

```bash
RESTIC_REPOSITORY=s3:s3.amazonaws.com/your-bucket/demand-forecast-kit
RESTIC_PASSWORD_FILE=/etc/demand-forecast-kit/restic-password
AWS_ACCESS_KEY_ID=replace-me
AWS_SECRET_ACCESS_KEY=replace-me
```

Create the password file with mode 0600 and initialize the repository once.
The unit assumes the application is installed at /opt/demand-forecast-kit; edit
WorkingDirectory and ExecStart if it lives elsewhere, then:

```bash
sudo install -m 0644 deploy/systemd/demand-forecast-backup.service /etc/systemd/system/
sudo install -m 0644 deploy/systemd/demand-forecast-backup.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now demand-forecast-backup.timer
systemctl list-timers demand-forecast-backup.timer
```

A restore is destructive and must be performed in a maintenance window. Stop
both services, then run the restore script with its explicit confirmation
argument:

```bash
docker compose stop api worker
sudo env RESTIC_REPOSITORY="$RESTIC_REPOSITORY" \
  RESTIC_PASSWORD_FILE="$RESTIC_PASSWORD_FILE" \
  ./scripts/restore-restic.sh --confirm
```

The restore script preserves the previous state directory, verifies every
restored SQLite database with integrity and foreign-key checks, and leaves
services stopped. Start the services only after verification:

```bash
docker compose up -d api worker
export DEMAND_FORECAST_API_TOKEN='<raw token with ops:read scope>'
./scripts/smoke-restored-deployment.sh
docker compose ps
docker compose logs --tail=100 worker
```

A successful Restic upload and SQLite integrity check are not by themselves a
completed disaster-recovery drill. Record the snapshot ID, recovery start/end
times, restored database checks, API/worker smoke-check results, and any data
loss window during a scheduled restore exercise. Keep the previous state
directory until application smoke checks pass. Multi-host failover remains
out of scope.

## Worker heartbeat and scheduler recovery

API liveness/readiness probes do not establish that the background worker is
alive or making progress. Monitor the tenant-scoped worker heartbeat separately:

```http
GET /v1/ops/worker/status?stale_after_seconds=90
Authorization: Bearer <tenant-scoped-token>
```

The endpoint requires the `ops:read` scope and returns only the authenticated
tenant's workers. It reports each worker's status and last-seen time, plus a
top-level `healthy` flag (true when at least one worker is healthy). The stale
threshold is configurable from 5 to 3,600 seconds; the default is 90 seconds.
Workers heartbeat at startup and every `min(--poll-seconds, 30)` seconds
(default 15). SIGTERM/SIGINT stop new polling while the heartbeat continues during any
in-flight job drain; after the job returns, the heartbeat thread stops and the
worker records itself as stopped. A process crash or forced kill is classified
as stale after the threshold expires. The Compose worker has a 60-second stop
grace period so in-flight work can finish before Docker sends SIGKILL. Heartbeat responses do not
expose lease tokens or credentials.

A worker restart should recover through the existing expiring scheduler leases
and fencing rules. Do not manually clear lease tokens or mark a stale worker
healthy. Alert on a missing/stale heartbeat and inspect the worker container
logs before replaying jobs. API readiness and worker health are separate
signals and both must be monitored.

## Health and readiness probes

Use `/health` or `/health/live` for process liveness. These endpoints return
success while the API process is running; they do not prove that persistence or
artifact storage is usable.

Use `/health/ready` for load-balancer readiness. It checks the run-registry
SQLite database, operational SQLite database, and artifact directory. It returns
HTTP 200 only when all three dependencies pass their local checks; otherwise it
returns HTTP 503 with a dependency-level status. Keep readiness probes enabled
for traffic routing and use liveness only to detect a stuck or terminated API
process.

These checks are intentionally local. They do not prove that the worker is
running, scheduled jobs are progressing, ERPNext is reachable, backups are
current, or another host can access the SQLite state. Monitor worker heartbeat,
backup age, and external ERPNext connectivity separately. Health endpoints are
unauthenticated for orchestrator probes and must not expose credentials or
tenant data.

## Start the API

Install the API extra and run the existing FastAPI factory:

```bash
python -m pip install -e ".[api]"
uvicorn demand_forecast_kit.api:create_app --factory
```

Operational routes live under `/v1/ops`. In development, when no API keys are
configured, requests use the isolated `local` tenant. Production mode fails
closed if keys are missing:

```bash
export DEMAND_FORECAST_ENV=production
export DEMAND_FORECAST_API_KEYS='[
  {
    "key_id": "warehouse-operator",
    "token_sha256": "<64-character-lowercase-sha256>",
    "tenant_id": "acme",
    "scopes": ["ops:read", "ops:write"]
  },
  {
    "key_id": "planning-admin",
    "token_sha256": "<64-character-lowercase-sha256>",
    "tenant_id": "acme",
    "scopes": ["ops:read", "ops:write", "ops:admin"]
  }
]'
```

Generate a token digest without storing the raw token in the configuration:

```bash
python -c 'import hashlib; print(hashlib.sha256(b"replace-with-a-long-random-token").hexdigest())'
```

Send the raw token as `Authorization: Bearer <token>`. The server stores only
the SHA-256 digest in its configuration. Supported scopes:

- `ops:read`: read tenant warehouses, stock, purchase orders, demand, schedules,
  model health, and model-selection results.
- `ops:write`: create warehouses, record stock/demand, receive purchase orders,
  and submit forecast outcomes.
- `ops:admin`: configure schedules and baselines, trigger ERPNext sync, and
  manage retraining queue state.

The older `/v1/forecasts`, `/v1/backtests`, `/v1/runs`, and
`/v1/artifacts` endpoints still use the shared local run registry. When API
keys are enabled, they additionally require the explicit `runs:shared` scope.
Do not grant that scope to tenant-isolated operational API keys unless shared
run visibility is intentional.

## Daily operational data

Create a warehouse:

```http
POST /v1/ops/warehouses
Authorization: Bearer <token>
Content-Type: application/json

{"warehouse_id":"WH-01","name":"Main warehouse","location_code":"main"}
```

Record an inventory snapshot:

```http
POST /v1/ops/inventory/snapshots

{
  "warehouse_id": "WH-01",
  "sku_id": "SKU-100",
  "quantity": 120,
  "reserved": 8,
  "backorders": 3,
  "source": "erp-import"
}
```

The operational inventory position is calculated as:

`on_hand - reserved + confirmed_open_purchase_order_inbound - backorders`.

Create purchase orders with one or more SKU lines at
`POST /v1/ops/purchase-orders`. Record partial or complete receipts at
`POST /v1/ops/purchase-orders/{order_id}/receipts`. Receipts move units from
confirmed inbound into on-hand stock in one SQLite transaction, so the
inventory position does not jump merely because a delivery was received.

Demand history is written to `POST /v1/ops/demand/observations` and retrieved
from `GET /v1/ops/demand/history/{warehouse_id}/{sku_id}`. Repeated imports for
the same tenant, warehouse, SKU, and observation timestamp use last-write-wins
semantics; this makes daily ERP imports retryable.

## ERPNext connector

ERPNext is the first supported ERP connector. Configure credentials only on
the API/worker host:

```bash
DEMAND_FORECAST_ERPNEXT_URL=https://erp.example.com
DEMAND_FORECAST_ERPNEXT_API_KEY=...
DEMAND_FORECAST_ERPNEXT_API_SECRET=...
```

Create the matching local warehouse, then call
`POST /v1/ops/erpnext/sync/{warehouse_id}` with an `ops:admin` key. The
connector reads ERPNext Warehouse/Bin, Sales Invoice/Sales Invoice Item, and
Purchase Order/Purchase Order Item records. It imports stock and reservations,
daily SKU demand (including zero-demand days between invoice dates), and open
or partially received purchase orders.

Operational sync uses independent tenant/warehouse watermarks for Bin, Sales
Invoice, and Purchase Order. Each query replays a bounded five-minute overlap
by default, and writes are idempotent. Watermarks advance only after the
corresponding resource batch has been applied successfully. Run one sync at a
time per tenant/warehouse: the SQLite watermarks are not a distributed lock. Edited invoices
replace their prior per-invoice contribution; cancelled invoices remove that
contribution and recompute affected SKU/day totals. Cancelled purchase orders
are removed from confirmed inbound inventory. Source-modified timestamps fence
out stale invoice and purchase-order updates that arrive after newer changes.

Demand rows already owned by another source are not silently overwritten. A
source conflict fails the invoice batch and leaves its watermark unchanged so
an operator can reconcile the source-of-truth conflict. Incremental sync
detects ERPNext cancellations and edits, but cannot detect hard-deleted source
documents that no longer appear in modified-time queries; an operator-led full
reconciliation outside this incremental path is required after source-system
hard deletes.

### Operator-triggered full reconciliation

Incremental sync deliberately does not interpret an empty delta as a deletion.
After ERPNext hard deletes or a suspected source/local divergence, run the
explicit full-snapshot command from the host that owns the SQLite database:

```bash
export DEMAND_FORECAST_ERPNEXT_URL="https://erp.example.com"
export DEMAND_FORECAST_ERPNEXT_API_KEY="..."
export DEMAND_FORECAST_ERPNEXT_API_SECRET="..."

demand-forecast-erpnext-reconcile \
  --database ./state/operations.sqlite \
  --tenant-id acme \
  --warehouse-id WH-01 \
  --expected-counts-file /secure/path/expected-counts.json \
  --confirm-full-snapshot
```

The ERPNext integration user must have complete list/read access to Bin,
Sales Invoice, Sales Invoice Item, Purchase Order, and Purchase Order Item for
the intended site. The required five-resource JSON manifest must contain
independently owner-verified counts under the exact filters documented in
[the live reconciliation procedure](erpnext-reconciliation-validation.md).
The command compares all five observed counts (including raw child rows before
SKU aggregation) with that manifest and aborts before local writes on any
mismatch. Its empty-resource guard also covers child resources; only after
independently verifying permissions and confirming a resource is genuinely
empty should an operator add `--allow-empty-snapshot`.

The command reads all five resources twice, including every page, and compares
the snapshots plus owner-verified counts before local mutation. A missing or
invalid manifest, a count mismatch, a changed snapshot, or a remote request
failure aborts. Run it during a quiet ERPNext window: Frappe offset pagination
is not a transactionally consistent database snapshot, and a two-pass match
plus count manifest is a completeness check, not a source lock.

After a verified snapshot:
- Missing invoice IDs, cancelled invoices, and invoices with no remaining lines
  for this warehouse have their per-invoice demand contributions removed,
  affected SKU/day totals recomputed, and a source-time tombstone recorded just
  beyond the last observed Modified timestamp. Stale incremental events cannot
  resurrect those contributions.
- Missing imported purchase orders are cancelled, removing their remaining
  confirmed inbound quantity and fencing stale updates.
- Missing Bin records receive zero-quantity deletion snapshots only when the latest
  local inventory source is still `erpnext:Bin`. A newer manual inventory
  snapshot is preserved. Incremental and full imports also leave a latest
  manual/other-source inventory snapshot untouched rather than silently
  replacing its source-of-truth value.
- Per-resource watermarks advance only after the corresponding reconciliation
  work completes.

The operation changes only local SQLite state; the ERPNext connector remains
read-only. It is idempotent and can be rerun after an interrupted local apply.
The command is intentionally explicit because a full snapshot can remove local
records that no longer exist upstream. Do not use it while the source is being
bulk-edited or while another sync is running for the same tenant/warehouse.

The connector is read-only: it does not create purchase orders, alter stock
ledgers, or submit ERPNext documents. It uses the Frappe token header and does
not log credentials. Resource pages use stable ordering. Transient connection
failures, HTTP 429, and selected 5xx responses are retried with bounded
exponential backoff; a numeric `Retry-After` header is honored. Client errors
such as HTTP 400/401 are not retried. Configure `max_retries`,
`retry_backoff_seconds`, and `sync_overlap_seconds` on `ERPNextClient`
when embedding the connector.

## SQLite backup and restore

SQLite is a single-host operational store. Back it up with the online backup API;
do not copy only the main database file while the API or worker is writing, because
committed data may still reside in the WAL.

Create and verify an atomic backup:

```bash
demand-forecast-db backup \
  ./state/operations.sqlite \
  ./backups/operations-$(date -u +%Y%m%dT%H%M%SZ).sqlite

demand-forecast-db verify ./backups/operations-YYYYMMDDTHHMMSSZ.sqlite
```

The command reports a SHA-256 digest, SQLite integrity result, and foreign-key
check. Store backups encrypted, off-host, and under a documented retention
policy. A backup on the same host is not disaster recovery.

Restore only in a maintenance window after stopping every API and worker process
that can open the target database:

```bash
demand-forecast-db verify ./backups/operations-YYYYMMDDTHHMMSSZ.sqlite

demand-forecast-db restore \
  ./backups/operations-YYYYMMDDTHHMMSSZ.sqlite \
  ./state/operations.sqlite \
  --confirm-services-stopped

demand-forecast-db verify ./state/operations.sqlite
```

Restore verifies the backup, stages a temporary database, checks its integrity
and foreign keys, then atomically replaces the target and removes stale WAL/SHM/journal
sidecars. The explicit confirmation is required because replacing an open SQLite
database is unsafe. Keep the old database and backup until the restored API/worker
pass a smoke check. This tool does not schedule backups or upload them to remote
storage; configure those controls in the deployment environment.

## Scheduled work

Create schedules with `POST /v1/ops/schedules`. Supported types:

- `forecast_refresh`: payload includes `warehouse_id`, `sku_id`, and optional
  `horizon`, `season_length`, and `quantiles`.
- `replenishment_review`: payload includes `warehouse_id`, `sku_id`,
  `lead_time_demand_quantiles`, `underage_cost`, `overage_cost`, and
  optional `pack_size`.
- `model_health`: payload includes warehouse/SKU/model/version and optional
  monitoring window, minimum sample count, and degradation ratio.

A replenishment review requires a calibrated cumulative lead-time demand
quantile curve. Do not sum marginal daily forecast quantiles to manufacture
that curve.

Run the worker continuously on the same durable state directory:

```bash
demand-forecast-worker --tenant-id acme --poll-seconds 15
```

Use `--once` for a single poll. Jobs are claimed with expiring leases and
unique ownership tokens. Completion and retry release require the token returned
by the claim, so a worker resuming after lease expiry cannot complete or release
a newer worker's claim. The API's `POST /v1/ops/schedules/claim-due` response
includes the token; pass it as JSON `{"lease_token":"..." }` to
`POST /v1/ops/schedules/{job_id}/complete`. Schedule listings do not expose
active lease tokens.

Failed jobs release their lease and are eligible for retry. If a worker has
already lost ownership, it records the stale-lease failure without releasing
the current owner's lease. The worker currently uses the deterministic
Seasonal Naive adapter for scheduled forecast refreshes. Model-specific routing
can be extended without changing the schedule store.

## Model lifecycle

Submit realized forecast outcomes to `POST /v1/ops/monitoring/outcomes`. A
baseline MAE must be registered from an out-of-sample validation set at
`POST /v1/ops/monitoring/baselines`. The health endpoint compares the recent
rolling MAE with that frozen baseline. It emits a degradation alert only after
the configured minimum number of outcomes and queues a deduplicated retraining
request.

`POST /v1/ops/monitoring/model-selection` ranks models by recent out-of-sample
MAE for one SKU/location. If evidence is insufficient, it returns the declared
fallback rather than selecting a model from too little data.

The `ModelLifecycle` coordinator accepts model-specific trainer callbacks.
A trainer receives the request and the SKU's demand history, then returns a
new model version and a validation MAE/sample count. The coordinator persists
the new baseline only after the trainer succeeds. `OperationalWorker` can
process queued requests automatically after a trainer is registered with
`worker.register_trainer(model_id, trainer)`. No generic trainer is silently
assumed: adapters in this package have different fitting semantics. The
standalone CLI has no built-in trainer registrations yet, so model-specific
fitting must be supplied by the embedding worker process.

Retraining claims are recovered after one hour without an update. This covers a
worker crash between claiming a request and recording its result; the next
worker cycle returns the abandoned request to the queue. Keep individual
training runs below this recovery window, or extend the recovery timeout in
the embedding worker before running long jobs. Trainers should be idempotent:
a process can stop after writing a validated baseline but before marking the
request complete, causing the request to be retried after recovery.

Each claim also receives a unique ownership token. Recovery invalidates the old
token, and completion requires the current token. A worker that resumes after
its claim expired therefore cannot complete a newer worker's request. Baseline
persistence and successful completion are committed in one SQLite transaction,
so a stale worker cannot publish a model baseline after losing ownership. API
clients must pass the token returned by the claim endpoint when finishing a
request. This fencing protects retraining claims; the SQLite scheduler remains
a single-host mechanism, not a distributed multi-host lease service.

Submit realized replenishment outcomes to
`POST /v1/ops/monitoring/policy-outcomes`. The store calculates realized
holding/shortage cost, fill rate, and cycle service level. The
`/v1/ops/monitoring/policy-selection` endpoint and `policy_review` schedule
rank policy versions by observed mean cost, subject to a minimum evidence
count. This selects among policy versions that were explicitly recorded; it
does not silently rewrite cost assumptions or activate a new policy. Automatic
parameter tuning and policy activation remain outside this release.

## Operational boundaries

- SQLite is a single-host store; do not mount it as a multi-writer network DB.
- API keys are tenant-scoped for `/v1/ops`; shared legacy run endpoints require
  a separate `runs:shared` scope.
- The ERPNext connector is read-only.
- The scheduler is durable but must be run by the operator as a worker process.
- Forecast outcomes must be matched to the exact forecast origin, target time,
  model ID, and model version.
- A model-health alert is a monitoring signal, not proof of business impact.


The owner-operated full ERPNext snapshot validation procedure, including the mandatory five-resource expected-count manifest, read-only permission preflight, and redacted evidence template, is documented in [docs/erpnext-reconciliation-validation.md](erpnext-reconciliation-validation.md). Live acceptance still requires a disposable site and dedicated read-only credentials.


## Governed seasonal-naive retraining

When the standard `demand-forecast-worker` CLI starts, it opens the model artifact registry at `state/models.sqlite` with immutable blobs under `state/model-artifacts/`. This enables the built-in deterministic seasonal-naive trainer. The trainer requires at least 35 tenant-scoped observations, chooses a seasonal period from 1, 7, or 14 using a chronological calibration window, and evaluates the selected candidate on a later expanding-window holdout. The report records the dataset fingerprint, training cutoff, calibration scores, holdout score, and sample count.

A successful retraining request registers an immutable candidate artifact and its evaluation report, then records the candidate's validation baseline. It does **not** activate the candidate. The existing model registry compare-and-swap activation and rollback methods remain the only activation path. The default trainer is deliberately limited to the deterministic seasonal-naive adapter; statistical and externally weighted adapters require separately reviewed model-specific trainers.

The candidate artifact contains only the adapter configuration, not the tenant's raw history. The evaluation report contains a dataset fingerprint and time cutoff, not source rows. Treat the registry database and artifact directory as operational state and include them in the same backup/restore unit. Do not expose the registry filesystem to untrusted tenants.


## Retraining cancellation and resource budgets

Retraining requests are tenant-scoped and carry an auditable resource-limit and
resource-usage record. Defaults are 2,048 history rows, 300 seconds wall time,
and 120 seconds process CPU time. The request can lower or raise those values
up to the built-in trainer's hard cap of 2,048 rows. History is queried with one extra row so
the worker can reject an over-limit dataset before passing it to a trainer.

### Cancellation state and finalization boundary

- A queued request can be cancelled immediately.
- A claimed request records `cancel_requested_at`; a context-aware trainer
  observes it at its next checkpoint and stops cooperatively.
- The worker atomically enters finalization before registering any candidate
  artifact or persisting a successful baseline.
- Once `finalizing_at` is set, cancellation returns `too_late`. This is the
  linearization point that prevents a request from being reported cancelled
  after candidate registration has begun.
- A cancellation that wins before finalization prevents artifact registration
  and baseline persistence. A stale claim token cannot finish or cancel a
  newer worker's claim.
- Stale claimed work is requeued after its lease; a stale cancellation request
  becomes terminal `cancelled`. Finalizing work is recoverable and candidate
  registration is idempotent by immutable model version.

The API exposes tenant-authorized `POST /v1/ops/retraining-requests/{request_id}/cancel`,
`POST .../begin-finalization`, and `POST .../finish` operations. They require
the `ops:admin` permission. The list endpoint reports public statuses
`queued`, `claimed`, `cancel_requested`, `finalizing` (represented by
`claimed` plus a finalization timestamp), `completed`, `failed`, and
`cancelled`; claim tokens are never returned by list operations.

### Context-aware trainers

A trainer must explicitly opt into the cooperative context contract:

```python
def train(request, history, context):
    for window in validation_windows:
        context.checkpoint()  # cancellation, wall-time, CPU-time, memory
        ...
    return TrainingResult(...)


worker.register_trainer("my-model", train, supports_context=True)
```

A trainer that has not opted into the context contract is not executed and the
request remains queued with `trainer_context_unsupported`. Context-aware
trainers must checkpoint inside long-running loops; the coordinator also
checks before loading history, before and after the trainer, and before
finalization.

Wall-time and process-CPU budgets are cooperatively enforced at checkpoints.
A hard memory budget is accepted only when the runtime exposes an enforceable
cgroup memory ceiling no greater than the requested `max_memory_bytes`.
If the cgroup limit cannot enforce the requested ceiling, worker initialization
of that training context fails closed. No process-wide RLIMIT or silent
best-effort memory limit is used. Current cgroup memory and limit are recorded
when available; unavailable memory telemetry is represented as null.

Example request limits:

```python
store.queue_retraining(
    "tenant-a",
    warehouse_id="WH-1",
    sku_id="SKU-1",
    model_id="seasonal-naive",
    model_version="v1",
    reason="rolling_mae_degradation",
    resource_limits={
        "max_history_rows": 2048,
        "max_wall_seconds": 300,
        "max_cpu_seconds": 120,
        "max_memory_bytes": None,
    },
)
```

The built-in seasonal-naive trainer checks cancellation and budgets during
each calibration/holdout validation step. Custom trainers are trusted code and
must implement the same checkpoint discipline before declaring
`supports_context=True`.

Worker-level ceilings can be set with:

- `DEMAND_FORECAST_RETRAINING_MAX_HISTORY_ROWS` (default `2048`, hard cap `2048`)
- `DEMAND_FORECAST_RETRAINING_MAX_WALL_SECONDS` (default `300`)
- `DEMAND_FORECAST_RETRAINING_MAX_CPU_SECONDS` (default `120`)
- `DEMAND_FORECAST_RETRAINING_MAX_MEMORY_BYTES` (unset by default)

Worker-level values are ceilings: the effective limit is the stricter of the
worker setting and the request's persisted limit. A configured memory ceiling
is accepted only when the container cgroup already enforces a limit no greater
than the requested value; unsupported runtimes fail the training request
before the trainer runs.
