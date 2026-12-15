# Inter-warehouse transfer allocation research

## Initial decision boundary

The first OR-Tools experiment is intentionally limited to one SKU, one planning timestamp, one planning period, and directed transfer lanes. It returns recommendations only; it does not dispatch, reserve, or receive stock.

## Input contract

- Inventory is keyed by warehouse, SKU, lot, and one shared `as_of` timestamp.
- `available_units` is the recorded available balance. Reserved, damaged, expired, and source-protection-floor quantities are subtracted before a lot can supply transfers.
- In-transit units are recorded but are not treated as immediately available source supply.
- Each lot has a handling class. A lane can move only lots whose handling class matches the lane and destination demand.
- A lane is directed and defines integer unit cost, capacity, transit days, availability, and handling class.
- Each destination demand has required units and a non-negative priority. Priority affects only the penalty assigned to unmet demand; it is not a full service-level objective.
- All quantities are integer units. Lane costs are integer cost units in one caller-defined currency/unit basis; currency conversion is outside this model.

## Optimization semantics

The model uses OR-Tools `SimpleMinCostFlow`. A dummy source represents unmet demand at a penalty greater than the maximum possible aggregate lane cost (maximum eligible unit cost × total destination demand). This makes minimizing unmet units lexicographically prior to lane-cost minimization; destination priority multiplies the unmet penalty. Real warehouse supply can either flow along a permitted lane or to a sink as unused surplus. This yields a complete diagnostic allocation even when network capacity or protected supply is insufficient.

A deterministic priority-first, cheapest-lane greedy heuristic is retained as a transparent baseline. The report distinguishes actual lane transfer cost from the penalty cost assigned to unmet units. It reports unused source surplus, unmet destination demand, and deterministic lot-level allocations. The benchmark compares objective cost, transferred/unmet units, mean runtime, network size, and process-wide peak RSS (not solver-isolated). It never fabricates transfers across missing, unavailable, zero-capacity, or handling-incompatible lanes.

## Explicit non-goals

This initial model does not optimize multiple periods or SKUs jointly; fixed dispatch charges; vehicle routing; expiry during transit; shelf-life consumption; lot substitution; service-level penalties beyond the unmet-unit priority proxy; dynamic transit-time uncertainty; partial physical receipts; or WMS execution. In-transit stock is not netted into the current source supply or destination demand because arrival-time and partial-receipt semantics are not yet modeled.

## Evidence boundary

The CI fixtures are synthetic and validate conservation, capacity, protection floors, lane costs, and infeasibility reporting only. They do not establish actual logistics savings, service improvements, inventory accuracy, or real lane costs. Operational adoption requires authorized timestamped warehouse/lot snapshots and lane evidence with a common unit/currency convention.
