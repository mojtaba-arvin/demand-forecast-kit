from __future__ import annotations

from math import isfinite

import pytest

from evals.run_stockpyl_safety_stock_comparison import run_comparison


def test_stockpyl_rq_comparison_is_reproducible_and_reports_both_costs() -> None:
    pytest.importorskip("stockpyl")
    result = run_comparison()

    assert result["provenance"]["reference_version"] == "1.0.2"
    assert result["provenance"]["reference_license"] == "MIT"
    assert len(result["results"]) == 3
    for row in result["results"]:
        assert row["current_quantile_reorder_point"] >= 0.0
        assert row["current_safety_stock"] >= 0.0
        assert isfinite(row["stockpyl_cost_optimal_reorder_point"])
        assert row["current_policy_cost_per_day"] >= 0.0
        assert row["stockpyl_policy_cost_per_day"] >= 0.0
        assert row["stockpyl_policy_cost_per_day"] <= row["current_policy_cost_per_day"] + 1e-8
