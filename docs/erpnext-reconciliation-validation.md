# ERPNext live full-reconciliation validation (Issue #73)

**Status: BLOCKED — the disposable ERPNext site is provisioned and live; owner-issued dedicated read-only credentials, the independent five-resource count manifest, and source-side fixture verification are still unavailable to this run.**  
This document is the executable operator procedure and evidence template. It is not a claim that a live ERPNext validation passed.

## Current disposable-site infrastructure snapshot

The Railway validation environment is provisioned and healthy as of 2026-12-04:

- Project: `dfk-erpnext-validation`, environment: `production`, region: `iad`.
- ERPNext service: `https://erpnext-production-fd103bda.up.railway.app`, source `two-workspaces/erpnext` branch `main`, commit `0cd2cd824edfb5352943afc7104336bb1faecc7a`; latest deployment status `SUCCESS`.
- Database service: `mariadb:11.8.10`; latest deployment status `SUCCESS`.
- Both services have one replica and persistent 500 MB volumes; the environment reports zero service issues.

This confirms infrastructure availability only. It does not prove that the site contains synthetic-only data, that the dedicated integration identity exists, that its effective permissions are least-privilege, or that the owner-verified count manifest is correct. The owner must confirm those conditions and issue the dedicated read-only API credentials through the approved secret channel before running the procedure.


## Scope and safety

Validate the operator-triggered `demand-forecast-erpnext-reconcile` command from PR #71 against a disposable, isolated ERPNext site. The connector must issue **GET requests only**. The only writes in this exercise are deliberate fixture setup/cleanup by the disposable-site owner and local SQLite reconciliation by the command.

Never point this procedure at production. Never use an Administrator token or a human user's API key. Never put API keys, API secrets, customer names, invoice numbers, item codes, supplier names, raw payloads, or database contents in this repository or the report.

The command reads all five resources twice (all pages): Bin, Sales Invoice, Sales Invoice Item, Purchase Order, and Purchase Order Item. It requires an independent owner-verified count manifest and compares the raw source counts before any local mutation. Frappe offset pagination is not a transactionally consistent snapshot. Run in a quiet source window with no concurrent import/reconciliation for the same tenant/warehouse.

## Prerequisites and owner-only actions

The disposable-site owner must provide:

1. An isolated disposable site with no customer/production data and permission to create, cancel, edit, and hard-delete test fixtures.
2. Exact site URL through the approved secret channel, plus the exact ERPNext and Frappe versions/build identifiers.
3. A dedicated enabled **System User** named for this integration (not Administrator), with a unique API key/secret issued for this test and a documented expiry/revocation plan.
4. A least-privilege role assignment that grants read/list access only to the five required DocTypes. No create, write, submit, cancel, delete, import, export, report, or broad administrative permissions. Review all roles and User Permissions attached to the user; Frappe role grants are not a per-token DocType allow-list.
5. Confirmation that the integration user can list and read records in the intended warehouse/company scope for:
   - `Bin`
   - `Sales Invoice`
   - `Sales Invoice Item`
   - `Purchase Order`
   - `Purchase Order Item`
6. A disposable test company, warehouse, at least three SKUs, a supplier, and fixture documents with synthetic data only. Arrange at least five records in each listable resource so a page size of two necessarily exercises multiple pages. Include records both inside and outside the intended warehouse/company scope.
7. A named owner/operator available to make controlled source-side changes and restore/clean fixtures. The integration user must not be used for fixture setup or cleanup.

**Do not ask the owner to send credentials in chat or commit them.** Enter them only into the protected environment of the host running the test.

### Version and identity capture

On the disposable ERPNext bench host, the owner captures and supplies the output of:

```bash
bench version
```

Record the exact ERPNext and Frappe versions, app revisions if available, site timezone, and test timestamp. With the dedicated token, verify identity without printing the token:

```bash
curl --fail --silent --show-error \
  -H "Authorization: token ${DEMAND_FORECAST_ERPNEXT_API_KEY}:${DEMAND_FORECAST_ERPNEXT_API_SECRET}" \
  "${DEMAND_FORECAST_ERPNEXT_URL%/}/api/method/frappe.auth.get_logged_user"
```

The response must identify the dedicated Integration User. Do not retain raw command traces containing headers or environment values.

## Permission and read-only preflight

For each of the five DocTypes, use the authenticated integration identity to:

