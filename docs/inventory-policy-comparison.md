# Replenishment scenario comparison

Use `compare_replenishment_scenarios` to compare at least two named replenishment policies against the exact same lead-time scenario set. Every scenario declares cumulative lead-time demand quantiles, realized lead-time demand, inventory position, and a positive lead-time duration. The result also reports the empirical lead-time-duration distribution across scenario origins, so variable lead times remain explicit rather than being collapsed into a single average. Periodic-review policies additionally require protection-period quantiles and realized demand for the full lead-time-plus-review horizon.

## Versioning and reproducibility

The result carries schema version, deterministic comparison ID, input fingerprint, output fingerprint, the complete scenario manifest, the exact policy definitions, random seed, bootstrap sample count, source kind, assumptions, and optional evidence reference. Identical inputs and settings produce identical fingerprints, ranking, and uncertainty intervals. No wall-clock timestamp is included in the fingerprinted result.

Observed scenario sets require a non-blank evidence reference. Simulated scenarios must be labelled `source_kind="simulated"` and include their generating assumptions. Scenario-level capacity constraints separately identify whether the capacity limit is observed or simulated; observed capacity requires its own evidence reference.

## Policy dimensions

Each `InventoryPolicy` defines underage/overage costs (the newsvendor target service quantile), holding/shortage costs, pack size, review cadence, safety-stock multiplier, and optional supplier MOQ/pack terms. Scenario-level `max_order_quantity` limits the feasible order after pack-size and supplier-term rounding. A capacity limit that cannot satisfy a positive supplier minimum order fails closed rather than silently violating contract terms.

## Reported outcomes

For every policy the comparison returns the existing inventory evaluation report plus deterministic 95% bootstrap percentile intervals for:
- Average realized cost per scenario.
- Unit fill rate.
- Cycle service level.

The report also exposes shortage units, ending inventory, ordered units, holding and shortage cost components, and the number of capacity-limited scenarios. The ranking sorts by average realized cost and breaks ties by policy name. It is advisory only.

## Safety and evidence boundaries

- All policies use identical scenarios; do not compare policies on different realized demand histories.
- Quantiles must describe cumulative demand over the full protection period. Do not sum marginal daily quantiles.
- Observed data and simulated assumptions must remain separately labelled.
- A scenario comparison is not empirical proof of forecast quality, inventory savings, or supplier performance.
- The API does not activate, register, or modify any policy. Existing policy registry activation and rollback remain explicit operations.
- Do not use a final holdout both to select a policy and to report unbiased final performance.
