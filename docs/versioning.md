# Versioning and release policy

This project has several independently versioned contracts. A version from one
domain must never be copied into another domain merely to make the numbers
look aligned. Compatibility is coordinated through explicit metadata and
tests, not by forcing one shared version.

## Version authorities

| Domain | Authority | Current contract / rule |
| --- | --- | --- |
| Python distribution | `pyproject.toml` `[project].version`; exported as `demand_forecast_kit.__version__` | Currently `0.1.0`; pre-1.0 SemVer. Release tags match this value. |
| HTTP API compatibility | Versioned route prefix | Current public routes use `/v1`. Increment the API major path only for an incompatible HTTP contract; additive changes remain within the current major when safe. |
| OpenAPI distribution metadata | `info.version` | Reports the Python distribution version, not the API major. It must derive from the single `__version__` constant. |
| Forecast model | Adapter/model `model_id` and `model_version` | Assigned independently by each model implementation or registered artifact. Preserve the exact version in every run, evaluation, and activation record. |
| Serialized data/evaluation contract | Contract-local `schema_version` | Each artifact or payload owns its schema version. Do not introduce or infer a single project-wide schema number. |
| Database persistence | Store-specific migration history and migration code | Independent from package, API, model, and serialized-artifact versions. A migration of one store does not imply a version change in another store. |
| Exact artifact bytes | SHA-256 digest and media type | Content identity, not a semantic version. Stored model and run artifacts are immutable and verified against their digest. |
| Build/release artifacts | Distribution version plus SHA-256 checksums | Wheel and sdist belong to a package release. OCI/reference runner images are digest-bound test evidence, not product releases. |

## Compatibility and change rules

### Python distribution

The package starts at `0.1.0`. Until a stable public API is declared, use
pre-1.0 semantic versioning:

- **PATCH**: backward-compatible fixes and documentation corrections.
- **MINOR**: backward-compatible features and additive public contracts.
- **BREAKING pre-1.0 changes**: document explicitly and increment the minor
  version when consumers may need to adapt.
- **1.0.0**: only after the public Python, CLI, and optional HTTP contracts are
  reviewed and the release checklist is satisfied.

A release tag must match the package version in `pyproject.toml`. Keep the
package version and exported `__version__` synchronized; do not duplicate
release literals in API metadata or health responses.

### HTTP API

The route prefix (currently `/v1`) is the API compatibility boundary. It is
independent of the Python distribution version: package `0.2.0` may continue
to serve API `/v1`, and a future API `/v2` does not require the Python
distribution to share the number 2. OpenAPI `info.version` describes the
software build and therefore follows the package version; it is not the route
major.

Do not silently change request/response semantics within an existing API
major. Additive fields must remain safe for existing clients. Incompatible
changes require a new route major or an explicitly documented migration
window, with contract tests for both sides when a compatibility window exists.

### Forecast models and registered artifacts

A model version identifies one immutable model implementation/configuration or
trained artifact under its stable `model_id`. It is not the package version,
API version, or schema version. Assign a new model version whenever weights,
training data/cutoff, model parameters, adapter behavior, or forecast semantics
change in a way that can alter predictions.

Every registered model version remains bound to its exact artifact SHA-256,
evaluation-report SHA-256, media type, and validation evidence. Activation and
rollback move only the tenant-scoped active pointer; they must not rewrite or
delete previous model versions. Runs and evaluation reports record the exact
model ID/version used.

### Schemas and persistence

Version each serialized contract independently. A schema change to a forecast
artifact does not automatically change the backtest-report schema, benchmark
manifest, dataset input contract, or operational telemetry schema. Keep the
schema version beside the payload and test readers/writers against the exact
contract version they claim to support.

- Additive, backward-compatible fields may remain within the current schema
  version when the contract explicitly permits unknown/additional fields.
- Incompatible field meaning, required-field, encoding, or interpretation
  changes require a new schema version and a documented reader/writer migration.
- Never relabel old bytes with a new schema version. Migrate by producing a new
  artifact and retaining the old immutable artifact where retention policy
  requires it.
- SQLite schema migrations are store-specific. Keep migration identifiers and
  migration tests separate from serialized JSON `schema_version` values.

### Artifacts and provenance

SHA-256 identifies exact bytes and is the integrity/provenance key for immutable
artifacts; it is not a substitute for a model, schema, API, or package version.
Persist source dataset fingerprints, model ID/version, schema version, split
configuration, seeds, and software version alongside evaluation evidence when
those fields apply.

Wheel and source distributions are versioned with the package. Their release
candidate workflow builds both, validates metadata, installs each in a clean
environment, smoke-tests CLI entry points, and publishes SHA-256 checksums as
workflow artifacts. Reference image releases/tags are immutable runner-image
evidence and must not be presented as a package release.

## Release qualification

The release-candidate workflow runs quality and security checks, builds both
wheel and source distribution, installs each distribution in a separate clean
virtual environment, smoke-tests both CLI entry points, and publishes checksums
as workflow artifacts.

The workflow does not publish to PyPI or create a GitHub Release. Those actions
require an explicit publishing credential and a separate supply-chain review.
A green software build does not waive independent observed-data, forecast
accuracy, lead-time calibration, or operational acceptance gates in
`docs/release-checklist.md`.
