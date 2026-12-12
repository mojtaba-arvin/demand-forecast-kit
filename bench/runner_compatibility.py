"""Shared runner-environment compatibility checks for benchmark calibration and comparison."""

from __future__ import annotations

import math
from typing import Any

GITHUB_HOSTED_MEMORY_RELATIVE_TOLERANCE = 0.01


def assert_compatible_environment(
    reference: dict[str, Any],
    candidate: dict[str, Any],
    *,
    memory_relative_tolerance: float = 0.0,
    ignore_runner_name: bool = False,
) -> None:
    if not math.isfinite(memory_relative_tolerance) or not 0.0 <= memory_relative_tolerance < 1.0:
        raise ValueError("memory_relative_tolerance must be finite and in [0, 1)")

    expected = dict(reference)
    observed = dict(candidate)

    if memory_relative_tolerance > 0.0:
        expected_memory = expected.pop("memory_bytes", None)
        observed_memory = observed.pop("memory_bytes", None)
        for value in (expected_memory, observed_memory):
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError("compatible runner artifacts must include positive memory_bytes")
        relative_memory_delta = abs(expected_memory - observed_memory) / max(
            expected_memory, observed_memory
        )
        if relative_memory_delta > memory_relative_tolerance:
            tolerance_label = f"{memory_relative_tolerance:.0%}"
            tolerance_scope = (
                " GitHub-hosted"
                if memory_relative_tolerance == GITHUB_HOSTED_MEMORY_RELATIVE_TOLERANCE
                else ""
            )
            raise ValueError(
                f"benchmark memory differs beyond the {tolerance_label}"
                f"{tolerance_scope} compatibility tolerance"
            )

    if ignore_runner_name:
        expected_runner = expected.get("runner")
        observed_runner = observed.get("runner")
        if not isinstance(expected_runner, dict) or not isinstance(observed_runner, dict):
            raise ValueError("compatible runner artifacts must include runner identity metadata")
        expected_runner = dict(expected_runner)
        observed_runner = dict(observed_runner)
        # Hosted runner instance names are ephemeral; retain them in raw artifacts.
        expected_runner.pop("RUNNER_NAME", None)
        observed_runner.pop("RUNNER_NAME", None)
        expected["runner"] = expected_runner
        observed["runner"] = observed_runner

    if observed != expected:
        raise ValueError("benchmark environments differ; compatibility check failed")
