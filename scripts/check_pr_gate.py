#!/usr/bin/env python3
"""Fail the aggregate CI gate when any applicable prerequisite is not successful."""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping

REQUIRED_ALWAYS = ("quality", "packaging", "restic-recovery")
REQUIRED_PULL_REQUEST = ("branch-name",)
BOOTSTRAP_POLICY_PR = 110


def gate_errors(event_name: str, results: Mapping[str, str], pr_number: int = 0) -> list[str]:
    required = list(REQUIRED_ALWAYS)
    if event_name == "pull_request":
        required.extend(REQUIRED_PULL_REQUEST)
        if pr_number != BOOTSTRAP_POLICY_PR:
            required.extend(("commit-messages", "commit-identity"))
    errors = []
    for job in required:
        result = results.get(job)
        if result != "success":
            errors.append(f"{job} must succeed; got {result!r}")
    return errors


def main() -> int:
    event_name = os.getenv("EVENT_NAME", "")
    results = {
        "branch-name": os.getenv("BRANCH_NAME_RESULT", ""),
        "quality": os.getenv("QUALITY_RESULT", ""),
        "packaging": os.getenv("PACKAGING_RESULT", ""),
        "restic-recovery": os.getenv("RESTIC_RESULT", ""),
        "commit-messages": os.getenv("COMMIT_MESSAGES_RESULT", ""),
        "commit-identity": os.getenv("IDENTITY_RESULT", ""),
    }
    pr_number = int(os.getenv("PR_NUMBER") or "0")
    errors = gate_errors(event_name, results, pr_number)
    if errors:
        print("\n".join("ERROR: " + error for error in errors), file=sys.stderr)
        return 1
    print(f"PASS: aggregate gate satisfied for {event_name or 'unknown'} event")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
