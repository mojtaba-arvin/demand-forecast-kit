# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Differentially compare the local MinT implementation with HierarchicalForecast."""

from __future__ import annotations

import argparse
import json
import resource
import sys
from importlib.metadata import version
from pathlib import Path
from time import perf_counter
from typing import Any

from demand_forecast_kit.reconciliation import MinTReconciler


def _warehouse_sku_id(warehouse: str, sku: str) -> str:
    return f"warehouse-{warehouse}-sku-{sku}"


def _crossed_hierarchy(
    warehouses: tuple[str, ...],
    skus: tuple[str, ...],
) -> dict[str, Any]:
    """Build a sparse warehouse × SKU grouped DAG with aggregate and leaf rows."""
    bottom_ids = tuple(
        _warehouse_sku_id(warehouse, sku)
        for warehouse in warehouses
        for sku in skus
    )
    aggregate_ids = (
        "all-warehouses",
        *(f"warehouse-{warehouse}" for warehouse in warehouses),
        *(f"sku-{sku}" for sku in skus),
    )
    node_ids = (*aggregate_ids, *bottom_ids)
    bottom_count = len(bottom_ids)
    rows: list[tuple[float, ...]] = [tuple(1.0 for _ in bottom_ids)]
    for warehouse in warehouses:
        rows.append(
            tuple(
                1.0 if bottom_warehouse == warehouse else 0.0
                for bottom_warehouse in warehouses
                for _sku in skus
            )
        )
    for sku in skus:
        rows.append(
            tuple(
                1.0 if bottom_sku == sku else 0.0
                for _warehouse in warehouses
                for bottom_sku in skus
            )
        )
    rows.extend(
        tuple(1.0 if column == index else 0.0 for column in range(bottom_count))
        for index in range(bottom_count)
    )
    return {
        "node_ids": node_ids,
        "bottom_ids": bottom_ids,
        "summing_matrix": tuple(rows),
    }


SCENARIOS: dict[str, dict[str, Any]] = {
    "simple-tree": {
        "node_ids": ("total", "sku-a", "sku-b"),
        "bottom_ids": ("sku-a", "sku-b"),
        "summing_matrix": ((1.0, 1.0), (1.0, 0.0), (0.0, 1.0)),
    },
    "sparse-warehouse-product-dag": _crossed_hierarchy(("east", "west"), ("alpha", "beta")),
    "medium-warehouse-product-dag": _crossed_hierarchy(
        ("north", "south", "east", "west"),
        ("sku-01", "sku-02", "sku-03", "sku-04", "sku-05", "sku-06", "sku-07", "sku-08"),
    ),
    "sku-location-grouped-dag": {
        "node_ids": (
            "sku-1",
            "sku-2",
            "location-1",
            "location-2",
            "sku-1-location-1",
            "sku-1-location-2",
            "sku-2-location-1",
            "sku-2-location-2",
        ),
        "bottom_ids": (
            "sku-1-location-1",
            "sku-1-location-2",
            "sku-2-location-1",
            "sku-2-location-2",
        ),
        "summing_matrix": (
            (1.0, 1.0, 0.0, 0.0),
            (0.0, 0.0, 1.0, 1.0),
            (1.0, 0.0, 1.0, 0.0),
            (0.0, 1.0, 0.0, 1.0),
            (1.0, 0.0, 0.0, 0.0),
            (0.0, 1.0, 0.0, 0.0),
            (0.0, 0.0, 1.0, 0.0),
            (0.0, 0.0, 0.0, 1.0),
        ),
    },
}


def _coherence_metrics(values: Any, summing_matrix: Any, bottom_count: int) -> dict[str, Any]:
    import numpy as np

    expected = values[:, -bottom_count:] @ summing_matrix.T
    return {
        "coherence_max_violation": float(np.max(np.abs(values - expected))),
        "negative_count": int(np.sum(values < -1e-8)),
        "minimum_bottom_value": float(np.min(values[:, -bottom_count:])),
    }


