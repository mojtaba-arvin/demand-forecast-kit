# Single-host clean-host recovery drill

- Status: procedure defined; **not executed on an independent host**
- Scope: one Linux host, one local SQLite state directory, one API, one
  tenant-configured worker
- Not covered: multi-host SQLite, shared network filesystems, distributed
  locking, failover, or high availability

This runbook is an operator procedure. A successful CI round-trip against a
local Restic repository is not an off-host backup or a clean-host recovery
acceptance event.

## Preconditions

- A separate clean Linux host with Docker Engine and the Compose plugin.
- Restic installed on the host and network/IAM access to the configured remote
  repository.
- The exact application commit/release identifier recorded from the source
  deployment.
- A secure transfer path for the Restic password file, provider credentials,
  and application configuration. Never put secrets in Git or the drill report.
- A tenant-scoped API token with `ops:read` for the post-restore smoke check.
- An approved maintenance window and an operator who can validate business
  records after restoration.

Use a local POSIX filesystem for `state/`. NFS, SMB, object-store mounts,
shared SQLite across hosts, and multiple workers against the same SQLite
database are unsupported.

## Provision the clean host

Install the application at the path expected by the systemd backup unit, or
adjust that unit before enabling it:

```bash
sudo install -d -o "$USER" -g "$USER" /opt/demand-forecast-kit
cd /opt/demand-forecast-kit
git clone https://github.com/mojtaba-arvin/demand-forecast-kit.git .
git checkout <recorded-application-commit>
cp .env.example .env
```

Populate `.env` with the production API-key digests and the tenant ID used by
the restored worker. Those settings are deployment configuration, not part of
the SQLite backup. Keep raw API tokens in an approved secret manager.

Install the Restic environment file and password file outside the repository:

```bash
sudo install -d -m 0700 /etc/demand-forecast-kit
sudo install -m 0600 /dev/null /etc/demand-forecast-kit/restic.env
sudo install -m 0600 /dev/null /etc/demand-forecast-kit/restic-password
sudoedit /etc/demand-forecast-kit/restic.env
sudoedit /etc/demand-forecast-kit/restic-password
```

The environment file must set `RESTIC_REPOSITORY`,
`RESTIC_PASSWORD_FILE=/etc/demand-forecast-kit/restic-password`, and the
remote provider credentials required by the chosen Restic backend. Transfer
the exact repository password securely; do not generate a new password for
an existing repository. Verify that root can read both files.

Start Docker and confirm Compose can resolve the deployment configuration:

```bash
sudo systemctl enable --now docker
docker compose config --quiet
docker compose ps --services --status running
```

On a genuinely clean host, the final command should show no running
application services. Do not create a replacement empty database or start
the worker before restoring.

## Restore and start

Restore the latest tagged application snapshot while both application
services are stopped:

```bash
sudo env RESTIC_REPOSITORY='<configured-repository>' \
  RESTIC_PASSWORD_FILE=/etc/demand-forecast-kit/restic-password \
  ./scripts/restore-restic.sh --confirm
```

The script verifies the Restic repository before extraction, validates every
restored `.sqlite` and `.db` file with SQLite `integrity_check` and
`foreign_key_check`, assigns the state directory to UID/GID 10001, and leaves
services stopped. Preserve the script output as drill evidence. A failed
verification must stop the drill; do not start services or discard any
pre-existing state.

Start the deployment with Compose `up`, not `start`: a clean host has no
previously created containers. Compose will create the containers and wait for
API readiness before starting the worker:

```bash
docker compose up --build -d
docker compose ps
curl --fail --show-error http://127.0.0.1:8000/health/ready
```

Then run the application smoke check using a raw tenant-scoped `ops:read`
token supplied through the operator's secret manager:

```bash
export DEMAND_FORECAST_API_TOKEN='<tenant-scoped-ops-read-token>'
export DEMAND_FORECAST_API_URL=http://127.0.0.1:8000
./scripts/smoke-restored-deployment.sh
docker compose logs --tail=200 api worker
```

The smoke check proves API dependency readiness and at least one healthy
heartbeat visible to the authenticated tenant. It does not prove that every
business record is semantically correct, that ERPNext is reachable, or that
the backup schedule is enabled. The operator must separately validate a
representative set of restored tenant records and confirm that another
tenant's data is not visible through tenant-scoped operational APIs, persistence,
and worker status. The legacy `/v1/runs` and `/v1/artifacts` endpoints use a
shared registry by design; verify that tenant-only keys receive HTTP 403 for
those routes unless the separately reviewed `runs:shared` scope is explicitly
granted. Do not describe that shared registry as tenant-isolated.

## Record the drill

Capture the following in the change/incident record. Do not paste credentials,
raw tokens, or customer data.

| Field | Operator evidence |
|---|---|
| Source application commit | |
| Clean-host identifier and OS | |
| Restic repository identifier (no credentials) | |
| Snapshot ID and snapshot timestamp | |
| Drill start and finish (UTC) | |
| Restore command exit status | |
| Restic repository verification | |
| Restored SQLite files and integrity results | |
| Foreign-key violations (must be zero) | |
| API `/health/ready` HTTP result | |
| Tenant-scoped worker heartbeat result | |
| Representative tenant data validation | |
| Cross-tenant isolation validation | |
| Estimated recovery time | |
| Observed recovery point/data-loss window | |
| Exceptions, operator, and acceptance decision | |

Mark the drill accepted only after all checks pass and the service owner signs
off. Retain the previous state directory on an in-place restore until the API,
worker, and business-data checks pass. On a clean host, preserve the restored
snapshot and drill evidence under the organization's retention policy.

## Scheduled backup acceptance

The repository includes a root-run systemd oneshot service and persistent
daily timer (02:30 host local time with up to 20 minutes randomized delay).
Install the unit files, configure the root-only Restic environment, then
enable the timer as described in [the operations guide](../operations.md).
Verify the timer is listed, execute one scheduled run on the target host, and
inspect the service result and remote Restic snapshot list. A timer being
enabled is not evidence that an off-host backup succeeded. Confirm a snapshot
exists, run `restic check`, and periodically run the more expensive
`restic check --read-data` in a separately approved maintenance window.

Issue #74 remains open until an operator records a successful credentialed
off-host backup and an accepted restore drill on an independent clean host.
