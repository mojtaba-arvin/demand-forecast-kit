# Point-in-time feature snapshots v1

The feature snapshot contract is defined by
[\`schemas/feature-snapshot-v1.schema.json\`](../schemas/feature-snapshot-v1.schema.json)
and implemented by \`demand_forecast_kit.feature_snapshots\`.

## Time semantics

Every feature record carries two separate timestamps:

- \`event_time\`: when the fact applies in the business world.
- \`available_at\`: when the forecasting system could first have known that value.

A snapshot is built for one timezone-aware \`forecast_origin\`. Only records with
\`available_at <= forecast_origin\` are accepted. This is the information-set
boundary: late-arriving facts and post-origin corrections are rejected even
when their event time is historical.

\`value_status\` is explicit:

| Status | Meaning | Allowed event time |
|---|---|---|
| \`observed\` | Actual value known by the origin | At or before origin |
| \`known_future\` | A committed/known plan (e.g. calendar or approved promotion) | After origin |
| \`forecasted\` | A model-produced future value available by origin | After origin; model ID/version required |
| \`missing\` | Value intentionally unavailable at origin | Past or future; null value and reason required |

A future actual cannot be relabelled as known future. A forecasted future
feature must include the forecast model identity. A late observation cannot
enter an earlier snapshot. The builder does not impute, forward-fill, clip, or
coerce units.

## Provenance and reproducibility

Each observation includes feature and series identity, unit, source ID,
source SHA-256 fingerprint, transformation ID/version, event/availability
timestamps, and explicit missingness or forecast-model provenance. Duplicate
series/feature/event-time keys are rejected.

Snapshot timestamps are normalized to UTC. The snapshot ID is a SHA-256 digest
over canonical JSON containing the contract version, forecast origin, and
sorted observations. Input ordering therefore does not change the identity.
Deserialization validates the v1 shape and recomputes the digest; a payload
whose content does not match its ID is rejected.

This is a local contract. It requires no provider, API credential, network
connection, or external feature store.

## Example

\`\`\`python
from datetime import datetime, timedelta, timezone

from demand_forecast_kit import FeatureObservation, build_feature_snapshot

origin = datetime(2026, 12, 1, tzinfo=timezone.utc)
promotion = FeatureObservation(
    feature_id="promotion_plan",
    series_id="sku-17:warehouse-2",
    event_time=origin + timedelta(days=7),
    available_at=origin - timedelta(days=2),
    value=True,
    value_status="known_future",
    unit="boolean",
    source_id="approved-promotion-plan",
    source_fingerprint="sha256:" + "a" * 64,
    transform_id="identity",
    transform_version="1.0",
)

snapshot = build_feature_snapshot([promotion], forecast_origin=origin)
print(snapshot.snapshot_id)
\`\`\`

For a future-unknown weather value, either omit the feature or include an
explicit \`missing\` record with a reason. If a weather forecast is supplied,
use \`value_status="forecasted"\` and record the forecast model ID and version.
Do not pass the realized future weather value into the snapshot.

## Relationship to forecast artifacts

The forecast artifact's \`feature_snapshot_id\` must equal the snapshot ID used
to build that forecast. Use \`no-exogenous-features\` only when no exogenous
features were used. This links forecast outputs to the exact point-in-time
feature set without requiring the artifact consumer to load a feature provider.
