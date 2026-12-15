# Inter-warehouse transfer allocation research

## Initial decision boundary

The first OR-Tools experiment is intentionally limited to one SKU, one planning timestamp, one planning period, and directed transfer lanes. The planning horizon defaults to seven days and is recorded in every plan; only lanes whose transit time fits the horizon are eligible. It returns recommendations only; it does not dispatch, reserve, or receive stock.

## Input contract

- Inventory is keyed by warehouse, SKU, lot, and one shared `as_of` timestamp. Optional `expires_at` values are timezone-aware timestamps; lots expired at the planning instant are excluded.
- `available_units` is the recorded available balance. Reserved, damaged, expired, and source-protection-floor quantities are subtracted before a lot can supply transfers.
- In-transit units are recorded but are not treated as immediately available source supply.
- Each lot has a handling class. A lane either declares one `handling_class` or an explicit `allowed_handling_classes` tuple; both the source lot and destination demand must be admitted by that lane policy.
- A lane is directed and has a unique stable `lane_id`, a three-letter uppercase currency code, integer unit cost in that currency's minor units, capacity, transit days, availability, a handling class or explicit handling-class allowlist, and a minimum remaining shelf-life threshold in days. Lanes whose transit days exceed the planning horizon are ineligible. All lanes in one plan must use the same currency; currency conversion is outside the model.
- Each destination demand is the shortage before committed inbound arrivals are netted, after the caller has already accounted for on-hand stock; it has required units, a non-negative priority, and a handling class. Priority affects only the penalty assigned to unmet demand; it is not a full service-level objective.
- Inbound shipments are separate records with shipment ID, destination, SKU, ETA, expected units, received units, lifecycle status, handling class, and received lot references. Only outstanding units from `in_transit` or `partially_received` shipments with ETA inside the explicit planning horizon reduce destination shortage. `planned`, `cancelled`, `received`, and out-of-horizon shipments do not reduce it.
- Received units are not netted a second time: each received quantity must already be represented by destination on-hand lot records, and the shipment's received-lot references are validated against those lots.
- All quantities are integer units. A plan and each allocation report the explicit lane currency; a plan with no lanes reports `currency: null`. `unmet_penalty_cost` and `total_cost` use the same currency minor-unit basis. No implicit currency conversion or mixed-currency objective is allowed.

## Optimization semantics

The model uses OR-Tools `SimpleMinCostFlow` after validating immutable input tuples and the explicit horizon. It rejects mixed currencies, duplicate lane IDs, invalid currency codes, and objectives that exceed signed 64-bit solver bounds. A dummy source represents unmet demand at a penalty greater than the maximum possible aggregate lane cost (maximum eligible unit cost × total destination demand). This makes minimizing unmet units lexicographically prior to lane-cost minimization; destination priority multiplies the unmet penalty. Real warehouse supply can either flow along a permitted lane or to a sink as unused surplus. This yields a complete diagnostic allocation even when network capacity or protected supply is insufficient.

A zero-net-demand plan short-circuits without importing OR-Tools. A deterministic priority-first, cheapest-lane greedy heuristic is retained as a transparent baseline. Stable lane IDs are unique within a plan and are the final deterministic tie-break key; allocations retain lane identity and currency. The report distinguishes actual lane transfer cost from the penalty cost assigned to unmet units. It reports unused source surplus, unmet destination demand, and deterministic lot-level allocations. The solver objective is checked against the signed 64-bit integer range before OR-Tools is loaded. The benchmark compares objective cost, transferred/unmet units, mean runtime, network size, and process-wide peak RSS (not solver-isolated). It never fabricates transfers across missing, unavailable, zero-capacity, or handling-incompatible lanes.

## Explicit non-goals