1. List all pages with an explicit small page size (2), stable ordering, and only the `name` field. Continue until a short page is returned.
2. Record page count, total record count, and whether the resource is intentionally scoped/filtered. Compare against an independently obtained count from the site owner under the same company/warehouse and filters.
3. GET an individual document by name for at least one permitted record, including a child row from each child DocType. A successful list alone does not establish single-document read access.
4. Verify that inaccessible records are excluded and that an explicit single-record GET for a deliberately out-of-scope record is denied/not found according to the site's permission model.
5. Verify the integration user's effective role permissions do not include any write/create/submit/cancel/delete action on these DocTypes.

Example read-only list request (repeat for each DocType; URL-encode the JSON query parameters):

```bash
curl --fail --silent --show-error -G \
  -H "Authorization: token ${DEMAND_FORECAST_ERPNEXT_API_KEY}:${DEMAND_FORECAST_ERPNEXT_API_SECRET}" \
  "${DEMAND_FORECAST_ERPNEXT_URL%/}/api/resource/Bin" \
  --data-urlencode 'fields=["name"]' \
  --data-urlencode 'limit_start=0' \
  --data-urlencode 'limit_page_length=2' \
  --data-urlencode 'order_by=modified asc, name asc'
```

Use the same parameters for subsequent offsets (2, 4, ...). For child DocTypes, apply a parent/warehouse filter appropriate to the test fixture, and separately verify that the role can list/read child records in that scope. Do not use `frappe.get_all` as proof: it bypasses user permissions. Use the REST resource API or `frappe.get_list` semantics under the Integration User.

Before any reconciliation, capture the disposable site's source-side record counts and a redacted inventory of fixture IDs (stable synthetic aliases only). Create an owner-verified JSON manifest containing exactly these five non-negative integer counts:

```json
{
  "Bin": 0,
  "Sales Invoice": 0,
  "Sales Invoice Item": 0,
  "Purchase Order": 0,
  "Purchase Order Item": 0
}
```

The zeros above are a schema example only; replace them with the independently verified counts. Do not use the example values unless the owner has confirmed that every corresponding resource is actually empty. Store the file outside the repository and pass it with `--expected-counts-file`.

Count using the connector's exact query scope:
- `Bin`: records for the target warehouse.
- `Sales Invoice`: all site-wide headers with `docstatus in [1, 2]` (the connector does not apply a warehouse filter to headers).
- `Sales Invoice Item`: raw child rows for submitted Sales Invoice parents, filtered to the target warehouse.
- `Purchase Order`: all site-wide headers with `docstatus in [1, 2]` (the connector does not apply a warehouse filter to headers).
- `Purchase Order Item`: raw child rows for submitted Purchase Order parents, filtered to the target warehouse.

The child-row counts are captured before the connector aggregates duplicate item codes into local per-SKU lines. The manifest must be produced through an independent owner/Administrator read path, not by the restricted integration identity whose visibility is being tested. Record its digest with `sha256sum /secure/path/expected-counts.json` and include the digest in the redacted report.

## Controlled test matrix

Run the following cases sequentially. Use a fresh local SQLite database and a dedicated test tenant/warehouse for each full scenario, or take a verified local backup before each destructive phase.

| Case | Source-side setup/change by owner | Expected observation |
| --- | --- | --- |
| Pagination | At least 5 Bin, Sales Invoice, Sales Invoice Item, Purchase Order, and Purchase Order Item rows; command page size 2 | Every page is consumed; totals equal independently verified in-scope counts; no duplicate or skipped names |
| Repeatability | No source changes between two complete reconciliations | Both passes have identical ordered snapshots; second local application is idempotent |
| Hard-deleted Bin | Import a Bin, then owner hard-deletes that disposable Bin after baseline | Local ERPNext-owned quantity becomes zero with a deletion fence/tombstone; a newer manual inventory snapshot remains authoritative |
| Hard-deleted invoice | Import a submitted synthetic invoice and its lines, then owner hard-deletes it | Its contribution is removed, affected SKU/day totals recomputed, and source-inactive tombstone prevents stale incremental replay |
| Cancelled invoice | Import a submitted invoice, then owner cancels it | Demand contribution is removed and cancellation is reflected; no source write is made by connector |
| Edited invoice | Change quantities/date/warehouse on a synthetic invoice between incremental imports | Prior contribution is replaced, not double-counted; edits outside the target warehouse remove the old warehouse contribution |
| Hard-deleted PO | Import an open/partially received PO, then owner hard-deletes it | Local order is cancelled; remaining inbound quantity is removed; stale incremental event cannot resurrect it |
| Permission-filtered parent resource | Remove list/read permission or restrict Bin, Sales Invoice, or Purchase Order while local imports exist | The API may return a stable partial list; the owner manifest count differs, so reconciliation aborts before local mutation |
| Permission-filtered child resource | Restrict Sales Invoice Item or Purchase Order Item while parent headers remain visible | Raw child-row counts are compared with the owner manifest before aggregation; any mismatch aborts before local mutation |
| Genuine empty resource | Owner verifies complete list/read permission and confirms a resource is truly empty | Default invocation refuses unexpected empty snapshot when local records exist; `--allow-empty-snapshot` is used only after this independent verification |
| Source changes between passes | Owner changes a fixture during the controlled double-read window | Snapshot mismatch aborts before local deletion/reconciliation writes |
| Manual inventory ownership | Record a manual local inventory snapshot newer than the imported Bin | Full reconciliation and subsequent incremental import preserve manual quantity/source |
| Stale replay | Replay an event older than the deletion/cancellation fence | Deleted/cancelled invoice contribution and PO/Bin state are not resurrected |

