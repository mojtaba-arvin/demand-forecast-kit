# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Tests for commit-message policy and fail-closed GitHub pagination."""

from __future__ import annotations

from urllib.parse import parse_qs, urlparse

import pytest

from scripts.check_commit_message import (
    fetch_all_pr_commits,
    validate_message,
    validate_pull_request,
)


@pytest.mark.parametrize(
    "subject",
    [
        "feat(api): add forecast endpoint",
        "fix: preserve retry deadline",
        "docs(governance): document merge contract",
        "style(test): format regression fixtures",
        "bench: record reproducible baseline",
        "eval: add leakage-safe evaluation",
        "revert(api): restore stable response field",
        "feat(api)!: remove legacy response field",
    ],
)
def test_valid_subjects(subject: str) -> None:
    message = subject
    if "!" in subject:
        message += "\n\nBREAKING CHANGE: clients must use the replacement field"
    assert validate_message(message) == []


@pytest.mark.parametrize(
    ("subject", "expected"),
    [
        ("", "empty"),
        ("Feat(api): add forecast endpoint", "subject must use"),
        ("feature(api): add forecast endpoint", "unsupported commit type"),
        ("feat(API): add forecast endpoint", "subject must use"),
        ("feat(api): Add forecast endpoint", "lowercase"),
        ("feat(api): add forecast endpoint.", "period"),
        ("feat(api): " + "x" * 90, "exceeds 100"),
        ("feat(api)!: remove legacy response field", "requires exactly one"),
        (
            "feat(api): remove legacy response field\n\nBREAKING CHANGE: incompatible",
            "requires a '!'",
        ),
        ("feat(api)!: remove legacy response field\n\nBREAKING CHANGE:", "non-empty"),
    ],
)
def test_invalid_subjects_are_rejected(subject: str, expected: str) -> None:
    assert any(expected in error for error in validate_message(subject))


def test_merge_commit_subject_has_a_narrow_exception() -> None:
    subject = "Merge pull request #103 from mojtaba-arvin/ci/optimize-execution"
    assert validate_message(subject)
    assert validate_message(subject, allow_merge=True) == []


def test_main_sync_merge_commit_subject_has_a_narrow_exception() -> None:
    subject = "Merge main into perf/issue-31-within-run-variance-clean"
    assert validate_message(subject)
    assert validate_message(subject, allow_merge=True) == []


def test_github_generated_sync_subject_requires_parent_validation_context() -> None:
    subject = f"Merge {'a' * 40} into {'b' * 40}"
    assert validate_message(subject, allow_merge=True)
    assert validate_message(subject, allow_merge=True, allow_github_sync=True) == []


def test_pr_accepts_github_generated_sync_commit_only_when_subject_matches_both_parents() -> None:
    head_sha = "a" * 40
    base_sha = "b" * 40
    pr = {"title": "ci(governance): allow verified github sync commits", "body": ""}
    commit = {
        "sha": "c" * 40,
        "commit": {"message": f"Merge {head_sha} into {base_sha}"},
        "parents": [{"sha": base_sha}, {"sha": head_sha}],
    }
    assert validate_pull_request(pr, [commit]) == []


@pytest.mark.parametrize(
    "parents",
    [
        [{"sha": "b" * 40}, {"sha": "d" * 40}],
        [{"sha": "b" * 40}],
        [{"sha": "b" * 40}, {"sha": "a" * 40}, {"sha": "d" * 40}],
    ],
)
def test_pr_rejects_github_sync_subject_for_invalid_parents(parents: list[dict]) -> None:
    head_sha = "a" * 40
    base_sha = "b" * 40
    pr = {"title": "ci(governance): allow verified github sync commits", "body": ""}
    commit = {
        "sha": "c" * 40,
        "commit": {"message": f"Merge {head_sha} into {base_sha}"},
        "parents": parents,
    }
    errors = validate_pull_request(pr, [commit])
    assert any("commit cccccccccccc" in error for error in errors)


@pytest.mark.parametrize(
    "subject",
    [
        "Merge main into",
        "Merge main into feature branch",
        "Merge origin/main into feature-branch",
        "merge main into feature-branch",
    ],
)
def test_malformed_main_sync_merge_subject_is_rejected(subject: str) -> None:
    assert validate_message(subject, allow_merge=True)


def test_pr_title_and_every_commit_are_checked() -> None:
    pr = {"title": "feat(api): add endpoint", "body": ""}
    commits = [
        {
            "sha": "a" * 40,
            "commit": {"message": "fix(api): correct response validation"},
        },
        {
            "sha": "b" * 40,
            "commit": {"message": "WIP"},
        },
    ]

    errors = validate_pull_request(pr, commits)

    assert any("PR title" in error for error in errors) is False
    assert any("commit bbbbbbbbbbbb" in error for error in errors)


