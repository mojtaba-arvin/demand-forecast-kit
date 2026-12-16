# Promotion portfolio outcome boundary

## Purpose

Keep promoted-SKU gross lift separate from category-level net units. A positive promoted-SKU change does not establish that the category gained incremental demand: substitute products may lose volume, and stockouts may censor observed sales.

## Input contract

Each record is one independent assignment/interference unit and period. It carries two separately named outcomes:

- `promoted_sku_units`: units for the promoted SKU.
- `category_net_units`: units across the predeclared category boundary, including the promoted SKU and the declared substitute/complement universe.

The design freezes the category ID, promoted SKU ID, outcome unit, pre-periods, and post-periods. Treatment assignment must remain constant per unit, and every unit must have a complete balanced panel.

## Reported estimands

The implementation reports two separate difference-in-differences style changes:

- `promoted_sku_gross_lift`: promoted-SKU change relative to the control-group change.
- `category_net_lift`: category-level net change relative to the control-group change.

`category_minus_promoted_sku_lift` is only the arithmetic difference between those two reported quantities. It is not, by itself, a causal estimate of substitution or cannibalization.

## Fail-closed diagnostics

- A control unit marked as exposed to cross-unit spillover invalidates the declared no-interference comparison.
- Any unavailable observation or stockout-censored outcome returns `not_identified` with no point estimate. The implementation does not impute unconstrained demand from sales.
- The result reports arm-level availability and stockout-censoring fractions.
- Uncertainty resamples independent units, not repeated unit-period rows, using the declared seed.

## Evidence boundary

The result status is `computed_under_declared_diagnostics` and `causal_claim_authorized` is always false. Synthetic fixtures verify that gross SKU lift and category net lift remain distinct, including positive SKU lift with zero or negative category net change. They do not prove parallel trends, eliminate unmeasured confounding, or validate a real campaign. Real-campaign claims require authorized first-party assignment, exposure, availability, and outcome records.
