# Promotion portfolio outcome boundary

## Purpose

Keep promoted-SKU gross lift separate from category-level net outcomes. A positive promoted-SKU change does not establish that the category gained incremental demand: substitute products may lose volume, and stockouts may censor observed sales.

## Frozen membership and input contract

The design carries a machine-readable, sorted, unique category_member_sku_ids tuple. It must include the promoted SKU and defines the category/substitute/complement universe before outcomes are reviewed. Every unit-period observation repeats that exact tuple; mismatches are rejected rather than silently changing the category boundary.

Each record is one independent assignment/interference unit and period. It carries separately named unit, revenue, and contribution-margin outcomes:

- promoted_sku_units and category_net_units.
- promoted_sku_revenue and category_net_revenue.
- promoted_sku_contribution_margin and category_net_contribution_margin.

The design freezes the category ID, promoted SKU ID, category member SKU IDs, outcome unit, currency, pre-periods, and post-periods. Monetary outcomes must be finite and complete. Missing monetary outcomes return not_identified; they are not silently inferred from units or price. Treatment assignment must remain constant per unit, and every unit must have a complete balanced panel.

## Reported estimands

The implementation reports six separate difference-in-differences style changes:

- promoted_sku_gross_lift and category_net_lift in the declared unit.
- promoted_sku_gross_revenue_lift and category_net_revenue_lift in the declared currency.
- promoted_sku_contribution_margin_lift and category_net_contribution_margin_lift in the declared currency.

Each estimand has a separately bootstrapped unit-cluster confidence interval. category_minus_promoted_sku_lift remains only the arithmetic difference between the two unit estimands; it is not, by itself, a causal estimate of substitution or cannibalization.

## Fail-closed diagnostics

- A control unit marked as exposed to cross-unit spillover invalidates the declared no-interference comparison.
- Any unavailable observation or stockout-censored outcome returns not_identified with no point estimate. The implementation does not impute unconstrained demand from sales.
- The result reports arm-level availability and stockout-censoring fractions.
- Uncertainty resamples independent units, not repeated unit-period rows, using the declared seed.

## Evidence boundary

The result status is computed_under_declared_diagnostics and causal_claim_authorized is always false. Synthetic fixtures verify that gross SKU lift and category net lift remain distinct, including positive SKU lift with zero or negative category net change, and independently exercise revenue and contribution-margin outcomes. They do not prove parallel trends, eliminate unmeasured confounding, or validate a real campaign. Real-campaign claims require authorized first-party assignment, exposure, availability, category-membership, and outcome records.