def test_invalid_pr_title_fails_even_when_all_commits_are_valid() -> None:
    pr = {"title": "Add endpoint", "body": ""}
    commits = [{"sha": "a" * 40, "commit": {"message": "feat(api): add endpoint"}}]

    errors = validate_pull_request(pr, commits)

    assert any("PR title" in error for error in errors)


def test_breaking_pr_title_can_use_pr_body_footer() -> None:
    pr = {
        "title": "feat(api)!: remove legacy response field",
        "body": "BREAKING CHANGE: clients must use the replacement field",
    }
    commits = [{"sha": "a" * 40, "commit": {"message": "feat(api): add endpoint"}}]

    assert validate_pull_request(pr, commits) == []


def test_empty_or_malformed_commit_list_fails_closed() -> None:
    assert any(
        "empty" in error
        for error in validate_pull_request({"title": "feat(api): add endpoint"}, [])
    )
    assert any(
        "malformed" in error
        for error in validate_pull_request({"title": "feat(api): add endpoint"}, ["not-a-commit"])
    )


def _commit(index: int) -> dict:
    sha = f"{index:040x}"
    return {"sha": sha, "commit": {"message": "test(api): verify pagination"}}


def test_pagination_reads_all_pages_until_terminal_page() -> None:
    requested_pages: list[int] = []

    def fake_fetch(url: str, token: str) -> list[dict]:
        assert token == "read-only-token"
        page = int(parse_qs(urlparse(url).query)["page"][0])
        requested_pages.append(page)
        if page == 1:
            return [_commit(index) for index in range(100)]
        return [_commit(100)]

    commits = fetch_all_pr_commits("owner/repo", 123, "read-only-token", fake_fetch)

    assert len(commits) == 101
    assert requested_pages == [1, 2]


def test_exact_page_multiple_fetches_empty_terminal_page() -> None:
    requested_pages: list[int] = []

    def fake_fetch(url: str, token: str) -> list[dict]:
        page = int(parse_qs(urlparse(url).query)["page"][0])
        requested_pages.append(page)
        return [_commit(index) for index in range(100)] if page == 1 else []

    commits = fetch_all_pr_commits("owner/repo", 123, "token", fake_fetch)

    assert len(commits) == 100
    assert requested_pages == [1, 2]


def test_malformed_later_page_fails_closed() -> None:
    def fake_fetch(url: str, token: str) -> object:
        page = int(parse_qs(urlparse(url).query)["page"][0])
        if page == 1:
            return [_commit(index) for index in range(100)]
        return {"message": "rate limited"}

    with pytest.raises(RuntimeError, match="did not return a commit list"):
        fetch_all_pr_commits("owner/repo", 123, "token", fake_fetch)


def test_duplicate_commit_page_fails_closed() -> None:
    def fake_fetch(url: str, token: str) -> list[dict]:
        return [_commit(index) for index in range(100)]

    with pytest.raises(RuntimeError, match="repeated commit"):
        fetch_all_pr_commits("owner/repo", 123, "token", fake_fetch)


def test_git_main_sync_merge_subject_has_narrow_exception() -> None:
    branch = (
        "feat/issue-212-periodic-review-safety-stock-"
        "supplier-constraints"
    )
    subject = f"Merge branch 'main' into {branch}"
    assert validate_message(subject, allow_merge=True)
    assert (
        validate_message(
            subject, allow_merge=True, allow_branch_main_sync=True
        )
        == []
    )


def test_pr_accepts_git_main_sync_only_for_matching_head_and_two_parents() -> None:
    branch = "feat/issue-212-periodic-review-safety-stock-supplier-constraints"
    subject = f"Merge branch 'main' into {branch}"
    pr = {
        "title": "feat(policy): add periodic review and supplier constraints",
        "body": "",
        "head": {"ref": branch},
    }
    commit = {
        "sha": "c" * 40,
        "commit": {"message": subject},
        "parents": [{"sha": "a" * 40}, {"sha": "b" * 40}],
    }
    assert validate_pull_request(pr, [commit]) == []

    commit["parents"] = [{"sha": "a" * 40}]
    assert any(
        "commit cccccccccccc" in error
        for error in validate_pull_request(pr, [commit])
    )

    commit["parents"] = [{"sha": "a" * 40}, {"sha": "b" * 40}]
    commit["commit"] = {"message": f"Merge branch 'main' into {branch}-other"}
    assert any(
        "commit cccccccccccc" in error
        for error in validate_pull_request(pr, [commit])
    )

