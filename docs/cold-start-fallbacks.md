# Cold-start and sparse-series fallback policy

The `ColdStartRouter` classifies a series at a specific forecast origin and returns a deterministic, versioned `ColdStartDecision`. It does not replace `ModelRouter`: established series are delegated to the existing evidence-based routing path.

## Default policy

The defaults are configurable software guardrails, not empirically fitted thresholds or claims of model superiority:

| Setting | Default | Meaning |
|---|---:|---|
| `min_history_observations` | 28 | Minimum observations before normal routing |
| `min_nonzero_observations` | 3 | Minimum non-zero demand periods |
| `max_intermittent_nonzero_rate` | 0.20 | At or below this non-zero share, classify as intermittent |
| `min_peer_population` | 5 | Minimum compatible peers before peer-transfer eligibility |
| `required_peer_feature_ids` | empty | Explicit target-series metadata fields required for peer eligibility; empty disables it |

The policy version and actual thresholds are included in each decision record. Tune thresholds only with chronological, cohort-specific evaluation; do not treat these defaults as validated across retailers or demand domains.

## Cohort outcomes

- **Zero history:** abstain. A peer-transfer candidate is eligible only when the policy explicitly lists required feature IDs, the target-series feature snapshot has the exact forecast origin, every required value is observed or known-future and available at that origin, and the compatible peer count is accompanied by its own availability timestamp no later than the forecast origin. The current package does not implement a peer-transfer model, so it still abstains rather than inventing a forecast.
- **Out of domain:** abstain when a peer search was requested but the compatible peer population is below the configured minimum.
- **Short history:** use `seasonal-naive` only if registered; identify its marginal uncertainty as uncalibrated. Otherwise abstain.
- **Sparse:** when the history minimum is met but fewer than the configured number of periods contain non-zero demand, use the same explicit baseline or abstain.
- **Intermittent:** prefer registered `croston-optimized`, then `tsb`, only when history is at least `max(min_history_observations, 2 * horizon + 1)`. Otherwise use the uncalibrated seasonal-naive baseline or abstain.
- **Eligible:** do not select a fallback; continue through the existing `ModelRouter`.

Croston/TSB decisions report conformal intervals only when their minimum history requirement is met. Seasonal-naive decisions explicitly report `uncalibrated_baseline`. An abstention reports `unavailable`; no confidence or calibrated interval is implied.

## Example

Install the optional StatsForecast adapters before registering Croston/TSB: `pip install "demand-forecast-kit[stats]"`.

```python
from demand_forecast_kit import ColdStartPolicy, ColdStartRouter
from demand_forecast_kit.models import CrostonAdapter, SeasonalNaiveAdapter, TSBAdapter

router = ColdStartRouter(
    [
        SeasonalNaiveAdapter(season_length=7),
        CrostonAdapter(variant="optimized"),
        TSBAdapter(),
    ],
    policy=ColdStartPolicy(
        version="retail-v1",
        min_history_observations=28,
        min_nonzero_observations=3,
        max_intermittent_nonzero_rate=0.20,
        min_peer_population=5,
        required_peer_feature_ids=("category", "brand"),
    ),
)

decision = router.select(
    "sku-123:store-1",
    history,
    forecast_origin="2026-01-01T00:00:00Z",
    horizon=7,
)
if decision.abstained:
    # Preserve the typed reason; do not silently substitute demand.
    print(decision.to_dict())
elif decision.selected_model_id is not None:
    # Resolve the selected adapter and call its normal predict method.
    print(decision.to_dict())
else:
    # The series is eligible for the existing ModelRouter.
    print(decision.to_dict())
```

The returned decision is JSON-compatible and includes cohort, selected model/version, fallback reason, history counts, minimum history, peer population and its availability timestamp, feature snapshot identity, uncertainty method, and limitations.

## Evidence boundary

All tests use synthetic fixtures. This policy does not prove independent retailer accuracy, calibrate global lead-time demand, activate a production model, or authorize inventory actions. Issues [#75](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/75) and [#120](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/120) remain separate empirical evidence gates.
