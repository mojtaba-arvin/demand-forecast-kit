# Decision: validation work without premature operational dependencies

Date: 2026-12-09
Repository: demand-forecast-kit
Status: accepted working direction

## Decision summary

Keep product implementation moving independently from evidence that can only be obtained from external operators, external datasets, or a separately provisioned host. Do not convert an evidence limitation into a general product-development blocker.

Backup and backup observability are explicitly deferred. No new backup architecture, object-storage integration, Restic schedule, alerting, or restore acceptance work is in the current scope.

## 1. Independent operational data and Self-Data (#120, #75)

- Continue searching for a genuinely independent, rights-cleared operational source with observed inventory, purchase-order creation, physical receipt, and realized supplier lead-time semantics.
- Do not weaken provenance, license, source-independence, timestamp, or field-coverage criteria.
- Do not substitute synthetic data, sales-only datasets, scenario lead times, or mirrors for observed operational evidence.
- The lack of a qualifying public dataset does not block the product's local Self-Data workflow. Users must be able to ingest and evaluate their own authorized data locally, without uploading raw records or credentials to GitHub.
- Public benchmark and independent-retailer claims remain gated until the required evidence exists. Global retail calibration stays disabled.

## 2. Performance evidence (#31, #123)

- The existing full-profile benchmark harness, containerized runner, immutable image publication, and evidence publisher are repository-owned and already implemented.
- GitHub-hosted Actions Full Profile runs are useful reproducibility/CI evidence. They are not silently reclassified as dedicated-host calibration evidence.
- Under the current calibration contract, a calibrated baseline requires ten distinct manual workflow runs on one stable native Linux x86_64 reference runner, one source SHA, and matching workload/environment identity. Bencher Free/shared probes and ordinary GitHub-hosted runners do not satisfy that contract.
- Keep performance regression enforcement disabled until a valid ten-run batch has been calibrated and reviewed.
- This is not a blocker for product feature development or release of features whose correctness does not depend on performance claims. Do not claim a calibrated capacity or regression threshold before evidence exists.

## 3. ERPNext synthetic CI and live acceptance (#73, #121)

- Continue repository-owned connector work and deterministic tests in GitHub Actions without requiring a live Railway credential.
- CI tests must exercise the five-resource snapshot contract (Bin, Sales Invoice, Sales Invoice Item, Purchase Order, Purchase Order Item), pagination, repeatability/two-pass consistency, permission-filtered/empty reads, edits, cancellations, deletions, and fail-closed behavior.
- The expected-count manifest must be independently constructed from fixture setup/ground truth, not derived from the same API response being tested.
- The connector remains GET-only against ERPNext. Fixture creation/deletion is allowed only in an isolated synthetic test environment, never through the read-only connector.
- Railway live acceptance is a separate optional evidence layer. It requires a dedicated read-only identity and an independent owner-side count manifest; secrets must remain in protected secret storage and never enter repository files, logs, artifacts, or issue comments.
- Missing live credentials do not block connector implementation or synthetic CI coverage. Do not claim live acceptance until it is actually executed.

## 4. Backup and upstream backup observability (#122, #229)

- Defer both issues pending a defined deployment/operational requirement.
- Do not provision additional object storage, schedule backup jobs, implement backup alerts, or conduct restore drills as part of the current workstream.
- Do not spend current effort changing the upstream ERPNext backup implementation for #229.
- Revisit only when the supported deployment model, data durability requirements, RPO/RTO, and operational ownership are defined.

## 5. Evidence and release language

- Distinguish implemented code, automated synthetic tests, external operational evidence, and production acceptance.
- A passing CI workflow does not establish independent retailer replication, a calibrated performance baseline, or live ERPNext acceptance.
- Preserve exact source SHAs and workflow run IDs for all claims.
- No secrets or customer data are committed or uploaded as benchmark artifacts.

## Work sequencing

1. Improve and run the repository-owned synthetic ERPNext contract tests in CI.
2. Keep Self-Data ingestion/evaluation usable and continue the independent dataset qualification effort.
3. Run available GitHub-hosted Full Profile benchmarks as informative evidence; keep the dedicated-host calibration contract explicit until the ten-run evidence batch exists.
4. Keep #122 and #229 deferred.
