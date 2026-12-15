from __future__ import annotations

from math import isfinite

import pytest

from evals.run_stockpyl_safety_stock_comparison import run_comparison


def test_stockpyl_rq_comparison_is_reproducible_and_reports_service_metrics() -> None:
    pytest.importorskip("stockpyl")
    result = run_comparison()

    assert result["provenance"]["reference_version"] == "1.0.2"
    assert result["provenance"]["reference_license"] == "MIT"
    assert result["assumptions"]["case_count"] == 54
    assert len(result["results"]) == 54

    for row in result["results"]:
        assert row["current_quantile_reorder_point"] >= 0.0
        assert row["current_safety_stock"] >= 0.0
        assert isfinite(row["stockpyl_cost_optimal_reorder_point"])
        assert row["current_policy_expected_cost_per_period"] >= 0.0
        assert row["stockpyl_policy_expected_cost_per_period"] >= 0.0
        assert (
            row["stockpyl_policy_expected_cost_per_period"]
            <= row["current_policy_expected_cost_per_period"] + 1e-7
        )
        for policy in ("current_policy_service_metrics", "stockpyl_policy_service_metrics"):
            metrics = row[policy]
            assert 0.0 <= metrics["cycle_service_level"] <= 1.0
            assert 0.0 <= metrics["shortage_probability"] <= 1.0
            assert 0.0 <= metrics["fill_rate_proxy"] <= 1.0
            assert metrics["expected_shortage_units_per_protection_period"] >= 0.0
            assert metrics["average_pipeline_inventory"] >= 0.0
