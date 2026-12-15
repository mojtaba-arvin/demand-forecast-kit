# Safety-stock and Stockpyl comparison

See the [research comparison protocol](research/stockpyl-safety-stock-comparison.md) for the parameter grid, metric definitions, and evidence boundaries.

## Decision question

The current `reorder_point` selects a cumulative lead-time demand quantile for a declared service target. `safety_stock` reports the non-negative buffer above expected cumulative lead-time demand. Stockpyl's `r_q_optimal_r_for_q` instead chooses a cost-optimal reorder point for a fixed order quantity Q; `r_q_cost` evaluates expected cost per unit time.

These are different objectives. The benchmark does not expect the reorder points to match and does not treat the Stockpyl result as a drop-in replacement.

## Reproducible comparison

The optional research extra pins Stockpyl 1.0.2 (MIT). The deterministic parameter grid varies:

- Three normal-demand profiles (stable, variable, and high-volume).
- Three fixed supplier lead times.
- Three service-level targets.
- Two fixed order quantities.

For each case, the current quantile reorder point and Stockpyl's fixed-Q cost-optimal reorder point use the same demand mean, standard deviation, lead time, holding cost, stockout cost, and fixed ordering cost. Both reorder points are evaluated with Stockpyl's same `r_q_cost` function.

The stockout-cost/holding-cost ratio is set so its newsvendor critical fractile equals the declared service target before the fixed-Q optimization. The resulting Stockpyl reorder point can still imply a different achieved service level because Q and the cost objective matter.

## Reported measures

The JSON report includes reorder-point and safety-stock differences, expected cost per unit time, quantile interpolation error, implied cycle-service level, shortage probability, expected shortage per protection period, fill-rate proxy, average on-hand proxy, and average pipeline inventory. The service and inventory measures are analytic normal-loss proxies under the stated assumptions, not an observed or discrete-event simulation.

## Decision boundary

Retain the current service-quantile method as the product default. The benchmark may identify a targeted improvement to quantile interpolation or policy selection, but Stockpyl's cost-optimal fixed-Q reorder point is not a like-for-like replacement for a declared service-level target. No production formula changes are made by this comparison.

Defer multi-echelon SSM/GSM until the product has a comparable serial/tree network policy contract and aligned echelon holding-cost and service semantics. The benchmark uses fixed lead time and normal demand; it does not establish stochastic supplier lead times, intermittent/seasonal/correlated demand, lost-sales execution, real inventory savings, or physical receipt truth.
