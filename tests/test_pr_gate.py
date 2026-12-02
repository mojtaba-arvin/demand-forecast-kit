# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Tests for aggregate CI gate failure propagation."""

from __future__ import annotations

import pytest

from scripts.check_commit_message import validate_pull_request
from scripts.check_pr_gate import gate_errors, main


def successful_pr_results() -> dict[str, str]:
    return {
        "change-scope": "success",
        "branch-name": "success",
        "quality": "success",
        "packaging": "success",
        "restic-recovery": "success",
        "commit-messages": "success",
        "commit-identity": "success",
    }


def test_pull_request_gate_requires_every_job() -> None:
    assert gate_errors("pull_request", successful_pr_results()) == []


def test_pull_request_gate_rejects_failed_commit_message_check() -> None:
    results = successful_pr_results()
    results["commit-messages"] = "failure"

    errors = gate_errors("pull_request", results)
    assert any("commit-messages must succeed" in error for error in errors)


def test_pull_request_gate_rejects_failed_identity_check() -> None:
    results = successful_pr_results()
    results["commit-identity"] = "failure"

    errors = gate_errors("pull_request", results)
    assert any("commit-identity must succeed" in error for error in errors)


def test_pull_request_gate_rejects_skipped_identity_check() -> None:
    results = successful_pr_results()
    results["commit-identity"] = "skipped"

    errors = gate_errors("pull_request", results)
    assert any("commit-identity must succeed" in error for error in errors)


def test_pull_request_gate_rejects_skipped_required_job() -> None:
    results = successful_pr_results()
    results["quality"] = "skipped"

    assert any("quality must succeed" in error for error in gate_errors("pull_request", results))


def test_docs_only_pull_request_may_skip_heavy_jobs() -> None:
    results = successful_pr_results()
    results["quality"] = "skipped"
    results["packaging"] = "skipped"
    results["restic-recovery"] = "skipped"

    assert gate_errors("pull_request", results, docs_only=True) == []


def test_docs_only_pull_request_still_rejects_failed_heavy_job() -> None:
    results = successful_pr_results()
    results["quality"] = "skipped"
    results["packaging"] = "failure"
    results["restic-recovery"] = "skipped"

    errors = gate_errors("pull_request", results, docs_only=True)
    assert any("packaging must succeed or be intentionally skipped" in error for error in errors)


def test_docs_only_pull_request_still_requires_lightweight_checks() -> None:
    results = successful_pr_results()
    results["quality"] = "skipped"
    results["packaging"] = "skipped"
    results["restic-recovery"] = "skipped"
    results["branch-name"] = "skipped"

    errors = gate_errors("pull_request", results, docs_only=True)
    assert any("branch-name must succeed" in error for error in errors)


def test_pull_request_gate_requires_successful_change_scope() -> None:
    results = successful_pr_results()
    results["change-scope"] = "failure"

    errors = gate_errors("pull_request", results)
    assert any("change-scope must succeed" in error for error in errors)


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
    results["commit-identity"] = "skipped"

    assert gate_errors("pull_request", results, 110) == []


@pytest.mark.parametrize(
    ("pr", "commits"),
    [
        (
            {"title": "Add endpoint", "body": ""},
            [{"sha": "a" * 40, "commit": {"message": "feat(api): add endpoint"}}],
        ),
        (
            {"title": "feat(api): add endpoint", "body": ""},
            [
                {"sha": "a" * 40, "commit": {"message": "feat(api): add endpoint"}},
                {"sha": "b" * 40, "commit": {"message": "WIP"}},
            ],
        ),
    ],
)
def test_invalid_title_or_non_head_commit_fails_aggregate_gate(pr: dict, commits: list) -> None:
    assert validate_pull_request(pr, commits)
    results = successful_pr_results()
    results["commit-messages"] = "failure"

    assert any(
        "commit-messages must succeed" in error
        for error in gate_errors("pull_request", results, 111)
    )


def test_valid_title_and_all_commits_pass_aggregate_gate() -> None:
    pr = {"title": "feat(api): add endpoint", "body": ""}
    commits = [{"sha": "a" * 40, "commit": {"message": "feat(api): add endpoint"}}]

    assert validate_pull_request(pr, commits) == []
    assert gate_errors("pull_request", successful_pr_results(), 111) == []


@pytest.mark.parametrize("pr_number", ["", None])
def test_push_gate_handles_empty_pr_number_environment(monkeypatch, pr_number) -> None:
    monkeypatch.setenv("EVENT_NAME", "push")
    if pr_number is None:
        monkeypatch.delenv("PR_NUMBER", raising=False)
    else:
        monkeypatch.setenv("PR_NUMBER", pr_number)
    monkeypatch.setenv("CHANGE_SCOPE_RESULT", "success")
    monkeypatch.setenv("BRANCH_NAME_RESULT", "skipped")
    monkeypatch.setenv("QUALITY_RESULT", "success")
    monkeypatch.setenv("PACKAGING_RESULT", "success")
    monkeypatch.setenv("RESTIC_RESULT", "success")
    monkeypatch.setenv("COMMIT_MESSAGES_RESULT", "skipped")

    assert main() == 0



def test_mendeley_acquisition_pr_requires_successful_source_inspection(monkeypatch) -> None:
    monkeypatch.setenv("EVENT_NAME", "pull_request")
    monkeypatch.setenv("PR_NUMBER", "200")
    monkeypatch.setenv("CHANGE_SCOPE_RESULT", "success")
    monkeypatch.setenv("BRANCH_NAME_RESULT", "success")
    monkeypatch.setenv("QUALITY_RESULT", "success")
    monkeypatch.setenv("PACKAGING_RESULT", "success")
    monkeypatch.setenv("RESTIC_RESULT", "success")
    monkeypatch.setenv("COMMIT_MESSAGES_RESULT", "success")
    monkeypatch.setenv("IDENTITY_RESULT", "success")
    monkeypatch.setenv("MENDELEY_REQUIRED", "true")
    monkeypatch.setenv("MENDELEY_RESULT", "failure")

    assert main() == 1
