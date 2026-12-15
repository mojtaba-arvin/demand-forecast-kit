# Causal promotion evaluation boundary

## Current state

`demand_forecast_kit.drivers.estimate_demand_driver_effects` is a conditional OLS association between demand, price, and promotion. Its coefficients are not causal lift. It remains unchanged and is not promoted to causal status.

## Implemented first causal path: randomized holdout

The optional randomized promotion estimator accepts one row per independently randomized unit (for example, store × SKU or store). It requires a caller-declared complete-randomization assignment design, assignment probability and assignment seed as provenance, an analysis unit, outcome definition/unit, and a predeclared outcome window. The analysis seed used for bootstrap/permutation resampling is a separate parameter.

The primary estimand is intention-to-treat (ITT): treatment assignment defines the arm, not actual exposure. Non-exposed assigned-treatment units and exposed control units are counted as contamination/non-compliance but remain in their assigned groups. This avoids silently switching to a biased per-protocol comparison.

The estimator returns:
- treatment/control unit counts and mean outcomes;
- absolute difference in means and relative lift only when control mean is positive (signed outcomes are supported);
- unit-level bootstrap confidence interval;
- two-sided Monte Carlo randomization-inference p-value preserving the observed treatment count, valid for complete randomization;
- assignment method/seed, treatment probability, outcome metadata, analysis unit, contamination counts, bootstrap/permutation sample counts, and analysis seed.

Repeated observations must be aggregated to the randomization unit before estimation. The implementation rejects duplicate unit IDs, incomplete outcomes, non-random designs, and arms with fewer than two independent units.

## Design contract

Before analysis, predeclare:
- campaign and experiment identity;
- eligible population and assignment unit;
- randomization method, seed, allocation probability, treatment/control assignment;
- exposure definition and compliance tracking;
- primary outcome, unit, aggregation, and fixed post-assignment window;
- baseline covariates, exclusions, concurrent campaign handling, and missingness rules;
- interference/spillover assumptions and multiple-testing policy.

The current fixed-count permutation test supports complete randomization only. Bernoulli, blocked/stratified, cluster, and switchback designs require their own assignment-mechanism-preserving permutation implementation and are rejected by this estimator. Randomization inference does not repair broken randomization, differential outcome missingness, cross-arm interference, or post-treatment selection. The estimator's `randomized=True` flag and assignment metadata are caller-supplied assertions, not an independent audit of assignment logs. The recorded assignment seed is not used as the analysis resampling seed; the separate `analysis_seed` makes the bootstrap/permutation run reproducible.

## Explicitly deferred

Difference-in-Differences, matching, synthetic controls, cannibalization, and purchase pull-forward are not implemented in this first step. They require separate identification assumptions, pre-trend/overlap diagnostics, spillover analysis, sensitivity checks, and appropriate uncertainty estimation. A before/after comparison or feature importance remains associative.

## Evidence boundary

Synthetic fixtures test estimator behavior against a known randomized effect and reject a declared non-random design. They do not prove any real campaign's causal lift. Real use requires authorized assignment/exposure logs and complete outcome data at the randomization-unit level, including stock availability and stockout/censoring status where sales are the outcome.
