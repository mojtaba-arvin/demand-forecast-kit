# Evidence-gated replenishment policy optimization

The policy engine now supports five bounded dimensions: underage cost, overage
cost, policy pack size, periodic review cadence, and safety-stock multiplier.
Supplier MOQ and supplier pack multiples are applied as sourced constraints,
not inferred optimizer parameters.

## Evaluation contract

- Input scenarios are tenant-scoped and contain a timestamp, cumulative demand
  quantiles, realized demand, and inventory position.
- At least 50 timezone-aware, uniquely timestamped scenarios are required; the
  chronological calibration and holdout windows each contain at least 10.
- For a non-zero review cadence, each scenario must include
  `lead_time_days`, a cumulative protection-period quantile curve, and realized
  protection-period demand keyed by `lead_time_days + review_period_days`.
  Missing horizon-specific data is rejected. Marginal daily quantiles are never
  summed to approximate a cumulative quantile.
- The safety-stock multiplier scales only the positive quantile buffer above
  the median; zero removes that buffer and one preserves the selected quantile.
- The deterministic candidate grid is selected on calibration data and scored
  on the untouched chronological holdout with paired scenario bootstrap
  uncertainty. No automatic activation occurs.

## Supplier constraints and provenance

Supplier terms are supplied as a versioned map keyed by supplier ID:

```python
{
    "supplier-a": {
        "minimum_order_quantity": 24,
        "pack_size": 6,
        "evidence_reference": "contract://supplier-a/terms-v1",
        "source_kind": "contract",
    }
}
```

The effective order multiple is the least common multiple of the policy pack
size and supplier pack size. MOQ is applied only when the unconstrained policy
calls for a positive order. Every scenario must identify a supplier represented
in the constraint map. Missing supplier identity, missing terms, or missing
evidence references are rejected. The registry accepts supplier term sources
labelled `contract` or `observed`; simulator-generated values must not be
presented as contractual or observed facts.

## Candidate registration

The optimizer requires an explicitly active baseline policy. It registers a
new immutable candidate version for the supplied tenant and policy ID, with
the dataset fingerprint, seed, source assumptions, calibration/holdout ranges,
baseline comparison, uncertainty interval, review cadence, safety-stock
multiplier, and supplier-term evidence in the candidate definition.

It never calls activate or rollback. An operator must inspect the evidence and
use the existing compare-and-swap activation method explicitly. Candidate
registration does not mean the candidate is recommended for activation.

## Runtime execution

The scheduled replenishment worker reads the active immutable policy version.
For periodic review it requires the scheduler interval to equal the versioned
review cadence and requires a horizon-specific cumulative quantile curve for
review cadence plus supplier lead time. For supplier-constrained policies
it requires a matching supplier ID. It records the active policy digest,
protection horizon, safety-stock multiplier, supplier terms and evidence
reference in the decision provenance. The worker produces a recommendation;
it does not submit a purchase order to an ERP.

## Evidence boundary

Simulated scenarios remain labelled simulated and cannot authorize empirical
improvement claims. Supplier constraints must be backed by an identified
contract or observed source. This optimizer does not infer supplier lead-time
distributions, and it does not replace independent observed retail PO/receipt
evidence tracked in Issue #120.