def _run_scenario(
    scenario_name: str,
    *,
    seed: int = 42,
    residual_count: int = 64,
    forecast_samples: int = 128,
) -> dict[str, Any]:
    """Run current and reference reconciliations with identical inputs."""
    try:
        import numpy as np
        from hierarchicalforecast.methods import MinTrace
    except ImportError as exc:
        raise RuntimeError(
            'Install the optional "reconciliation-research" extra to run this comparison.'
        ) from exc

    if scenario_name not in SCENARIOS:
        raise ValueError(f"unknown scenario: {scenario_name}")
    scenario = SCENARIOS[scenario_name]
    node_ids = tuple(scenario["node_ids"])
    bottom_ids = tuple(scenario["bottom_ids"])
    summing_matrix = np.asarray(scenario["summing_matrix"], dtype=np.float64)
    node_count, bottom_count = summing_matrix.shape
    aggregate_count = node_count - bottom_count
    rng = np.random.default_rng(seed)

    # Construct correlated, aligned out-of-sample residuals for every hierarchy node.
    bottom_errors = rng.normal(0.0, 3.0, size=(residual_count, bottom_count))
    aggregate_noise = rng.normal(0.0, 1.0, size=(residual_count, aggregate_count))
    aggregate_errors = bottom_errors @ summing_matrix[:aggregate_count].T + aggregate_noise
    residuals = np.column_stack((aggregate_errors, bottom_errors))

    # Positive fitted values make the residual-to-actual mapping explicit and realistic.
    y_hat_insample = np.vstack(
        [np.full(residual_count, 100.0 + 10.0 * index) for index in range(node_count)]
    )
    y_insample = y_hat_insample + residuals.T
    if not np.allclose(y_insample - y_hat_insample, residuals.T, rtol=0.0, atol=1e-12):
        raise RuntimeError("reference and local implementations do not share identical residuals")

    # Include negative base values to exercise the nonnegative reconciliation boundary.
    true_bottom = rng.uniform(5.0, 25.0, size=(forecast_samples, bottom_count))
    true_aggregate = true_bottom @ summing_matrix[:aggregate_count].T
    true_samples = np.column_stack((true_aggregate, true_bottom))
    base_samples = true_samples + rng.normal(0.0, 5.0, size=true_samples.shape)

    local = MinTReconciler(
        node_ids=node_ids,
        bottom_ids=bottom_ids,
        summing_matrix=tuple(tuple(float(value) for value in row) for row in summing_matrix),
        shrinkage=0.2,
        ridge=1e-8,
    ).fit(residuals.tolist())
    started = perf_counter()
    local_values = np.asarray(local.reconcile_samples(base_samples.tolist()), dtype=np.float64)
    local_seconds = perf_counter() - started
    local_metrics = _coherence_metrics(local_values, summing_matrix, bottom_count)
    local_metrics.update(
        {
            "mean_absolute_adjustment": float(np.mean(np.abs(local_values - base_samples))),
            "base_forecast_mae_against_known_truth": float(
                np.mean(np.abs(base_samples - true_samples))
            ),
            "reconciled_mae_against_known_truth": float(
                np.mean(np.abs(local_values - true_samples))
            ),
            "runtime_seconds": local_seconds,
            "covariance_shrinkage": 0.2,
            "ridge": 1e-8,
        }
    )

    reference_results: list[dict[str, Any]] = []
    failures: list[dict[str, str]] = []
    for method in ("mint_cov", "mint_shrink"):
        for nonnegative in (False, True):
            started = perf_counter()
            try:
                reconciler = MinTrace(
                    method=method,
                    nonnegative=nonnegative,
                    mint_shr_ridge=2e-8,
                    num_threads=1,
                )
                result = reconciler.fit_predict(
                    S=summing_matrix,
                    y_hat=base_samples.T,
                    y_insample=y_insample,
                    y_hat_insample=y_hat_insample,
                )
                values = np.asarray(result["mean"], dtype=np.float64).T
                elapsed = perf_counter() - started
                metrics = _coherence_metrics(values, summing_matrix, bottom_count)
                metrics.update(
                    {
                        "method": method,
                        "nonnegative": nonnegative,
                        "mean_absolute_adjustment": float(np.mean(np.abs(values - base_samples))),
                        "mean_absolute_difference_from_local": float(
                            np.mean(np.abs(values - local_values))
                        ),
                        "reconciled_mae_against_known_truth": float(
                            np.mean(np.abs(values - true_samples))
                        ),
                        "runtime_seconds": elapsed,
                    }
                )
                reference_results.append(metrics)
            except Exception as exc:
                failures.append(
                    {
                        "method": method,
                        "nonnegative": str(nonnegative).lower(),
                        "reason": f"{type(exc).__name__}: {exc}",
                    }
                )

    covariance_condition = float(np.linalg.cond(np.cov(residuals, rowvar=False)))
    comparison_classification: list[dict[str, Any]] = []
    if local_metrics["coherence_max_violation"] > 1e-7:
        local_classification = "genuine_defect"
        local_reason = "local reconciled outputs violate the hierarchy coherence tolerance"
    elif local_metrics["coherence_max_violation"] > 0.0:
        local_classification = "numerical_tolerance"
        local_reason = "local coherence residual is non-zero but within the declared tolerance"
    else:
        local_classification = "expected_semantic_difference"
        local_reason = "local implementation is the retained reference point for comparison"
    comparison_classification.append(
        {
            "implementation": "local",
            "classification": local_classification,
            "reason": local_reason,
        }
    )
    for method_result in reference_results:
        if method_result["coherence_max_violation"] > 1e-7 or (
            method_result["nonnegative"] and method_result["negative_count"] > 0
        ):
            classification = "genuine_defect"
            reason = "reference output violates a declared coherence or nonnegative invariant"
        elif method_result["coherence_max_violation"] > 0.0:
            classification = "numerical_tolerance"
            reason = "coherence residual is non-zero but within the declared tolerance"
        else:
            classification = "expected_semantic_difference"
            reason = (
                "reference covariance estimator and/or constrained solver differs from "
                "the local fixed-shrinkage plus clip-and-rebuild implementation"
            )
        comparison_classification.append(
            {
                "method": method_result["method"],
                "nonnegative": method_result["nonnegative"],
                "classification": classification,
                "reason": reason,
                "coherence_max_violation": method_result["coherence_max_violation"],
                "negative_count": method_result["negative_count"],
            }
        )
    for failure in failures:
        comparison_classification.append(
            {
                **failure,
                "classification": "genuine_defect",
                "reason": "reference method failed to produce a comparable result",
            }
        )
    peak_rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    process_peak_rss_bytes = int(peak_rss if sys.platform == "darwin" else peak_rss * 1024)
    return {
        "scenario": scenario_name,
        "node_count": node_count,
        "bottom_count": bottom_count,
        "residual_count": residual_count,
        "forecast_sample_count": forecast_samples,
        "seed": seed,
        "process_peak_rss_bytes": process_peak_rss_bytes,
        "memory_measurement_scope": (
            "process-wide cumulative peak RSS; not isolated by implementation"
        ),
        "covariance_condition_number": (
            covariance_condition if np.isfinite(covariance_condition) else None
        ),
        "local_implementation": local_metrics,
        "hierarchicalforecast": reference_results,
        "failures": failures,
        "comparison_classification": comparison_classification,
    }


