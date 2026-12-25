# Competitive landscape

**Purpose:** directional product context, not a feature-parity scorecard or a claim of independent market validation.

## Reference projects

| Project | Primary strength | Distinction relevant to DFK |
|---|---|---|
| [StatsForecast](https://github.com/Nixtla/statsforecast) | Fast statistical forecasting models and scalable forecasting workflows | DFK combines adapter-based model execution with explicit rolling-origin evidence, probabilistic evaluation, and inventory/replenishment decision inputs. |
| [Darts](https://github.com/unit8co/darts) | A broad Python time-series toolkit with a unified API across forecasting models and related workflows | DFK is narrower: demand-series contracts, evidence-gated model routing, lead-time calibration, and reproducible inventory-policy evaluation are central product concerns. |
| [Kedro](https://github.com/kedro-org/kedro) | Reproducible, modular data-science pipelines and project structure | Kedro addresses pipeline orchestration and project organization; DFK focuses on forecasting and planning-domain contracts and can be embedded in a wider pipeline. |

## Interpretation

These projects occupy adjacent but different layers. They are useful integration and comparison references, not presumed substitutes or dependencies. DFK should continue to prefer small, optional adapters and stable public contracts over adopting another project's runtime.

## Evidence limits

This is a qualitative comparison based on each project's public repository and published documentation. It does not claim exhaustive feature coverage, benchmark superiority, customer preference, pricing comparison, or validated market demand. Revisit it when a concrete user workflow or reproducible comparison justifies doing so.
