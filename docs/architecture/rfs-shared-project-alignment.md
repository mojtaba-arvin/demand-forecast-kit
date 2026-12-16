# RFS Research and Shared-Project Alignment

**Status:** research reconciliation; no new shared-service dependency is adopted by this document.  
**Governing issue:** [#369](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/369)  
**Research provenance:** internal research records were reviewed and mapped to the target repository; private repository names, paths, and links are intentionally omitted.  

## 1. Relevant RFS scope

### RFS-008 — Demand Intelligence & Forecasting

RFS-008 is the closest product-level match. It describes SKU/region short-horizon demand forecasting with uncertainty, change alerts and scenarios affecting raw-material needs and production capacity. It names Dena Food Industries Group as problem owner and Sasan Company as initial pilot partner, but the source record does not establish access to either organization's systems or data.

The product boundary is therefore:
- Forecast observed demand at the SKU/location and product/region levels, with explicit uncertainty.
- Preserve the distinction between observed sales, orders, shipments, stock availability, stockout-censored demand and estimated lost demand.
- Connect forecasts to lead-time, inventory, BOM, raw-material and capacity scenarios only through separately validated inputs.
- Keep procurement/production decisions human-reviewed; the RFS does not authorize autonomous execution.

### RFS-010 — Inventory Allocation & Inter-Warehouse Decision Intelligence

RFS-010 is a direct adjacent capability for the inventory/network side of this repository. It describes demand-aware shortage/surplus detection and transfer recommendations across factories, central warehouses and regional warehouses. Its historical duplicate title under RFS-061 is explicitly cross-referenced to #010; do not treat it as a second independent idea or research stream.

The target repository currently has lead-time replenishment policy evaluation and echelon-position calculation, but these are not a full inter-warehouse transfer optimizer. RFS-010 research supplies a concrete next-stage candidate stack:
- **OR-Tools SimpleMinCostFlow (Apache-2.0):** first candidate for a transparent single-period, single-commodity transfer allocation baseline with node supply/demand, lane capacity and unit cost. It does not by itself model multi-period inventory, expiry, fixed dispatch cost, multi-commodity coupling or service penalties.
- **Stockpyl (MIT):** use selectively for multi-echelon safety-stock and inventory-policy benchmarks. It is not a lane-specific transfer router or WMS execution system.
- **Pyomo (BSD-3-Clause):** optional escalation if real requirements require richer multi-period/multi-commodity LP/MIP formulations. Pyomo is a modeler, not a solver; backend availability and license must be checked separately.
- **OpenBoxes (EPL-1.0) and ERPNext (GPL-3.0):** operational transfer/stock-ledger references or integration targets, not the optimization layer. Review copyleft obligations before embedding or distributing modifications.
- **ipveka/Optimizer:** do not adopt on current evidence; its README permits mock optimization results when solvers are unavailable and implementation/tests were not verified.
- **Dimitres-Kisimov/supply-network-opt:** no code reuse; the inspected license grants read-only viewing permission and reserves other rights.

**Adoption gate:** do not add a solver dependency merely because the RFS research found one. First define a canonical timestamped warehouse/SKU/lot inventory position, directed lane costs/times/capacities, source protection floors, destination shortage, shelf-life/handling, in-transit and partial-receipt semantics. Then compare a solver-backed transfer baseline with current manual/business-rule decisions on authorized first-party history. Synthetic scenarios can test feasibility and failure paths, not prove savings or service improvement.

### RFS-013 — Industrial Customer Demand Intelligence

RFS-013 is adjacent, not interchangeable. Its primary target is customer-level next-order likelihood/timing/product-volume for industrial B2B customers, using pre-order inquiry, quote and negotiation signals. Its research identifies frePPLe as a manufacturing planning/APS analogue, StatsForecast for intermittent customer/product demand, and HierarchicalForecast for aggregate reconciliation. It explicitly warns that aggregate SKU forecasts do not predict a named customer's next order.

Reuse #013's event-time, sparse-demand and customer-level evaluation lessons only if this product adds an explicitly scoped B2B customer-order forecasting mode. Do not mix customer-intent labels into retail/SKU demand series.

## 2. Dataset research and evidence boundaries

### Forecasting and stockout-aware benchmarks

| Source | Useful contribution | Limitation / disposition |
|---|---|---|
| FreshRetailNet-50K v1.0 | Real-world hourly fresh-retail sales, stock-status and stockout annotations; CC BY 4.0. Useful for censored-demand method evaluation. | Already qualified and integrated under #136. 90-day fresh-grocery data do not establish annual seasonality, manufacturing transfer, or supplier lead-time performance. |
| M5 Walmart | Daily item/store series, price/calendar covariates, hierarchy and probabilistic forecast evaluation. | Kaggle competition rules restrict use to competition/academic/non-commercial purposes; not a generally cleared commercial training corpus. |
| Corporación Favorita | Multi-year store/family sales with promotion, holiday and external covariates. | Competition terms and special winner rights apply; no on-hand/stockout or supplier lead-time chain. |
| Rossmann / UCI Online Retail II / Monash | Additional store-sales or transaction-level controls and evaluation patterns. | Source-specific terms and incomplete inventory/supply-chain semantics; not first-party demand evidence. |

The #008 audit's central data rule is binding: sales or shipments may be censored by stockouts, capacity constraints, allocation and substitutions. They must not be silently relabelled as unconstrained demand.

### Inventory and supplier evidence

The internal research reviewed Mendeley V1, Zenodo retail, VN2, BPI Challenge 2019, Shanghai dissertation, MIT CTL capstone, Febelco and other leads. None currently qualifies as a publicly accessible, rights-cleared, independent source proving the complete observed sales + numeric on-hand + purchase-order identity/timestamp + physical receipt/quantity + supplier identity + realized supplier lead-time chain.

Specific boundaries:
- Mendeley V1 is CC BY 4.0 and has sales/on-hand-like tables, but inventory snapshot semantics, retailer lineage and PO/physical-receipt/realized-lead-time evidence are absent; chronology also fails the frozen #75 window requirement.
- Mendeley and Zenodo records with common creator/title attribution are not independent replications merely because normalized row keys do not overlap.
- VN2 arrival timing is a simulator rule, not observed supplier lead time.
- BPI 2019 records ERP process events, including goods-receipt recording; an ERP event timestamp is not independently verified physical arrival or received quantity.
- MIT CTL and Shanghai document rich sponsor/retailer operational data, but raw data and reuse rights are unavailable.
- Febelco is a supplier-reception research lead, not a rights-cleared retail full-chain dataset.

Therefore preserve #120's full-chain evidence gate and #75's frozen independent-outcome NO-GO. Do not weaken chronology, source independence, licensing or physical-receipt semantics to make a benchmark pass.

## 3. Open-source forecasting research mapped to current implementation

| Research candidate | Research conclusion | Current repository state | Decision |
|---|---|---|---|
| Nixtla StatsForecast | Apache-2.0 statistical and intermittent-demand models (AutoETS, AutoARIMA, Theta, Croston variants, TSB, ADIDA/IMAPA). | Already implemented as optional `stats` adapters and tested separately. | Keep; do not duplicate. |
| Nixtla MLForecast | Apache-2.0 global feature-based models with lags, rolling/date features and static/dynamic exogenous variables. | No MLForecast adapter/extra is present in the current package manifest or model registry. Existing LightGBM and driver modules cover some adjacent needs. | Candidate for a measured optional adapter evaluation, not automatic adoption. Future-known covariates must be available at each forecast origin; no leakage from realized future price/promotion. |
| Nixtla HierarchicalForecast | Apache-2.0 bottom-up/top-down/MinTrace and probabilistic hierarchy reconciliation. | This repository already has hierarchy construction and a custom MinT reconciler over aligned paths/residuals. | Keep current implementation. Add differential/conformance comparisons against the library before considering replacement. |
| Nixtla UtilsForecast | Apache-2.0 panel-data and evaluation utilities. | Existing Polars data contracts and evaluation utilities already cover core needs. | Optional developer utility only if a concrete missing helper is demonstrated; not a canonical store or event ledger. |
| Nixtla SynForecast | Apache-2.0 controlled synthetic series, changepoints, anomalies, missingness and augmentation. | Existing synthetic fixture generators are already present. | Optional test-only comparison; keep synthetic, public benchmark and first-party data separately labelled. |
| Microsoft Dynamics 365 demand-forecast template | MIT integration example with ARIMA/ETS/STL and Azure/D365 orchestration. | Target has its own adapter and ERPNext integration boundaries. | Reference only; do not introduce Azure/D365 coupling. |
| frePPLe | MIT manufacturing APS/planning analogue, with customer/item/location forecasts and material/production planning. | Not a direct dependency of the current SKU/retail forecast kit. | Use as an architecture/evaluation reference if manufacturing APS scope becomes explicit; do not embed or fork now. |
| Meridian / mmd607 supply-chain-intelligence | MIT workflow and test-pattern references for forecast-to-procurement, rolling-origin evaluation and policy-aware optimization. | Target already implements its own forecast, lead-time and inventory evaluation boundaries. | Reference selected tests/contract patterns only; inspect any source/data before reuse. |

### Verified implementation baseline — `main` at `2083abc97fb1a5bfc40dd9c9443d646d59144ada`

The Stage 1 source inspection confirms the following starting point; it is a snapshot, not an adoption decision:

| Area | Verified current state | Consequence for this plan |
|---|---|---|
| Packaging | Python `>=3.13`; Polars is the core dependency. Optional extras include `stats`, `lightgbm`, `chronos`, and benchmark utilities. No MLForecast, OR-Tools, Stockpyl, HierarchicalForecast, or Pyomo extra is present. | Candidate libraries remain optional and must earn adoption through isolated evaluation. |
| Forecast adapters | Public adapter exports include SeasonalNaive, LightGBM, Chronos2, and StatsForecast AutoARIMA, AutoETS, Croston, Theta, and TSB adapters. | Reuse current baselines; do not rebuild StatsForecast or LightGBM integration. |
| Model metadata | The current model registry module records license/provenance metadata for Chronos2 weights; it is not a general dynamic model catalog. | Any MLForecast work must follow the actual adapter/export and provenance contracts, not assume a dynamic registry already exists. |
| Hierarchy | Custom `MinTReconciler` accepts aligned out-of-sample residuals, estimates a shrinkage covariance, applies ridge regularization, reconciles samples, clips bottom-level values at zero, and rebuilds aggregates before calculating quantiles. | Differential tests must explicitly account for this non-negative bottom-up reconstruction behavior and compare equivalent semantics. |
| Replenishment | `reorder_point` interpolates a cumulative lead-time-demand quantile at a target service level; `safety_stock` returns the non-negative difference between reorder point and expected cumulative lead-time demand. | Stockpyl comparisons must use cumulative lead-time distributions and must not sum marginal daily quantiles. |
| Promotion drivers | `estimate_demand_driver_effects` fits OLS demand against price and a promotion indicator and explicitly describes coefficients as conditional associations, not causal lift. | Keep current outputs associative until a valid treatment/control design and identification diagnostics are implemented. |
| ERP integration | A read-oriented ERPNext/Frappe connector and local operational store already exist. The reconciliation contract covers Bin, Sales Invoice, Sales Invoice Item, Purchase Order, and Purchase Order Item. | General ERP/WMS/MES connector work must extend and generalize contracts carefully; it must not duplicate or silently alter the existing ERPNext connector. |
| Inter-warehouse optimization | No OR-Tools/SimpleMinCostFlow transfer allocator was found in the inspected package manifest or relevant source search. | Define the transfer domain contract before adding a solver or execution surface. |
| Shared analytics integration | No Data-to-Decision adapter or shared-service dependency is present in the inspected package manifest/source search. | Treat #375 as an optional contract-fit assessment, not an existing integration. |

### Specific improvement candidates

1. **MLForecast panel evaluation:** the current `ForecastAdapter.predict` and `run_backtest` are per-series: the engine partitions the panel and calls each adapter with one series history. MLForecast is a global panel learner that fits a long-format multi-series frame. It is therefore not a drop-in per-series adapter. Compare it with existing LightGBM and StatsForecast on identical per-series rolling-origin cutoffs using a panel-aware harness. Record WAPE/MASE, signed bias, runtime, memory, cold-start behavior and feature availability; initially compare point forecasts separately from interval calibration. If it wins repeatably, design a distinct panel-level protocol/runner with explicit model lifecycle, provenance, serialization and routing semantics before integration.
2. **MinT differential tests:** use the same summing matrices, residual origins and path samples to compare the custom reconciler with HierarchicalForecast. Test coherence, non-negativity, quantile monotonicity, prequential leakage boundaries and numerical stability. Do not replace the custom implementation merely because a library exists.
3. **Promotion causal boundary:** current price/promotion driver diagnostics are associative. The RFS-065 research (historical folder now cross-referenced to current #005) says incremental sales, cannibalization and pull-forward require randomized holdouts or defensible quasi-experimental designs with margin and stockout controls. Keep the existing output labelled association unless such a design is implemented and validated.
4. **Industrial customer forecast boundary:** if B2B next-order prediction is added, create a separate target and event contract for customer × product × time, with inquiries/quotes/orders and event-time cutoffs. Do not treat SKU aggregate demand, Croston point forecasts or APS schedules as calibrated probability that a named customer will order.

### MinT differential protocol

The current `MinTReconciler` estimates covariance from aligned out-of-sample residuals, applies fixed diagonal shrinkage (0.2) and ridge regularization (1e-8), solves the unconstrained GLS projection, clips bottom-level forecasts at zero, and rebuilds aggregate forecasts. This is not equivalent to a constrained nonnegative optimum.

The comparison uses Nixtla HierarchicalForecast 1.5.3 (`MinTrace`, Apache-2.0) as an optional research dependency. It compares `mint_cov` and Schäfer-Strimmer `mint_shrink`, each with nonnegative constraints enabled and disabled, using identical residual observations and base forecast samples. Fixtures cover both a simple tree and the grouped SKU/location DAG. The report separates covariance-estimator differences from nonnegative-solver differences.

The dependency is isolated in the `reconciliation-research` extra and a dedicated workflow. No production algorithm or base installation changes. Synthetic fixtures validate coherence, numerical behavior, and constraint handling only; they do not prove forecast accuracy or operational benefit.

## 4. Shared-project decision

The internal shared-product register contains the following relevant projects. Its planned-consumer map is not proof of implementation or adoption.

| Shared project | Portfolio status and live reality | Decision for this repository |
|---|---|---|
| Demand Forecasting & Planning | **EXISTING** at [demand-forecast-kit](https://github.com/mojtaba-arvin/demand-forecast-kit). Owns probabilistic forecast execution, backtesting, calibration and replenishment planning. | This repository is the forecasting implementation. Keep forecast models, evaluation, calibration and demand/inventory planning semantics here. |
| Data-to-Decision Intelligence | **EXISTING** at [data-to-decision-copilot](https://github.com/mojtaba-arvin/data-to-decision-copilot), published 0.1.0 Beta. Live public API is a governed, bounded read-only DuckDB analytics engine with evidence/trace journals and structural adapter contracts; it is not a forecasting or lead-time planning API. | Optional integration for governed analytics/evidence or compatible data-source adapters only. Prove a public contract, storage/tenant boundary and adapter conformance fit before adding a dependency. Do not replace this repository's forecasting core. |
| Integration & Connector Framework | **PROPOSED** in the internal shared-product portfolio; no shared repository exists. Intended connector SDK/event envelope covers auth/config, pagination, rate limits, retries, source IDs, timestamps, tenant and schema version. | No dependency now. Keep current ERP/POS/WMS/MES/MRP ingestion adapters local and map to the shared contract if/when a real project and versioned API exist. |
| Optimization & Simulation Engine | **PROPOSED** in the internal shared-product portfolio; no shared repository exists. Intended generic problem schema, solver adapters, immutable scenario runs, feasibility diagnostics and simulation. | Do not create a duplicate shared engine. Keep demand-specific lead-time, inventory and MinT logic here. Reassess extraction only after a stable cross-consumer contract and a second real adopter exist. |
| Experimentation & Incrementality Engine | **PROPOSED** extension for causal intervention measurement. | Not a current dependency. Consider only if campaign incrementality, cannibalization or pull-forward becomes a supported product workflow with randomized/defensible causal design. |
| AI Evaluation & Model Operations Toolkit | Proposed cross-cutting QA toolkit anchored by RFS #022. | No immediate dependency; existing repository CI, rolling-origin evaluation and adapter tests already provide the required local gates. Revisit only for a concrete missing reusable contract. |

**Shared-project conclusion:** use no new shared project today. The existing relevant shared repositories are Demand Forecast Kit and Data-to-Decision Copilot, with separate ownership: forecasting execution remains in Demand Forecast Kit; bounded analytics, evidence and decision traces remain in Data-to-Decision Copilot. Neither is a replacement for the other's core. The connector, optimization/simulation and experimentation projects are specifications, not available dependencies.

## 5. Five-stage execution plan and workstream tracking

The coordination record is [Issue #369](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/369). Its five stages are: (1) freeze the implementation/data/benchmark baseline; (2) complete four independent P1 evaluations; (3) define and prove the two P2 integration boundaries; (4) validate the P3 promotion-causality boundary; and (5) integrate only accepted outcomes through reviewed PRs and exact-head verification.

| Stage | Workstream | Tracking |
|---|---|---|
| 2 / P1 | MLForecast vs LightGBM and StatsForecast | [#371](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/371) |
| 2 / P1 | MinT vs HierarchicalForecast | [#372](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/372) |
| 2 / P1 | OR-Tools inter-warehouse allocation | [#373](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/373) |
| 2 / P1 | Stockpyl Safety Stock comparison | [#374](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/374) |
| 3 / P2 | Data-to-Decision integration fit | [#375](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/375) |
| 3 / P2 | ERP/WMS/MES connector contracts | [#376](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/376) |
| 4 / P3 | Promotion causal evaluation | [#377](https://github.com/mojtaba-arvin/demand-forecast-kit/issues/377) |

Stage 1 and Stage 5 are coordination/verification stages in Issue #369 rather than duplicate implementation Issues. Each child Issue defines its own acceptance criteria and completion boundary.

## 6. Execution order

1. Preserve current evidence and acceptance gates (#31, #73, #75, #120).
2. Complete the MLForecast-versus-current-stack evaluation before adding a new adapter.
3. Add MinT-vs-HierarchicalForecast differential tests without changing production behavior unless a demonstrated defect or measurable improvement is found.
4. Keep dataset licensing, provenance, source independence, chronology and stockout semantics attached to every benchmark.
5. Revisit Data-to-Decision or another shared project only after an exact public contract and conformance test prove the boundary fits.

## 7. Source records

- RFS-008 — Demand Intelligence & Forecasting (internal research record)
- RFS-008 dataset sourcing research (internal research record)
- RFS-008 open-source codebase research (internal research record)
- RFS-013 — Industrial Customer Demand Intelligence (internal research record)
- RFS-013 dataset sourcing research (internal research record)
- RFS-013 open-source codebase research (internal research record)
- Shared-product portfolio register (internal research record)
- Data-to-Decision shared-project specification (internal research record)
- Optimization & Simulation shared-project specification (internal research record)
- Integration Connector shared-project specification (internal research record)
- Experimentation & Incrementality shared-project specification (internal research record)


### MinT differential follow-up

The initial synthetic comparison establishes coherence and separates estimator/constraint semantics, but its former `delta_from_local_mae` field was not an accuracy metric. The runner now labels this quantity `mean_absolute_difference_from_local` and adds a known-truth coherent synthetic forecast target so local and reference reconciled MAE can be reported separately from output distance. It also reports process-wide cumulative peak RSS with an explicit warning that memory is not isolated by implementation. Unit tests cover short residual rejection and regularized constant/singular residual covariance. These remain synthetic numerical diagnostics; production MinT is unchanged and no real-world forecast-quality claim is implied.


### MinT sparse hierarchy and scale follow-up

The differential harness now includes four deterministic shapes: a three-node tree, the existing grouped SKU/location DAG, a sparse 2×2 warehouse/product DAG, and a 4×8 warehouse/product DAG (45 nodes, 32 bottom series). Each method is checked against the declared coherence tolerance; constrained methods are also checked for nonnegative outputs. The report classifies violations above tolerance as genuine defects, non-zero residuals within tolerance as numerical tolerance, and estimator/constraint mismatches as expected semantic differences. Fixed-seed tests verify repeatability. Runtime is recorded per implementation and process-wide cumulative peak RSS per scenario; memory remains explicitly non-isolated by implementation, so no resource winner is claimed.
