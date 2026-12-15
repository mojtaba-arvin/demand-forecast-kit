# Safety-stock comparison with Stockpyl

## Scope and model pairing

The current product computes a reorder point from a cumulative lead-time demand quantile and derives safety stock as the non-negative difference between that reorder point and expected cumulative lead-time demand.

The Stockpyl reference is its single-echelon continuous-review `(r,Q)` model. For each synthetic normal-demand case, both approaches use the same per-period demand mean and standard deviation, fixed lead time, fixed order quantity Q, holding cost, stockout cost, and fixed ordering cost. Stockpyl's `r_q_optimal_r_for_q` chooses the cost-optimal reorder point r for the supplied Q; the current method selects r from a declared service-level quantile. Both reorder points are evaluated with Stockpyl's same `r_q_cost` function.

This is a deliberate objective comparison, not a claim that the policies are mathematically identical: one targets a service quantile and the other minimizes expected cost for a fixed order quantity and fixed order cost. The stockout-cost/holding-cost ratio is set so its newsvendor critical fractile equals the declared service target before the fixed-Q optimization; the cost-optimal result may still imply a different achieved service level.

## Reproducibility

- Reference: Stockpyl 1.0.2, MIT.
- Demand: deterministic synthetic normal per-period demand.
- Lead-time demand: mean = per-period mean × lead time; standard deviation = per-period standard deviation × square root of lead time.
- Parameter grid: 3 demand profiles × 3 fixed lead times × 3 service targets × 2 fixed order quantities = 54 cases.
- Quantile curve: levels 0.1, 0.5, 0.9, and 0.99; the report records interpolation error against the exact normal quantile.
- Metrics: current and Stockpyl reorder points, implied safety stock, expected cost per period, cycle-service level, shortage probability and expected units, fill-rate proxy, average on-hand proxy, average pipeline inventory, runtime, and process-wide peak RSS.
- Artifact: `stockpyl-safety-stock-comparison`.

## Interpretation and limitations

The service and inventory measures are analytic normal-loss proxies, not observed service or a discrete-event simulation. Average on-hand and fill-rate fields are approximations under the stated continuous-review assumptions. Stockpyl's expected stockout-cost model is used; this does not establish lost-sales execution or a WMS backorder lifecycle.

The comparison is single-echelon with normal per-period demand and fixed lead time. It does not claim multi-echelon optimality, correlated network demand, intermittent or seasonal demand, stochastic supplier lead times, supplier calibration, or observed service improvement. Stockpyl also supports multi-echelon stochastic-service and guaranteed-service models, but those require a comparable network contract and matching service/holding-cost semantics before a fair differential comparison is possible.

## Decision

Retain the current service-quantile method as the product default. The benchmark can identify a targeted quantile-interpolation or policy-selection improvement, but Stockpyl's cost-optimal fixed-Q reorder point is not a like-for-like replacement for a declared service-level target. No production formula changes are made by this comparison.