This initial model does not optimize multiple periods or SKUs jointly; fixed dispatch charges; vehicle routing; lot substitution; service-level penalties beyond the unmet-unit priority proxy; dynamic transit-time uncertainty; partial physical receipt execution; or WMS execution. It does enforce lot expiry at planning time and the lane's minimum remaining shelf life at expected arrival (`planning timestamp + transit days + threshold`); it does not model continuous shelf-life decay or uncertain transit. In-transit stock is not current source supply; only explicit outstanding inbound shipment quantities with eligible ETA/status are netted from destination demand.

## Evidence boundary

The CI fixtures are synthetic and validate conservation, capacity, protection floors, expiry/shelf-life eligibility, handling restrictions, lane identity/currency, deterministic tie-breaking, objective integer bounds, lane costs, and infeasibility reporting only. They do not establish actual logistics savings, service improvements, inventory accuracy, or real lane costs. Operational adoption requires authorized timestamped warehouse/lot snapshots and lane evidence with a common unit/currency convention.


## Latest exact-head validation

PR #436 was merged to `main` as `9e02a4cc7883de92d39320457afc59e219be16a6`. The contract-hardening head passed [CI](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/49504116603), [OR-Tools allocation and transitive-license review](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/49504116649), [UCI Online Retail real-data benchmark](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/49504116634), [reproducible benchmark workflow](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/49504116607), and [external acceptance-image validation](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/49504116623). Bencher full-profile steps were skipped under the free-tier limit; the successful workflow is not evidence of a full hardware profile. The historical first-run scenario table below remains the original synthetic comparison, not a new operational performance claim.

## First reproducible benchmark result

The exact-head [OR-Tools research workflow run](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/49490802019) used OR-Tools 9.15.6755 and 25 repetitions per deterministic synthetic scenario.

| Scenario | OR-Tools objective / transferred / unmet | Greedy objective / transferred / unmet | Greedy objective regret |
|---|---:|---:|---:|
| Competing destinations, global optimum | 20 / 8 / 0 | 104 / 4 / 4 | 84 |
| Capacity-constrained network | 56 / 19 / 0 | 56 / 19 / 0 | 0 |
| Unreachable demand | 7 / 0 / 7 | 7 / 0 / 7 | 0 |

The first case demonstrates why a global min-cost flow can outperform priority-first local allocation when destinations compete for constrained supply. The second shows equal objective quality on a case where the greedy choice is already optimal. The third confirms both methods expose unmet demand rather than inventing a transfer.

Mean runtimes were approximately 40.7/17.7 µs (OR-Tools/greedy) for the competing-destination case, 53.1/31.0 µs for the capacity-constrained case, and 18.1/7.7 µs for unreachable demand. The solver is slower on these tiny synthetic networks; this is not a throughput or production-performance claim. Process-wide peak RSS was 87.39 MB and is not isolated by solver or algorithm. No savings or service improvement is inferred from these synthetic objective values.


## Adoption decision

**Adopt OR-Tools SimpleMinCostFlow as an optional research/baseline capability only.** Keep it out of the default install and production replenishment path. The synthetic comparison shows a global-optimum advantage over the deterministic greedy rule when destinations compete for constrained supply, equality when greedy is already optimal, and explicit unmet demand when no lane exists. It does not establish operational savings or justify autonomous transfer execution. Production use requires authorized first-party lane costs, inventory snapshots, shipment ETAs/partial-receipt events, and an independently evaluated service/cost objective.

## License and distribution review

The optional extra pins OR-Tools 9.15.6755, whose upstream distribution is Apache-2.0. The package is installed from its upstream wheel; no OR-Tools source or binary is vendored into this repository or bundled into the project's wheel. The dedicated workflow emits a resolved dependency-license inventory for the solver environment so transitive notices can be reviewed alongside the pinned version. Downstream distributors must preserve the upstream Apache-2.0 license and NOTICE obligations for any redistributed OR-Tools artifacts and comply with each transitive dependency's recorded license. The project itself only declares the optional extra and does not redistribute those third-party binaries.
