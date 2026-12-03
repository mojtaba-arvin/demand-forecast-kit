# Evidence-gated replenishment policy optimization

The optimizer is a bounded, deterministic grid search over explicitly declared
service targets and pack sizes. It uses the existing tenant-scoped immutable
policy registry and requires an explicitly activated baseline.

## Evidence contract

Callers must provide chronologically separated calibration and holdout scenario
sequences. Scenario identifiers must be unique across both partitions. Candidate
selection uses calibration only; the selected candidate and the baseline are
then evaluated on the holdout once. A paired bootstrap interval reports
uncertainty in per-scenario cost differences.

The API cannot infer whether caller-supplied scenarios are genuinely observed
or simulated. Callers must set `evidence_source` accurately and disclose
simulator assumptions. Simulated evidence or any listed assumptions prohibit
an empirical-improvement claim. This module does not claim supplier lead-time,
receipt, or inventory-record realism that the inputs do not establish.

## Candidate lifecycle

The optimizer registers one immutable tenant-scoped candidate containing the
digest of its evaluation report. It does not activate or promote that candidate.
Promotion remains a separate explicit `ReplenishmentPolicyRegistry.activate`
operation using `expected_active_version`; rollback remains explicit. The
registry's compare-and-swap behavior protects concurrent activation.

## Limits

This is a single-item newsvendor policy search on preconstructed scenarios. It
does not optimize review cadence, infer pack/MOQ constraints, simulate multi-item
dependencies, or autonomously execute replenishment orders. Those require
separately validated input contracts and operational controls.
