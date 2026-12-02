#!/usr/bin/env python3
"""Fail the aggregate CI gate when any applicable prerequisite is not successful."""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping

REQUIRED_HEAVY = ("quality", "packaging", "restic-recovery")
REQUIRED_PULL_REQUEST = ("branch-name",)
BOOTSTRAP_POLICY_PR = 110
DOCS_ONLY_ACCEPTED_RESULTS = frozenset({"success", "skipped"})


def gate_errors(
    event_name: str,
    results: Mapping[str, str],
    pr_number: int = 0,
    docs_only: bool = False,
) -> list[str]:
    """Return failures, allowing heavy jobs to skip only for a verified docs-only PR."""
    required = ["change-scope"]
    if event_name == "pull_request":
        required.extend(REQUIRED_PULL_REQUEST)
        if pr_number != BOOTSTRAP_POLICY_PR:
            required.extend(("commit-messages", "commit-identity"))

    if event_name == "pull_request" and docs_only:
        for job in REQUIRED_HEAVY:
            result = results.get(job)
            if result not in DOCS_ONLY_ACCEPTED_RESULTS:
                return [
                    f"{job} must succeed or be intentionally skipped for docs-only changes; "
                    f"got {result!r}"
                ]
    else:
        required.extend(REQUIRED_HEAVY)

    errors = []
    for job in required:
        result = results.get(job)
        if result != "success":
            errors.append(f"{job} must succeed; got {result!r}")
    return errors


def main() -> int:
    event_name = os.getenv("EVENT_NAME", "")
    results = {
        "change-scope": os.getenv("CHANGE_SCOPE_RESULT", ""),
        "branch-name": os.getenv("BRANCH_NAME_RESULT", ""),
        "quality": os.getenv("QUALITY_RESULT", ""),
        "packaging": os.getenv("PACKAGING_RESULT", ""),
        "restic-recovery": os.getenv("RESTIC_RESULT", ""),
        "commit-messages": os.getenv("COMMIT_MESSAGES_RESULT", ""),
        "commit-identity": os.getenv("IDENTITY_RESULT", ""),
    }
    pr_number = int(os.getenv("PR_NUMBER") or "0")
    docs_only = os.getenv("DOCS_ONLY", "").lower() == "true"
    errors = gate_errors(event_name, results, pr_number, docs_only)
    if os.getenv("MENDELEY_REQUIRED", "").lower() == "true":
        mendeley_result = os.getenv("MENDELEY_RESULT", "")
        if mendeley_result != "success":
            errors.append(
                "mendeley-source-inspection must succeed for the issue-scoped acquisition PR; "
                f"got {mendeley_result!r}"
            )
    if errors:
        print("\n".join("ERROR: " + error for error in errors), file=sys.stderr)
        return 1
    print(
        f"PASS: aggregate gate satisfied for {event_name or 'unknown'} event "
        f"(docs_only={docs_only})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
