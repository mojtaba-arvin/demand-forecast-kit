"""Probabilistic demand forecasting and inventory decision primitives."""

from demand_forecast_kit.backtesting import (
    ArtifactMetadata,
    BacktestConfig,
    BacktestQualification,
    BacktestReport,
    FoldEvaluation,
    ModelSummary,
    RollingOriginSplit,
    SeriesBacktestQualification,
    SkippedSeries,
    qualify_backtest_history,
    rolling_origin_splits,
    run_backtest,
    write_evaluation_artifact,
)
from demand_forecast_kit.cold_start import (
    ColdStartDecision,
    ColdStartPolicy,
    ColdStartRouter,
)
from demand_forecast_kit.contracts import QuantileForecast
from demand_forecast_kit.customer_demand import (
    B2B_EVENT_SCHEMA_VERSION,
    B2B_FORECAST_SCHEMA_VERSION,
    B2B_MODEL_VERSION,
    B2BCustomerForecast,
    B2BEvaluationReport,
    B2BForecastMetrics,
    B2BOrderEvent,
    CalibrationBin,
    OrderLineLedger,
    effective_events_as_of,
    evaluate_b2b_forecasts,
    forecast_customer_product_demand,
    summarize_order_lines,
    validate_event_stream,
)
from demand_forecast_kit.decisions import OrderRecommendation, newsvendor_order
from demand_forecast_kit.feature_snapshots import (
    CONTRACT_VERSION as FEATURE_SNAPSHOT_CONTRACT_VERSION,
)
from demand_forecast_kit.feature_snapshots import (
    FeatureObservation,
    FeatureSnapshot,
    build_feature_snapshot,
    deserialize_feature_snapshot,
    serialize_feature_snapshot,
)
from demand_forecast_kit.forecast_artifacts import (
    CONTRACT_VERSION as FORECAST_ARTIFACT_CONTRACT_VERSION,
)
from demand_forecast_kit.forecast_artifacts import (
    deserialize_forecast_artifact,
    serialize_forecast_artifact,
    validate_forecast_artifact,
)
from demand_forecast_kit.inventory import (
    InventoryEvaluationReport,
    InventoryScenario,
    ScenarioDecision,
    evaluate_inventory_policy,
)
from demand_forecast_kit.lead_time import (
    LeadTimeCalibrationBacktest,
    LeadTimeDemandDistribution,
    backtest_lead_time_calibration,
    calibrate_lead_time_demand,
    to_inventory_scenario,
)
from demand_forecast_kit.metrics import (
    interval_coverage,
    mean_absolute_scaled_error,
    pinball_loss,
    weighted_quantile_loss,
)
from demand_forecast_kit.model_registry import (
    ModelActivation,
    ModelArtifactRecord,
    ModelArtifactRegistry,
)
from demand_forecast_kit.models import (
    AutoARIMAAdapter,
    AutoETSAdapter,
    CrostonAdapter,
    ForecastAdapter,
    SeasonalNaiveAdapter,
    ThetaAdapter,
    TSBAdapter,
)
from demand_forecast_kit.policy_comparison import (
    InventoryPolicy,
    MetricInterval,
    PolicyScenarioEvaluation,
    ReplenishmentScenarioComparison,
    compare_inventory_policies,
    compare_replenishment_scenarios,
)
from demand_forecast_kit.routing import (
    CandidateScore,
    ModelRouter,
    RoutingDecision,
    write_routing_artifact,
)

__version__ = "0.1.0"

__all__ = [
    "ArtifactMetadata",
    "AutoARIMAAdapter",
    "AutoETSAdapter",
    "BacktestConfig",
    "BacktestQualification",
    "BacktestReport",
    "B2B_EVENT_SCHEMA_VERSION",
    "B2B_FORECAST_SCHEMA_VERSION",
    "B2B_MODEL_VERSION",
    "B2BCustomerForecast",
    "B2BEvaluationReport",
    "B2BForecastMetrics",
    "B2BOrderEvent",
    "CalibrationBin",
    "CandidateScore",
    "ColdStartDecision",
    "ColdStartPolicy",
    "ColdStartRouter",
    "CrostonAdapter",
    "ForecastAdapter",
    "FeatureObservation",
    "FeatureSnapshot",
    "FEATURE_SNAPSHOT_CONTRACT_VERSION",
    "FoldEvaluation",
    "InventoryEvaluationReport",
    "InventoryPolicy",
    "InventoryScenario",
    "MetricInterval",
    "LeadTimeCalibrationBacktest",
    "LeadTimeDemandDistribution",
    "ModelActivation",
    "ModelArtifactRecord",
    "ModelArtifactRegistry",
    "ModelRouter",
    "ModelSummary",
    "OrderRecommendation",
    "PolicyScenarioEvaluation",
    "ReplenishmentScenarioComparison",
    "QuantileForecast",
    "FORECAST_ARTIFACT_CONTRACT_VERSION",
    "build_feature_snapshot",
    "deserialize_feature_snapshot",
    "deserialize_forecast_artifact",
    "serialize_feature_snapshot",
    "serialize_forecast_artifact",
    "validate_forecast_artifact",
    "RollingOriginSplit",
    "RoutingDecision",
    "ScenarioDecision",
    "SeasonalNaiveAdapter",
    "SkippedSeries",
    "SeriesBacktestQualification",
    "TSBAdapter",
    "ThetaAdapter",
    "evaluate_inventory_policy",
    "OrderLineLedger",
    "effective_events_as_of",
    "evaluate_b2b_forecasts",
    "forecast_customer_product_demand",
    "summarize_order_lines",
    "validate_event_stream",
    "compare_inventory_policies",
    "compare_replenishment_scenarios",
    "backtest_lead_time_calibration",
    "calibrate_lead_time_demand",
    "to_inventory_scenario",
    "interval_coverage",
    "mean_absolute_scaled_error",
    "newsvendor_order",
    "pinball_loss",
    "qualify_backtest_history",
    "rolling_origin_splits",
    "run_backtest",
    "weighted_quantile_loss",
    "write_evaluation_artifact",
    "write_routing_artifact",
]
