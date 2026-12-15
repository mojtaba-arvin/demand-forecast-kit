# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT

from __future__ import annotations

import contextlib
import io
import os
import signal
import sys
import traceback
from multiprocessing import get_context
from multiprocessing.connection import Connection
from time import perf_counter
from typing import Any, Callable, TypeVar  # noqa: I001

T = TypeVar("T")


def _peak_rss_mb() -> float | None:
    try:
        import resource
    except ImportError:  # pragma: no cover - unavailable on some platforms
        return None
    peak = float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    return peak / (1024.0 * 1024.0 if sys.platform == "darwin" else 1024.0)


def _current_rss_mb() -> float | None:
    try:
        with open("/proc/self/statm", encoding="ascii") as statm:
            resident_pages = int(statm.read().split()[1])
        return resident_pages * os.sysconf("SC_PAGE_SIZE") / (1024.0 * 1024.0)
    except (OSError, IndexError, ValueError, AttributeError):
        return _peak_rss_mb()


def _rss_measurement(baseline_rss_mb: float | None) -> dict[str, float | None]:
    peak_rss_mb = _peak_rss_mb()
    peak_rss_delta_mb = (
        max(0.0, peak_rss_mb - baseline_rss_mb)
        if baseline_rss_mb is not None and peak_rss_mb is not None
        else None
    )
    return {
        "baseline_rss_mb": baseline_rss_mb,
        "peak_rss_mb": peak_rss_mb,
        "peak_rss_delta_mb": peak_rss_delta_mb,
    }


def _worker(
    connection: Connection,
    target: Callable[..., Any],
    args: tuple[Any, ...],
    kwargs: dict[str, Any],
) -> None:
    started = perf_counter()
    baseline_rss_mb = _current_rss_mb()
    stderr = io.StringIO()
    try:
        with contextlib.redirect_stderr(stderr):
            result = target(*args, **kwargs)
        message = {
            "status": "success",
            "termination_reason": "completed",
            "result": result,
            "elapsed_seconds": perf_counter() - started,
            **_rss_measurement(baseline_rss_mb),
            "error_type": None,
            "error": None,
            "traceback": None,
            "python_stderr": stderr.getvalue(),
        }
        try:
            connection.send(message)
        except Exception as exc:
            connection.send(
                {
                    "status": "error",
                    "termination_reason": "serialization_error",
                    "result": None,
                    "elapsed_seconds": perf_counter() - started,
                    **_rss_measurement(baseline_rss_mb),
                    "error_type": type(exc).__name__,
                    "error": f"worker result could not be serialized: {exc}",
                    "traceback": traceback.format_exc(),
                    "python_stderr": stderr.getvalue(),
                }
            )
    except BaseException as exc:
        connection.send(
            {
                "status": "error",
                "termination_reason": "exception",
                "result": None,
                "elapsed_seconds": perf_counter() - started,
                **_rss_measurement(baseline_rss_mb),
                "error_type": type(exc).__name__,
                "error": str(exc),
                "traceback": traceback.format_exc(),
                "python_stderr": stderr.getvalue(),
            }
        )
    finally:
        connection.close()


def run_isolated(
    target: Callable[..., T],
    *,
    args: tuple[Any, ...] = (),
    kwargs: dict[str, Any] | None = None,
    timeout_seconds: float = 3600.0,
) -> dict[str, Any]:
    """Run one picklable candidate in a fresh spawn process.

    Measure its peak RSS and return structured status.
    """
    if timeout_seconds <= 0:
        raise ValueError("timeout_seconds must be positive")

    context = get_context("spawn")
    parent, child = context.Pipe(duplex=False)
    process = context.Process(
        target=_worker,
        args=(child, target, args, kwargs or {}),
    )
    started = perf_counter()
    try:
        process.start()
    except Exception as exc:
        parent.close()
        child.close()
        return {
            "status": "error",
            "termination_reason": "spawn_error",
            "result": None,
            "elapsed_seconds": perf_counter() - started,
            "baseline_rss_mb": None,
            "peak_rss_mb": None,
            "peak_rss_delta_mb": None,
            "exit_code": None,
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": None,
            "python_stderr": "",
        }
    child.close()

    if not parent.poll(timeout_seconds):
        timed_out = process.is_alive()
        if timed_out:
            process.terminate()
        process.join(timeout=5)
        if process.is_alive():  # pragma: no cover - defensive process cleanup
            process.kill()
            process.join()
        parent.close()
        return {
            "status": "timeout" if timed_out else "error",
            "termination_reason": "timeout" if timed_out else "process_exit_without_result",
            "result": None,
            "elapsed_seconds": perf_counter() - started,
            "baseline_rss_mb": None,
            "peak_rss_mb": None,
            "peak_rss_delta_mb": None,
            "exit_code": process.exitcode,
            "error_type": "TimeoutError" if timed_out else "ChildProcessError",
            "error": (
                f"candidate exceeded {timeout_seconds} seconds"
                if timed_out
                else "candidate exited without returning a result"
            ),
            "traceback": None,
            "python_stderr": "",
        }

    try:
        message = parent.recv()
    except EOFError:
        exit_code = process.exitcode
        if exit_code == -getattr(signal, "SIGKILL", 9):
            termination_reason = "sigkill_or_oom"
        elif exit_code is not None and exit_code < 0:
            try:
                termination_reason = f"signal:{signal.Signals(-exit_code).name}"
            except ValueError:
                termination_reason = f"signal:{-exit_code}"
        else:
            termination_reason = "process_exit_without_result"
        message = {
            "status": "error",
            "termination_reason": termination_reason,
            "result": None,
            "elapsed_seconds": perf_counter() - started,
            "baseline_rss_mb": None,
            "peak_rss_mb": None,
            "peak_rss_delta_mb": None,
            "error_type": "ChildProcessError",
            "error": "candidate exited without returning a result",
            "traceback": None,
            "python_stderr": "",
        }
    finally:
        parent.close()

    process.join(timeout=5)
    if process.is_alive():  # pragma: no cover - defensive process cleanup
        process.terminate()
        process.join()
    message["exit_code"] = process.exitcode
    return message
