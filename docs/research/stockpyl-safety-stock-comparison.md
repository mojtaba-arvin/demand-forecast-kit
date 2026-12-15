# Safety-stock comparison with Stockpyl

## Scope and model pairing

The current product computes a reorder point from a cumulative lead-time demand quantile and derives safety stock as the non-negative difference between that reorder point and expected cumulative lead-time demand.

The first Stockpyl comparison uses its single-echelon continuous-review `(r,Q)` model. For each synthetic normal-demand scenario, both approaches use the same per-period demand mean and standard deviation, lead time, fixed order quantity, holding cost, and stockout cost. Stockpyl optimizes the reorder point `r` for the supplied `Q`; the current method selects `r` from a declared service-level quantile. Both reorder points are then evaluated with Stockpyl's same `r_q_cost` function.

This is a deliberate objective comparison, not a claim that the policies are mathematically identical: one targets a service quantile and the other minimizes expected cost for a fixed order quantity and fixed order cost.

## Reproducibility

- Reference: Stockpyl 1.0.2, MIT.
- Demand: deterministic synthetic normal per-period demand.
- Lead-time demand: mean = daily mean × lead time; standard deviation = daily standard deviation × square root of lead time.
- Scenarios: stable demand/short lead time, variable demand/long lead time, and high relative variability.
- Metrics: current and Stockpyl reorder points, implied safety stock, expected cost per day, and cost/reorder-point deltas.
- Artifact: `stockpyl-safety-stock-comparison`.

## Limitations

This initial comparison is single-echelon. It does not claim multi-echelon optimality, correlated network demand, supplier lead-time calibration, or observed service improvement. Stockpyl also supports multi-echelon stochastic-service and guaranteed-service models, but those require a comparable network contract and matching service/holding-cost semantics before a fair differential comparison is possible. Synthetic normal-demand scenarios validate calculation and objective behavior only.
