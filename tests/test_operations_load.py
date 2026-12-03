from __future__ import annotations

import pytest

from bench.run_operations_load import percentile, summarize


def test_percentile_interpolates_and_handles_empty_samples() -> None:
    assert percentile([], 0.95) is None
    assert percentile([1.0, 2.0, 3.0, 4.0], 0.5) == 2.5
    assert percentile([1.0, 2.0, 3.0, 4.0], 0.95) == pytest.approx(3.85)


def test_percentile_rejects_invalid_quantile() -> None:
    with pytest.raises(ValueError, match="quantile"):
        percentile([1.0], 1.1)


def test_summary_preserves_failures_and_status_distribution() -> None:
    report = summarize(
        [
            {"latency_ms": 10.0, "status": 200, "success": True},
            {"latency_ms": 20.0, "status": 503, "success": False},
            {"latency_ms": 30.0, "status": "TimeoutError", "success": False},
        ]
    )
    assert report["requests"] == 3
    assert report["successful_requests"] == 1
    assert report["failed_requests"] == 2
    assert report["http_status_counts"] == {"200": 1, "503": 1, "TimeoutError": 1}
    assert report["latency_ms"]["p50"] == 20.0
