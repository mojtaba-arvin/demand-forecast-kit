# Tenant-scoped persistent model artifacts and activation

ModelArtifactRegistry stores opaque model bytes in a SHA-256 content-addressed
directory and immutable metadata/evaluation references in SQLite. Metadata,
active pointers and activation history are scoped by `tenant_id`. Identical
bytes may be physically deduplicated, but every read first requires a matching
tenant-owned metadata record. The registry is single-host, not a distributed
serving control plane.

## Register a candidate

A candidate version is immutable and must be accompanied by non-empty
out-of-sample evaluation evidence, a finite non-negative validation MAE, and
a positive validation sample count:

    from demand_forecast_kit.model_registry import ModelArtifactRegistry

    registry = ModelArtifactRegistry("state/models.sqlite", "state/model-artifacts")
    candidate = registry.register_artifact(
        "tenant-a",
        "my-forecast-model",
        "2026.11.1",
        model_bytes,
        evaluation_report=evaluation_json_bytes,
        media_type="application/vnd.example.forecast-model",
        validation_mae=2.41,
        validation_sample_count=840,
        metadata={"dataset_fingerprint": "sha256:...", "seed": 42},
    )

The registry does not assume a serialization format and never unpickles or
executes stored bytes. The application must provide a reviewed loader for its
own media type. Model bytes and evaluation reports are verified against their
SHA-256 digests every time they are read.

## Explicit activation and rollback

Activation is tenant-scoped and requires the version expected to be active:

    registry.activate(
        "tenant-a", "my-forecast-model", "2026.11.1",
        expected_active_version=None,
    )
    registry.rollback(
        "tenant-a", "my-forecast-model", "2026.10.4",
        expected_active_version="2026.11.1",
    )

Rollback names its target version; the registry does not guess which version
should be restored. Both operations append immutable history. The same
model_id/model_version may exist independently in two tenants, with separate
metadata and active pointers. Cross-tenant reads, listings, activation and
rollback resolve as not found.

## Legacy registry migration

The previous schema did not record tenant ownership. It is unsafe to guess
which tenant owns those global records. When legacy rows are present, registry
startup therefore requires an explicit mapping:

    DEMAND_FORECAST_LEGACY_MODEL_TENANT_ID=tenant-a

The worker CLI passes this value to the registry migration. All pre-existing
artifact records, active pointers and activation history are migrated into
that one named tenant inside a SQLite transaction. The old tables are retained
as `*_legacy_v1` rollback copies and are never queried by the application.
Do not map shared legacy state to multiple tenants. If the original owner is
unknown, stop deployment and resolve ownership before migration; do not expose
the registry to untrusted tenants. Back up the SQLite database and artifact
directory together before upgrading.

## Boundaries

- SQLite and the local artifact directory are single-host components.
- Evaluation metrics are provenance supplied by the registering caller; the
  registry validates their shape, not the statistical validity of the experiment.
- No model is automatically activated because its validation MAE is lower.
- Model bytes and evaluation reports are not directly addressable without a
  tenant-scoped metadata lookup and digest verification.

## Worker integration

The operational worker resolves selected model versions and active pointers
within the current tenant. In registry mode, a selected non-baseline model is
usable only when its exact version is active for that tenant and a reviewed
loader is registered for its media type. The loader receives digest-verified
opaque bytes and tenant-owned immutable metadata; its returned adapter identity
is checked before use.

Missing active versions, missing loaders, digest/read failures, loader errors,
and adapter identity mismatches preserve the deterministic seasonal-naive
fallback. Loaded adapters are cached by immutable artifact digest and tenant
identity. Loader code is registered by the application; artifact metadata
never selects or imports executable code.
