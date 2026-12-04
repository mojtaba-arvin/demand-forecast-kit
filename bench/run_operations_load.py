"""Run a bounded, dependency-free HTTP load/soak probe against a single-host deployment."""

from __future__ import annotations

import argparse
import json
import os
import platform
import socket
import statistics
import threading
import time
import urllib.error
import urllib.request
from collections import Counter
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit


def percentile(values: Sequence[float], quantile: float) -> float | None:
    """Return an interpolated percentile; an empty sample has no percentile."""
    if not 0.0 <= quantile <= 1.0:
        raise ValueError("quantile must be between zero and one")
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * quantile
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * fraction


def summarize(samples: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Summarize request latency and HTTP outcomes without discarding failures."""
    latencies = [float(item["latency_ms"]) for item in samples]
    statuses = Counter(str(item["status"]) for item in samples)
    successes = sum(1 for item in samples if item["success"])
    return {
        "requests": len(samples),
        "successful_requests": successes,
        "failed_requests": len(samples) - successes,
        "http_status_counts": dict(sorted(statuses.items())),
        "latency_ms": {
            "min": min(latencies) if latencies else None,
            "mean": statistics.fmean(latencies) if latencies else None,
            "p50": percentile(latencies, 0.50),
            "p95": percentile(latencies, 0.95),
            "p99": percentile(latencies, 0.99),
            "max": max(latencies) if latencies else None,
        },
    }


def _request(url: str, token: str | None, timeout: float) -> dict[str, Any]:
    headers = {"Accept": "application/json", "User-Agent": "demand-forecast-kit-slo-probe/1"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers, method="GET")
    started = time.perf_counter()
    status = 0
    success = False
    error: str | None = None
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = response.status
            response.read(64 * 1024)
            success = 200 <= status < 300
    except urllib.error.HTTPError as exc:
        status = exc.code
        error = f"http_{exc.code}"
        exc.close()
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        error = type(exc).__name__
    return {
        "latency_ms": (time.perf_counter() - started) * 1000.0,
        "status": status if status else (error or "transport_error"),
        "success": success,
    }


def capture_sqlite_status(
    base_url: str, token: str | None, timeout: float
) -> dict[str, Any]:
    """Capture one admin-only SQLite status snapshot without failing the load probe."""
    url = base_url.rstrip("/") + "/v1/ops/sqlite/status"
    headers = {"Accept": "application/json", "User-Agent": "demand-forecast-kit-slo-probe/1"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers, method="GET")
    captured_at = datetime.now(UTC).isoformat()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read(1024 * 1024).decode("utf-8"))
            return {
                "captured_at": captured_at,
                "http_status": response.status,
                "available": True,
                "snapshot": payload,
            }
    except urllib.error.HTTPError as exc:
        status = exc.code
        exc.close()
        return {
            "captured_at": captured_at,
            "http_status": status,
            "available": False,
            "reason": f"http_{status}",
        }
    except (
        urllib.error.URLError,
        TimeoutError,
        OSError,
        UnicodeDecodeError,
        json.JSONDecodeError,
    ) as exc:
        return {
            "captured_at": captured_at,
            "http_status": None,
            "available": False,
            "reason": type(exc).__name__,
        }


def run_probe(
    base_url: str,
    path: str,
    *,
    duration_seconds: float,
    concurrency: int,
    timeout_seconds: float,
    token: str | None = None,
    include_sqlite_status: bool = False,
) -> dict[str, Any]:
    """Run fixed-concurrency GET traffic for a bounded duration."""
    parsed_url = urlsplit(base_url)
    if (
        parsed_url.scheme not in {"http", "https"}
        or not parsed_url.hostname
        or parsed_url.username is not None
        or parsed_url.password is not None
        or parsed_url.path not in {"", "/"}
        or parsed_url.query
        or parsed_url.fragment
    ):
        raise ValueError(
            "base_url must be an origin URL without credentials, path, query, or fragment"
        )
    if not path.startswith("/") or "?" in path:
        raise ValueError("path must be an absolute URL path without a query string")
    if not 1 <= concurrency <= 128:
        raise ValueError("concurrency must be between 1 and 128")
    if not 1 <= duration_seconds <= 86400:
        raise ValueError("duration_seconds must be between 1 and 86400")
    if not 0.1 <= timeout_seconds <= 300:
        raise ValueError("timeout_seconds must be between 0.1 and 300")

    url = base_url.rstrip("/") + path
    sqlite_status_start = (
        capture_sqlite_status(base_url, token, timeout_seconds)
        if include_sqlite_status
        else None
    )
    started_at = datetime.now(UTC)
    deadline = time.monotonic() + duration_seconds
    samples: list[dict[str, Any]] = []
    lock = threading.Lock()

    def worker() -> None:
        local: list[dict[str, Any]] = []
        while time.monotonic() < deadline:
            local.append(_request(url, token, timeout_seconds))
        with lock:
            samples.extend(local)

    started = time.perf_counter()
    threads = [
        threading.Thread(target=worker, name=f"slo-probe-{index}", daemon=True)
        for index in range(concurrency)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=timeout_seconds + duration_seconds + 1)
    elapsed = time.perf_counter() - started
    sqlite_status_end = (
        capture_sqlite_status(base_url, token, timeout_seconds)
        if include_sqlite_status
        else None
    )

    report: dict[str, Any] = {
        "schema_version": 1,
        "started_at": started_at.isoformat(),
        "target": {"origin": base_url.rstrip("/"), "path": path, "method": "GET"},
        "profile": {
            "duration_seconds": duration_seconds,
            "concurrency": concurrency,
            "request_timeout_seconds": timeout_seconds,
        },
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "machine": platform.machine(),
            "processor": platform.processor() or "unknown",
            "cpu_count": os.cpu_count(),
            "hostname": socket.gethostname(),
        },
        "elapsed_seconds": elapsed,
        "throughput_requests_per_second": len(samples) / elapsed if elapsed else 0.0,
        "results": summarize(samples),
        "thresholds_enforced": False,
    }
    if include_sqlite_status:
        report["sqlite_status"] = {
            "start": sqlite_status_start,
            "end": sqlite_status_end,
        }
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default=os.environ.get("DEMAND_FORECAST_BASE_URL"))
    parser.add_argument("--path", default="/health/ready")
    parser.add_argument("--duration-seconds", type=float, default=60)
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--timeout-seconds", type=float, default=5)
    parser.add_argument("--token-env", default="DEMAND_FORECAST_API_TOKEN")
    parser.add_argument("--include-sqlite-status", action="store_true")
    parser.add_argument("--output", default="artifacts/operations-load-report.json")
    args = parser.parse_args()
    if not args.base_url:
        parser.error("--base-url or DEMAND_FORECAST_BASE_URL is required")

    report = run_probe(
        args.base_url,
        args.path,
        duration_seconds=args.duration_seconds,
        concurrency=args.concurrency,
        timeout_seconds=args.timeout_seconds,
        token=os.environ.get(args.token_env) or None,
        include_sqlite_status=args.include_sqlite_status,
    )
    output = os.path.abspath(args.output)
    os.makedirs(os.path.dirname(output), exist_ok=True)
    with open(output, "w", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, sort_keys=True, allow_nan=False)
        handle.write("\n")
    print(json.dumps({"report": output, "results": report["results"]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
