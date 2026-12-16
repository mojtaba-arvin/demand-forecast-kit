# Matching placebo and hidden-bias diagnostics

## Pre-treatment placebo windows

A placebo window is a named, frozen aggregation of a pre-treatment outcome. Each window records its outcome name/unit, period set, and aggregation rule. Its final period must precede the declared treatment start. Every matching unit must have exactly one placebo value for every declared window.

The assessment reports standardized mean differences before and after matching. Missing/incomplete placebo data is reported as not assessed; post-match placebo imbalance fails the matching assessment. Placebo outcomes are pre-treatment only and are not used to fit the propensity score.

## Design-only hidden-bias sensitivity

For each matched pair, the assessment compares the treated/control propensity-score odds. It reports the smallest multiplicative hidden treatment-odds factor Gamma under which the two units' odds intervals can overlap:

- A Gamma of 1 represents no hidden-odds multiplier.
- Larger Gamma values allow a larger unmeasured factor in treatment assignment.
- For each predeclared Gamma, the report gives the fraction of matched pairs whose observed propensity-odds intervals can overlap at or below that factor.
- The report also gives each matched pair's minimum Gamma threshold and the minimum Gamma required to equalize all matched pairs, or marks the requirement unbounded when propensity scores are at 0/1 boundaries.

This is a design-only hidden-assignment-odds diagnostic. It does not use post-treatment outcomes, does not calculate Rosenbaum outcome-effect bounds, and does not say whether a treatment-effect estimate would survive unmeasured confounding. It must not be presented as an effect sensitivity interval or causal identification proof.

## Evidence boundary

The combined assessment includes the original matched cohort diagnostics, the exact placebo-window metadata, placebo balance before/after matching, and the Gamma grid/fractions. It never emits a causal estimate. The caller must preserve the frozen pre-treatment window definitions, aggregation rules, score-model provenance, and assignment-unit evidence. Synthetic tests validate deterministic behavior and fail-closed handling only; they do not establish real-campaign identification.
