# Promotion matching design contract

## Unit and covariate boundary

The input contains one record per independent assignment/interference unit. Unit IDs must be unique; repeated panel rows are not accepted as independent matching units. The caller supplies the propensity score and pre-treatment covariates, with a frozen score-model label.

The design records:
- A pre-treatment cohort-selection basis and a declaration that the complete matching design was frozen before outcome review.
- The treatment-start period.
- The exact sorted, unique covariate lookback periods, all strictly before treatment starts.
- The ordered covariate names and ATT estimand.
- A complete-case missingness policy. Every unit must provide every declared finite covariate; no imputation or automatic row dropping is performed.

The function validates and retains this metadata, but cannot independently prove that cohort selection or design freeze actually preceded outcome review, that supplied covariate values were computed from the declared periods, or how the propensity-score model was fitted. Preserve dated protocol evidence, the raw pre-treatment panel, aggregation code, and score-model provenance with the experiment evidence.

## Matching and diagnostics

The design freezes the caliper, replacement policy, tie-breaking seed, minimum common-support fraction, maximum post-match standardized mean difference, minimum matched-unit count, and minimum control effective sample size.

The result reports arm-level propensity-score distributions, common-support fractions and exclusions, matched/unmatched counts, control effective sample size, covariate standardized mean differences before and after matching, the declared estimand/model/window metadata, and failure diagnostics. It fails closed for disjoint/insufficient support, inadequate matched units, low effective sample size, and residual imbalance.

Only ATT matching is currently supported. The implementation uses caller-supplied propensity scores and nearest-neighbor caliper matching; it does not fit a score model or widen the caliper automatically.

## Placebo and hidden-bias diagnostics

The companion matching-sensitivity assessment adds named, pre-treatment placebo windows with declared aggregation and before/after balance, plus pair-level Gamma assignment-odds sensitivity. Incomplete placebo data is explicitly not assessed; post-match placebo imbalance fails the combined assessment.

Gamma is a design-only hidden treatment-odds diagnostic. It is not Rosenbaum outcome-effect bounds and does not establish that a causal effect would survive unmeasured confounding.

## Evidence boundary

Matching alone never emits a causal estimate or uncertainty interval. The implementation does not consume post-treatment covariates/outcomes, does not select cohorts using post-treatment information, and does not change randomized ITT or DiD estimands. If a separate, defensible matched-effect estimator is introduced later, its uncertainty must resample matched sets or assignment/interference units rather than repeated rows.

Synthetic fixtures validate code behavior only. They are not real-campaign evidence or proof of conditional exchangeability, overlap beyond the declared diagnostics, or parallel trends.
