# Difference-in-Differences window and cohort sensitivity

## Purpose

Prevent selective reporting of a favorable DiD window or comparison cohort. A sensitivity report reruns the same declared estimator and diagnostic gates for every predeclared specification. It does not search for a preferred result and does not pool estimates across specifications.

## Frozen design

Each specification declares:

- A unique specification ID.
- Explicit treated and control unit IDs.
- A cohort definition and the selection basis, which must be pre-treatment.
- At least four pre-treatment and two post-treatment periods.
- The same outcome name/unit and the same pretrend, placebo, support, and minimum-unit gates.

The complete specification grid, primary specification, effect-direction rule, absolute effect-deviation band, and minimum valid-specification fraction must be frozen before post-treatment outcomes are reviewed. The implementation records this declaration; the caller remains responsible for preserving the dated design/protocol evidence that proves when the grid was frozen.

## Evaluation and reporting

Every declared specification is returned, including invalid windows, missing cohort members, undersized cohorts, and failed identification diagnostics. Each record includes cohort sizes, pretrend and placebo diagnostics, common-support fractions, estimate, cluster-bootstrap confidence interval, status, and failure diagnostics.

The primary specification is the sole anchor for sensitivity comparisons. The report evaluates:

- Whether the predeclared minimum share of specifications is identified under the declared diagnostics.
- Whether identified specifications preserve the primary effect direction when required.
- Whether each identified estimate remains within the predeclared absolute deviation band around the primary estimate.

No mean, median, best-of-grid, or replacement estimate is produced. The primary estimate remains separately identified from the sensitivity diagnostics.

## Evidence boundary

The underlying DiD estimator uses deterministic unit-cluster bootstrap uncertainty and returns no point estimate when its implemented gates fail. The status stable_under_declared_sensitivity means only that the declared code-level specifications passed the declared stability rule. It does not prove parallel trends, remove unmeasured confounding, or authorize a real-campaign causal claim.

Cohort IDs and the pre_treatment selection-basis declaration cannot independently prove that the cohort was actually selected before post-treatment outcomes were inspected. Preserve the frozen cohort manifest and protocol provenance outside this function. Real-campaign claims still require authorized first-party assignment, exposure, availability, and outcome records.
