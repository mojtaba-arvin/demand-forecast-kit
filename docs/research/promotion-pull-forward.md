# Promotion purchase pull-forward and washout boundary

## Purpose

Distinguish short-window campaign response from demand shifted forward from later periods. Immediate gross lift is not sufficient evidence of incremental demand when a post-campaign deficit can offset it.

## Input contract

Each record is one independent assignment/interference unit and period. The design freezes:

- At least two pre-treatment periods.
- The campaign window.
- A post-campaign washout window and its minimum required history.
- A non-blank replenishment_cycle_rationale describing the operational cadence and why the declared campaign/washout horizon is long enough to observe pull-forward reversal. The rationale is declared before outcome review; it does not select or extend periods after results are seen.
- Outcome name/unit, minimum independent units per arm, bootstrap count, confidence level, and seed.

Each unit must have a complete balanced panel and stable treatment assignment. Control units exposed to cross-unit spillover fail closed. Unavailable outcomes, stockout censoring, and concurrent campaigns are reported and invalidate the estimate rather than being silently imputed or ignored.

## Reported quantities

- campaign_window_effect: average campaign-period change relative to the unit's pre-period mean, differenced against controls.
- washout_reversal_effect: average washout-period change relative to the same pre-period mean, differenced against controls.
- cumulative_net_effect: sum of campaign and washout outcomes relative to the pre-period mean over the complete declared horizon, differenced against controls.

The cumulative quantity is additive across the declared post periods. A positive campaign effect offset by a later deficit can therefore yield approximately zero cumulative net change.

## Incomplete horizon

If the observed washout history is shorter than the predeclared minimum, the result is incomplete_horizon and all effect estimates/confidence intervals are null. The function does not choose a washout duration after inspecting outcomes.

## Evidence boundary

The result status is computed_under_declared_diagnostics and causal_claim_authorized is always false. The unit-cluster bootstrap is deterministic under the declared seed. Synthetic fixtures demonstrate a pull-forward case (campaign lift offset by washout reversal) and a persistent-effect case. They do not prove a real-world counterfactual, parallel trends, or absence of unmeasured confounding.
