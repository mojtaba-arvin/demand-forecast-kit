from __future__ import annotations

import pytest

from evals.run_hierarchicalforecast_comparison import _run_scenario


def run_optional_scenario(name: str) -> dict[str, object]:
    pytest.importorskip("numpy")
    pytest.importorskip("hierarchicalforecast")
    return _run_scenario(name)



@pytest.mark.parametrize("scenario", ["simple-tree", "sku-location-grouped-dag"])
def test_hierarchicalforecast_mintrace_is_coherent_for_supported_hierarchies(
    scenario: str,
) -> None:
    result = run_optional_scenario(scenario)

    assert result["failures"] == []
    assert result["local_implementation"]["coherence_max_violation"] <= 1e-8
    assert len(result["hierarchicalforecast"]) == 4

    for method in result["hierarchicalforecast"]:
        assert method["coherence_max_violation"] <= 1e-7
        assert method["runtime_seconds"] >= 0.0
        if method["nonnegative"]:
            assert method["negative_count"] == 0
            assert method["minimum_bottom_value"] >= -1e-8



def test_hierarchicalforecast_comparison_records_estimator_and_constraint_dimensions() -> None:
    result = run_optional_scenario("simple-tree")
    dimensions = {(item["method"], item["nonnegative"]) for item in result["hierarchicalforecast"]}

    assert dimensions == {
        ("mint_cov", False),
        ("mint_cov", True),
        ("mint_shrink", False),
        ("mint_shrink", True),
    }
    assert result["residual_count"] >= 2
    assert result["forecast_sample_count"] >= 1




def test_comparison_reports_known_truth_error_and_process_memory_scope() -> None:
    result = run_optional_scenario("simple-tree")

    local = result["local_implementation"]
    assert local["base_forecast_mae_against_known_truth"] >= 0.0
    assert local["reconciled_mae_against_known_truth"] >= 0.0
    assert result["process_peak_rss_bytes"] > 0
    assert "process-wide cumulative" in result["memory_measurement_scope"]

    for method in result["hierarchicalforecast"]:
        assert method["reconciled_mae_against_known_truth"] >= 0.0
        assert method["mean_absolute_difference_from_local"] >= 0.0
        assert "delta_from_local_mae" not in method



def test_local_mint_rejects_short_residual_history_and_regularizes_singular_covariance() -> None:
    from demand_forecast_kit.reconciliation import MinTReconciler

    reconciler = MinTReconciler(
        node_ids=("total", "a", "b"),
        bottom_ids=("a", "b"),
        summing_matrix=((1.0, 1.0), (1.0, 0.0), (0.0, 1.0)),
    )

    with pytest.raises(ValueError, match="at least two"):
        reconciler.fit(((1.0, 1.0, 1.0),))

    fitted = reconciler.fit(
        (
            (1.0, 2.0, 3.0),
            (1.0, 2.0, 3.0),
            (1.0, 2.0, 3.0),
        )
    )
    values = fitted.reconcile_samples(((8.0, 3.0, 4.0),))

    assert len(values) == 1
    assert all(value >= 0.0 for value in values[0])
    assert values[0][0] == pytest.approx(values[0][1] + values[0][2])