The permission-filtered case must not be “fixed” by routinely passing `--allow-empty-snapshot`. That flag is an exceptional operator acknowledgement for a genuinely empty parent resource after independent permission verification, not a bypass for incomplete reads.

**Fail-closed count protection:** two matching reads alone do not prove complete visibility. The hardened command now requires an exact five-resource owner manifest, counts raw Sales Invoice Item and Purchase Order Item rows before aggregation, and compares all five observed counts with the manifest after both reads agree. A missing, malformed, negative, boolean, extra-key, or mismatched count fails before any local reconciliation mutation. The local unexpected-empty safeguard also covers both child resources, so a genuine zero count cannot silently clear locally populated child state without `--allow-empty-snapshot`. This detects stable permission-filtered omissions when they change a resource count. A count-only manifest cannot rule out a same-count substitution (one row hidden and another unexpected row visible), nor does it make Frappe offset pagination transactional. The owner must use the exact documented filters, review the scope, and keep the source quiet. The manifest is an operator attestation, not a cryptographic proof; if the owner cannot establish it, stop and do not run. A future stronger contract could add owner-generated per-resource name digests if the live site demonstrates that count equality is insufficient.

## Execute the reconciliation

Run this on the host that owns the test SQLite database, after confirming no sync or reconciliation is active for this tenant/warehouse. Use the isolated site URL and dedicated read-only credentials in the protected environment only:

```bash
export DEMAND_FORECAST_ERPNEXT_URL='https://<disposable-site>'
# Populate the next two variables from the approved secret store; never echo them.
export DEMAND_FORECAST_ERPNEXT_API_KEY='...'
export DEMAND_FORECAST_ERPNEXT_API_SECRET='...'

demand-forecast-erpnext-reconcile \
  --database ./state/erpnext-issue-73.sqlite \
  --tenant-id erpnext-issue-73 \
  --warehouse-id <synthetic-warehouse-id> \
  --page-size 2 \
  --expected-counts-file /secure/path/expected-counts.json \
  --confirm-full-snapshot
```

Do not use `--allow-empty-snapshot` in the initial run. The JSON result includes both `expected_snapshot_counts` and `source_snapshot_counts` for all five resources. Capture stdout only after confirming it contains no source/customer identifiers. Capture process exit status and sanitized stderr. Keep the local database private; inspect it with application store APIs or a local test script and report only aggregate counts and pass/fail.

For each destructive source-side case, repeat the preflight, incremental import as applicable, full reconciliation, local-state assertions, and stale-event replay assertion. Keep the source quiet during both full-snapshot passes.

## Local assertions and acceptance

Verify using the local store and targeted test fixtures:

