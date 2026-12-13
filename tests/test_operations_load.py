from __future__ import annotations

import json
import urllib.request

import pytest

from bench.run_operations_load import _RateLimiter, capture_sqlite_status, percentile, summarize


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


def test_sqlite_status_capture_uses_admin_token_without_recording_it(monkeypatch) -> None:
    captured: dict[str, object] = {}

    class FakeResponse:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *_args) -> None:
            return None

        def read(self, _limit: int) -> bytes:
            return json.dumps({"read_only": True, "tenant_labels_included": False}).encode("utf-8")

    def fake_urlopen(request, timeout: float):
        captured["url"] = request.full_url
        captured["authorization"] = request.get_header("Authorization")
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    report = capture_sqlite_status("https://example.test", "admin-secret", 3.0)

    assert captured == {
        "url": "https://example.test/v1/ops/sqlite/status",
        "authorization": "Bearer admin-secret",
        "timeout": 3.0,
    }
    assert report["available"] is True
    assert report["snapshot"]["tenant_labels_included"] is False
    assert "admin-secret" not in json.dumps(report)



def test_rate_limiter_schedules_shared_slots_and_stops_at_deadline(monkeypatch) -> None:
    clock = {"now": 0.0}
    sleeps: list[float] = []

    def monotonic() -> float:
        return clock["now"]

    def sleep(seconds: float) -> None:
        sleeps.append(seconds)
        clock["now"] += seconds

    monkeypatch.setattr("bench.run_operations_load.time.monotonic", monotonic)
    monkeypatch.setattr("bench.run_operations_load.time.sleep", sleep)

    limiter = _RateLimiter(2.0, deadline=1.1)

    assert limiter.wait() is True
    assert limiter.wait() is True
    assert limiter.wait() is True
    assert limiter.wait() is False
    assert sleeps == [0.5, 0.5]


@pytest.mark.parametrize("rate", [0.0, -1.0, float("inf"), float("nan")])
def test_rate_limiter_rejects_invalid_rates(rate: float) -> None:
    with pytest.raises(ValueError, match="requests_per_second"):
        _RateLimiter(rate, deadline=10.0)
