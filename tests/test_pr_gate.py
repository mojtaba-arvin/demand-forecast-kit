# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Tests for aggregate CI gate failure propagation."""

from __future__ import annotations

from scripts.check_pr_gate import gate_errors


def successful_pr_results() -> dict[str, str]:
    return {
        "branch-name": "success",
        "quality": "success",
        "packaging": "success",
        "restic-recovery": "success",
        "commit-messages": "success",
    }


def test_pull_request_gate_requires_every_job() -> None:
    assert gate_errors("pull_request", successful_pr_results()) == []


def test_pull_request_gate_rejects_failed_commit_message_check() -> None:
    results = successful_pr_results()
    results["commit-messages"] = "failure"

    errors = gate_errors("pull_request", results)
    assert any("commit-messages must succeed" in error for error in errors)


def test_pull_request_gate_rejects_skipped_required_job() -> None:
    results = successful_pr_results()
    results["quality"] = "skipped"

    assert any("quality must succeed" in error for error in gate_errors("pull_request", results))


def test_pull_request_gate_rejects_cancelled_branch_validation() -> None:
    results = successful_pr_results()
    results["branch-name"] = "cancelled"

    errors = gate_errors("pull_request", results)
    assert any("branch-name must succeed" in error for error in errors)


def test_push_gate_allows_pr_only_jobs_to_be_skipped() -> None:
    results = successful_pr_results()
    results["branch-name"] = "skipped"
    results["commit-messages"] = "skipped"

    assert gate_errors("push", results) == []


def test_every_always_required_job_must_succeed_on_push() -> None:
    results = successful_pr_results()
    results["packaging"] = "failure"

    assert any("packaging must succeed" in error for error in gate_errors("push", results))


def test_policy_bootstrap_pr_allows_validator_job_to_be_skipped() -> None:
    results = successful_pr_results()
    results["commit-messages"] = "skipped"

    assert gate_errors(
        "pull_request", results, "chore/issue-109-commit-message-policy"
    ) == []