- Invoice demand contributions, per-SKU/day totals, and invoice-ID membership match the current permitted source snapshot.
- Cancelled, hard-deleted, or no-longer-in-scope invoice contributions are absent; tombstone/source-inactive state exists and rejects events at or before its source-time fence.
- Missing purchase orders are cancelled and no longer contribute confirmed inbound quantity; an older source modification cannot restore them.
- Missing Bin records are zeroed/tombstoned only when ERPNext still owns the latest local inventory snapshot. Manual/other-source ownership is preserved.
- Resource watermarks advance only after successful application.
- An HTTP/auth error, malformed response, transport failure, or mismatch between full reads aborts before deletion reconciliation. A short page terminates pagination by design. A stable permission-filtered non-empty subset is not currently distinguishable from a complete result by the command alone; owner-count preflight is mandatory and any mismatch blocks execution.
- Repeating the same verified snapshot does not change effective local state or create duplicate demand/inbound records.
- The integration user's audit trail shows only GET requests from the connector. Confirm there were no POST, PUT, PATCH, or DELETE requests attributable to the integration user.
- The connector makes no ERPNext document, stock ledger, or accounting changes. Local SQLite mutations are expected and are the only mutations performed by the command.

A two-pass match reduces but does not eliminate source races; it is not a transactional source snapshot. Acceptance requires a quiet source window and owner-confirmed fixture change log.

## Redacted report template

Copy this template into the issue/PR validation evidence after execution. Replace every placeholder. Do not include names, URLs, credentials, raw API payloads, invoice numbers, SKU/item codes, supplier names, or customer data.

```text
Issue: #73
Validation status: NOT RUN / PASS / FAIL
Run timestamp (UTC):
Disposable site alias:
ERPNext exact version/build:
Frappe exact version/build:
Site timezone:
Connector commit:
Integration identity: dedicated read-only user (alias only)
Effective roles reviewed: yes/no
Write permissions absent on all five DocTypes: yes/no
Owner-verified count manifest source (independent privileged read):
Expected-count manifest SHA-256:
Observed/expected count equality for all five resources: yes/no
Stable partial permission-filtered list protection: pass/fail
Connector HTTP methods observed: GET only / unexpected methods

Resource                  Pages (page size 2)   Listed count   Single GET   Owner count match
Bin                       ...                   ...            pass/fail    pass/fail
Sales Invoice             ...                   ...            pass/fail    pass/fail
Sales Invoice Item        ...                   ...            pass/fail    pass/fail
Purchase Order            ...                   ...            pass/fail    pass/fail
Purchase Order Item       ...                   ...            pass/fail    pass/fail

Scenario                                  Result   Redacted evidence/reference
Pagination and complete counts           ...
Two identical snapshots                  ...
Hard-deleted Bin + tombstone              ...
Hard-deleted invoice + tombstone          ...
Cancelled invoice                         ...
Edited invoice                            ...
Hard-deleted PO + stale replay            ...
Permission-filtered read fails closed     ...
Genuine empty-resource acknowledgement    ...
Between-pass source mutation abort        ...
Manual inventory ownership preserved      ...
No ERPNext writes/ledger changes          ...

Command exit status:
Sanitized reconciliation result counts:
Local assertions:
Unresolved compatibility gaps:
Owner/operator confirmation:
Credential revoked/rotation confirmed:
```

Report the five expected and observed source counts separately from the command's local reconciliation counters. The current CLI output explicitly includes both five-resource count maps; verify they match the owner manifest.

## Owner handoff checklist

- [ ] Disposable site and isolated synthetic fixture data are ready.
- [ ] Owner has recorded exact ERPNext/Frappe versions and site timezone.
- [ ] Dedicated Integration User and read-only API key are created; no Administrator/human token is used.
- [ ] Owner has independently verified complete list/read permissions for all five DocTypes and scoped child-row visibility.
- [ ] Owner has created the exact five-resource expected-count manifest from an independent privileged read path and recorded its SHA-256.
- [ ] The CLI's expected and observed counts match for all five resources; any mismatch or missing manifest aborts before local mutation.
- [ ] Page-size-two fixture data exists in every resource.
- [ ] Owner has scheduled a quiet source window and is available for controlled source-side edits/cancellations/hard deletes.
- [ ] Test host has the package, isolated SQLite path, and protected environment variables configured.
- [ ] Redacted evidence is recorded and credentials are revoked/rotated after validation.

## References

- Repository operator runbook: [docs/operations.md](operations.md#operator-triggered-full-reconciliation)
- Design decision: [ADR 0013](adr/0013-erpnext-hard-delete-reconciliation.md)
- Frappe REST API: https://docs.frappe.io/framework/user/en/api/rest
- Frappe REST integration guide: https://docs.frappe.io/framework/user/en/guides/integration/rest_api
- Frappe database API: https://docs.frappe.io/framework/user/en/api/database

Root `AGENTS.md` is present on the current default branch. Follow its evidence, branch, security, and dataset constraints; this runbook supplements but does not override repository guidance.
