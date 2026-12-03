# Evidence-gated replenishment policy optimization

The first optimizer slice searches the currently supported Newsvendor policy dimensions only: underage cost, overage cost, and pack size. Review cadence and safety-stock multipliers are not silently approximated because the current policy execution contract does not yet model them. Those dimensions remain follow-up engineering work under Issue #207.

## Evaluation contract

- Input scenarios are already tenant-scoped and contain a timestamp, a cumulative lead-time demand quantile curve, realized lead-time demand, and inventory position.
- At least 50 timezone-aware, uniquely timestamped scenarios are required; the calibration and holdout windows each contain at least 10 scenarios.
- The first 60% is reserved as the chronological training window, the next 20% is used to compare bounded candidates, and the final 20% is an untouched holdout.
- Candidate search is a deterministic Cartesian grid. When the grid exceeds the configured candidate cap, a fixed seed selects a reproducible subset.
- Candidate ranking uses average realized holding plus shortage cost on calibration scenarios.
- The selected candidate and the active baseline are compared on the same holdout scenarios. A paired scenario bootstrap reports a 95% confidence interval for candidate-minus-baseline cost.
- Source kind and explicit assumptions are required. Simulator-defined lead times or costs must be labelled simulated; they are not empirical supplier-performance evidence.

## Candidate registration

The optimizer requires an already active baseline policy in ReplenishmentPolicyRegistry. It registers a new immutable candidate version for the supplied tenant and policy ID, with the dataset fingerprint, search seed, source assumptions, calibration/holdout ranges, baseline comparison, uncertainty interval, and evaluation report stored in the candidate definition metadata.

It never calls activate or rollback. An operator must inspect the evidence and use the existing compare-and-swap activation method explicitly. Candidate registration does not mean the candidate is recommended for activation: the holdout confidence interval must be inspected, and the source assumptions must be suitable for the intended decision.

## Current boundary

This implementation does not tune review cadence, safety-stock multipliers, supplier lead-time distributions, or MOQ constraints beyond the supported pack-size field. It does not claim empirical replenishment improvement when inputs are simulated. The optimizer is single-host and uses the existing tenant-scoped policy registry; it does not introduce distributed optimization or autonomous policy activation.
