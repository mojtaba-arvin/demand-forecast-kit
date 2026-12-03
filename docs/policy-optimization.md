# Evidence-gated periodic-review replenishment policies

The versioned Newsvendor policy contract now represents review cadence,
safety-stock scaling, and explicit supplier order constraints. The bounded
optimizer can compare these dimensions on chronological calibration/holdout
windows. It registers immutable tenant-scoped candidates and never activates
them automatically.

## Scenario and protection-period contract

Each scenario contains a timestamp, cumulative demand quantiles, realized
demand, and inventory position. Quantiles and realized demand must describe the
same complete protection period:

`protection_period_days = lead_time_days + review_period_days`

When `review_period_days=0`, legacy scenarios may omit the two horizon fields.
For a positive review period, both `lead_time_days` and
`protection_period_days` are required and the equality above is validated by
both the optimizer/evaluator and the operational worker. The quantile curve
must be for cumulative protection-period demand; summing marginal daily
quantiles is not a valid substitute.

## Policy dimensions and semantics

- `underage_cost` and `overage_cost` determine the Newsvendor critical
  fractile.
- `review_period_days` is a non-negative integer from 0 to 365. A positive
  value means the protection period includes the time until the next review.
- `safety_stock_multiplier` is finite and between 0 and 10. For target service
  levels at or above 0.5, it scales the quantile premium above the median:
  `Q50 + multiplier * (Qtarget - Q50)`. A multiplier other than 1 requires
  the scenario quantile curve to bracket 0.5. This is an explicit median-based
  safety-buffer definition, not an inferred mean-demand estimate.
- `supplier_moq` is an optional positive integer. It is applied only when the
  raw order is positive.
- `supplier_pack_size` is an optional explicit positive integer. The positive
  order is first raised to the MOQ, then rounded up to a multiple of the
  supplier pack size. If MOQ is not itself a pack multiple, the next whole pack
  is ordered. An already-covered target produces zero order even when an MOQ
  exists.

The old `pack_size` field remains as a compatibility alias for generic
integer-order rounding. It is not, by itself, evidence of a supplier contract.
New supplier constraints must use `supplier_moq` and/or
`supplier_pack_size` and include a non-blank `supplier_constraint_reference`.
The optimizer also records `supplier_constraint_source_kind` as `observed`
or `assumed`; simulated supplier constraints must use an
`assumption:` reference. Contradictory `pack_size` and
`supplier_pack_size` values are rejected. Unknown or missing supplier
constraints are not inferred. Empirical-improvement claims are disabled when
the supplier constraints themselves are assumptions, even if demand scenarios
are observed.

## Bounded candidate search

`optimize_replenishment_policy` searches a deterministic bounded Cartesian
grid over underage/overage costs, pack sizes, review-period days, safety-stock
multipliers, and optional supplier MOQ values. `supplier_pack_sizes` is the
explicit supplier-contract dimension; the older `pack_sizes` argument
remains for legacy generic pack rounding. Candidate combinations whose review
period is not supported by every calibration/holdout scenario are excluded and
counted. The optimizer fails when no feasible candidate remains.

The first 60% of dated scenarios is reserved as the chronological training
window, the next 20% is used to compare bounded candidates, and the final 20%
is an untouched holdout. Candidate ranking uses average realized holding plus
shortage cost on calibration scenarios. The selected candidate and active
baseline are compared on the same holdout scenarios; paired scenario bootstrap
reports a 95% confidence interval for candidate-minus-baseline cost.

Source kind and explicit assumptions are required. Observed data requires a
traceable `evidence_reference`. Any explicit supplier MOQ or pack constraint
also requires a separate `supplier_constraint_reference`; simulated supplier
constraints must be labelled as assumptions and cannot support empirical
claims. Simulator-defined lead times or costs are not empirical supplier
performance evidence.

## Candidate registration and activation

The optimizer requires an already active baseline policy in
`ReplenishmentPolicyRegistry`. It registers a new immutable candidate version
for the supplied tenant and policy ID, with the dataset fingerprint, search
seed, source assumptions, supplier-constraint reference, calibration/holdout
ranges, baseline comparison, uncertainty interval, and evaluation report in
the candidate definition metadata.

It never calls activate or rollback. An operator must inspect the evidence and
use the existing compare-and-swap activation method explicitly. Candidate
registration does not mean the candidate is recommended for activation. The
holdout confidence interval and source assumptions must be inspected, and an
empirical-improvement claim is permitted only for observed data with a
traceable evidence reference and a negative upper confidence bound.

## Worker/evaluator parity and boundaries

The operational worker reads the same immutable policy fields and calls the
same `newsvendor_order` function as the evaluator. It rejects a job whose
lead-time/review-period metadata contradicts the active policy. Decision
artifacts include the policy version, definition digest, review/protection
period, safety multiplier, MOQ, pack size, and supplier evidence reference.

The evaluator assumes no intra-protection-period replenishment or salvage
value. The policy contract does not infer demand distributions, supplier
contracts, or scheduling frequencies from missing fields. Review cadence
controls the protection-period horizon supplied to the model; the scheduler
must independently dispatch reviews at that cadence. No autonomous activation,
multi-host optimization, or empirical claim from simulated inputs is added.
