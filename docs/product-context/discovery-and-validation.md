# Product discovery and validation

## Discovery questions

Use these questions to evaluate a concrete workflow before adding capability:

1. What decision is the user trying to improve, and at what item/location/time grain?
2. Which observations are available at forecast origin, and which arrive later?
3. What do the target, unit, calendar, event time, and ingestion time mean?
4. Is demand observed directly, or censored by stock availability, ordering, or fulfillment?
5. What forecast horizon and lead-time distribution are operationally relevant?
6. Which errors matter: bias, quantile loss, interval coverage, service level, shortage, holding cost, or another declared measure?
7. What evidence is needed to distinguish a useful local workflow from a general product claim?

## Validation ladder

- **Contract validation:** schemas, units, chronology, provenance, deterministic serialization, and explicit abstention.
- **Software validation:** deterministic fixtures, adversarial temporal tests, integration tests, and reproducible CI.
- **Public benchmark validation:** licensed source data, documented preprocessing, frozen cohorts/splits, immutable artifacts, and clear dataset limitations.
- **Independent operational validation:** separately sourced, rights-cleared row-level evidence with the required inventory and purchase/receipt semantics.

Synthetic fixtures are appropriate for software behavior and failure-mode tests only. They are not empirical forecast, stockout, replenishment, or supplier-lead-time evidence.

## Existing evidence gates

- [Issue #75](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/75) governs independent retail lead-time calibration evidence.
- [Issue #120](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/120) governs independent observed-inventory and full-chain retail validation.

Both gates remain independent of software feature completion. Their acceptance criteria, chronology, licensing, cohort, holdout, and provenance requirements must not be weakened to obtain a pass. See the [retail evidence protocol](../benchmarks/retail-evidence-protocol.md) and [candidate register](../benchmarks/retail-dataset-candidate-register.md).

## Change discipline

New capabilities must trace to the [execution specification](../EXECUTION-SPECIFICATION.md), reuse existing contracts, and have explicit acceptance tests. A discovery hypothesis is not a roadmap commitment; a roadmap entry is not implementation evidence.
