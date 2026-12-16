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


## Quasi-experimental design contract — specification only

A non-randomized comparison is not accepted merely because a regression or matching algorithm returns a coefficient. The following gates are mandatory before a future implementation may emit a causal estimate.

### Difference-in-Differences (DiD)

- **Analysis unit:** the unit assigned/exposed to the campaign and the comparison unit must have stable identifiers and stable outcome definitions over the full observation window. Repeated observations are clustered at the assignment/interference unit, not treated as independent rows.
- **Treatment and eligibility:** freeze the eligible population, treatment onset, treated cohort, comparison cohort, anticipation window, event-time origin, and exclusions before inspecting post-period outcomes. Never define cohorts by post-treatment behavior.
- **Outcome:** predeclare one primary outcome and unit (net units, net revenue, or contribution margin), the aggregation rule, and fixed pre/post windows. Record price, margin, stock availability, stockout censoring, assortment, holidays, seasonality, and concurrent campaigns as separate covariates/diagnostics; do not condition on post-treatment mediators.
- **Parallel trends:** require multiple pre-treatment periods at the same cadence as the post window. Report treated-minus-control pre-period trajectories, a joint lead/placebo test where sample size permits, and the magnitude of the pre-period slope difference. A non-significant test is not proof of parallel trends; material pretrend divergence or insufficient pre-period history makes the result not_identified.
- **Placebo and anticipation:** run at least one pre-treatment placebo intervention using only pre-treatment data; check for anticipatory effects and document why the selected anticipation window is credible.
- **Composition and overlap:** report cohort counts, missingness, attrition, support/overlap, and changes in unit composition. Reject extrapolation beyond common support and reject differential outcome missingness that cannot be bounded credibly.
- **Inference:** use unit-clustered uncertainty or a unit-level cluster bootstrap that resamples the assignment/interference unit. Never bootstrap individual repeated rows as if independent. State the number of independent clusters and the small-cluster limitation.
- **Sensitivity:** report sensitivity to pre/post window choice, comparison cohort choice, plausible differential trends, and exclusion of units with stockouts or concurrent campaigns. No single diagnostic can establish identification.
- **Output gate:** return causal_estimate only if all predeclared design/data gates pass. Otherwise return not_identified with diagnostics and no causal point estimate; an association may be shown only under an explicitly non-causal label.

### Matching and matched controls

Matching is a design aid, not a substitute for randomization. Any future matching implementation must:
- use pre-treatment covariates only, with covariate definitions and lookback windows frozen before outcomes are examined;
- declare the matching method, distance/score model, caliper, replacement policy, tie-breaking seed, and estimand (ATT or another explicitly defined target);
- report propensity-score distributions, common-support exclusions, matched/unmatched counts, effective sample size, and standardized mean differences before and after matching;
- reject poor overlap and residual imbalance against predeclared thresholds rather than silently widening calipers;
- account for matched-set or assignment-unit dependence in uncertainty; and
- include placebo outcomes/time windows and sensitivity to unmeasured confounding. Balance does not prove absence of unmeasured confounding.

Matching alone does not identify a causal effect. It must be paired with a defensible assignment/selection model and a separately documented identification argument. Do not combine matched DiD and ordinary DiD under one unlabelled estimator.

### Cannibalization and purchase pull-forward

These are separate estimands, not adjustments hidden inside gross promoted-SKU lift.

- **Cannibalization:** predeclare the affected substitute/complement universe, category boundary, store/location scope, and net outcome. Estimate category-level incremental units/revenue/margin alongside promoted-SKU outcomes, and report promoted-SKU lift and portfolio/category net lift separately. Spillovers between treated and control units invalidate ordinary no-interference assumptions unless clusters are assigned at a level that contains the spillover.
- **Purchase pull-forward:** predeclare a post-campaign washout/reversal horizon long enough to cover the plausible replenishment cycle. Report immediate campaign-window effect, post-window deficit/surplus, and cumulative net effect over the full horizon separately. A short campaign window cannot establish incremental demand if purchases may merely have shifted from later periods.
- **Stock and availability:** distinguish demand from observed sales. Report availability and stockout censoring by arm and period; do not interpret a stockout-constrained sales decline as absence of demand or impute unobserved sales without an explicit model and sensitivity bounds.
- **Multiple outcomes:** predeclare primary/secondary outcomes and multiplicity handling. Do not select the most favorable category, horizon, or margin definition after inspecting results.

### Implementation boundary and validation plan

The repository now has two deliberately separate promotion analysis paths:

- The randomized complete-randomization ITT estimator remains the randomized causal path, with assignment-based grouping and unit-level randomization inference.
- The balanced-panel DiD implementation in `demand_forecast_kit.quasi_experimental_promotion` is a narrow, evidence-gated quasi-experimental path. It requires at least four pre-treatment and two post-treatment periods, a complete balanced panel, stable treatment assignment per unit, a minimum independent-unit count, predeclared pretrend and placebo magnitude thresholds, and a pre-treatment outcome-level support threshold. It uses a deterministic unit-cluster bootstrap and returns no point estimate when any implemented gate fails.

The DiD support diagnostic is intentionally one-dimensional: it compares unit-level pre-treatment outcome-level ranges. It is not multivariate covariate overlap, does not address unmeasured confounding, and cannot prove parallel trends. The status `identified_under_declared_diagnostics` means only that the declared code-level gates passed; it is not proof of real-campaign identification.

The predeclared DiD window/cohort sensitivity grid is implemented in `demand_forecast_kit.promotion_did_sensitivity`. It reruns the same estimator and gates for every declared specification, retains failed/undersized specifications with explicit statuses, requires pre-treatment cohort selection and a design frozen before outcome review, and applies the predeclared direction/magnitude/minimum-valid-share stability rule. It reports no best-of-grid estimate and does not change the primary DiD estimand. Synthetic stability/reversal fixtures validate specification handling only.

The optional matching design aid is implemented in `demand_forecast_kit.promotion_matching` and `demand_forecast_kit.promotion_matching_sensitivity`. It requires one record per independent assignment unit, pre-treatment cohort selection, frozen treatment-start and covariate-lookback periods, complete-case missingness, and separately predeclared ATT matching and sensitivity designs. It reports common support, pre/post balance, matched counts, control effective sample size, pre-treatment placebo balance, and Gamma assignment-odds diagnostics. It does not emit a causal effect or uncertainty estimate; Gamma output is design-only, not an effect bound. See `docs/research/promotion-matching-design.md` and `docs/research/promotion-matching-sensitivity.md`.

Cannibalization/category outcomes are implemented under #456 in `demand_forecast_kit.promotion_portfolio`: the frozen category member SKU set is repeated and validated for every unit-period row, and promoted-SKU/category units, revenue, and contribution margin are reported separately with unit-cluster bootstrap intervals and explicit currency. Missing monetary outcomes fail closed. Purchase pull-forward/washout is implemented under #457 in `demand_forecast_kit.promotion_pull_forward`; the design requires a non-blank, predeclared replenishment-cycle rationale and keeps campaign, washout, and cumulative outcomes separate. These estimators remain descriptive under declared diagnostics and do not authorize a real-campaign causal claim. Synthetic recovery validates code paths only; real campaign claims still require authorized first-party assignment, exposure, availability, category membership, and outcome records.