def run_comparison(
    *,
    output: Path = Path("artifacts/hierarchicalforecast-mint-comparison.json"),
    seed: int = 42,
) -> dict[str, Any]:
    """Run deterministic synthetic tree, sparse DAG, and medium-size network comparisons."""
    try:
        from hierarchicalforecast.methods import MinTrace  # noqa: F401
    except ImportError as exc:
        raise RuntimeError(
            'Install the optional "reconciliation-research" extra to run this comparison.'
        ) from exc

    results = [_run_scenario(name, seed=seed + index) for index, name in enumerate(SCENARIOS)]
    if any(not result["hierarchicalforecast"] for result in results):
        raise RuntimeError("HierarchicalForecast produced no successful method results")
    payload: dict[str, Any] = {
        "schema_version": 1,
        "benchmark": "synthetic-hierarchicalforecast-mint-differential",
        "provenance": {
            "reference_package": "hierarchicalforecast",
            "reference_version": version("hierarchicalforecast"),
            "reference_license": "Apache-2.0",
            "numpy_version": version("numpy"),
            "seed": seed,
            "data_kind": "deterministic synthetic residuals and base forecast samples",
        },
        "local_configuration": {
            "estimator": "sample covariance with fixed diagonal shrinkage",
            "shrinkage": 0.2,
            "ridge": 1e-8,
            "nonnegative_behavior": (
                "clip reconciled bottom forecasts at zero and rebuild aggregates"
            ),
        },
        "comparison_rules": {
            "coherence_tolerance": 1e-7,
            "classification": {
                "expected_semantic_difference": (
                    "different covariance estimators or nonnegative constraint solvers"
                ),
                "numerical_tolerance": "coherence violation at or below 1e-7",
                "genuine_defect": (
                    "coherence/nonnegative invariant violation or a failed reference method"
                ),
            },
        },
        "reference_methods": [
            {"method": "mint_cov", "nonnegative": False},
            {"method": "mint_cov", "nonnegative": True},
            {"method": "mint_shrink", "nonnegative": False},
            {"method": "mint_shrink", "nonnegative": True},
        ],
        "results": results,
        "limitations": [
            "Synthetic fixtures validate numerical and structural behavior only; "
            "they do not prove forecast accuracy or retail outcomes.",
            "The local fixed-shrinkage covariance estimator is not identical to "
            "HierarchicalForecast's Schäfer-Strimmer mint_shrink estimator.",
            "Runtime and process-wide peak RSS on small synthetic fixtures are diagnostic; "
            "memory is not isolated by implementation; neither metric is a production-scale "
            "ranking.",
            "This comparison evaluates point reconciliation, not probabilistic "
            "interval calibration.",
        ],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        + "\n",
        encoding="utf-8",
    )
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("artifacts/hierarchicalforecast-mint-comparison.json"),
    )
    args = parser.parse_args()
    result = run_comparison(output=args.output, seed=args.seed)
    print(json.dumps(result["results"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
