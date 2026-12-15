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
    dimensions = {
        (item["method"], item["nonnegative"])
        for item in result["hierarchicalforecast"]
    }

    assert dimensions == {
        ("mint_cov", False),
        ("mint_cov", True),
        ("mint_shrink", False),
        ("mint_shrink", True),
    }
    assert result["residual_count"] >= 2
    assert result["forecast_sample_count"] >= 1
