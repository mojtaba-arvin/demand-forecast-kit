# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Regression tests for commit author, committer, and co-author attribution."""

from __future__ import annotations

from scripts.check_commit_identity import (
    AUTO_LABEL,
    AUTOMATION,
    EMAIL,
    MAINTAINER,
    MARKER,
    NAME,
    validate,
)


def commit(
    author_name: str,
    author_email: str,
    author_login: str | None,
    author_type: str | None,
    *,
    committer_name: str | None = None,
    committer_email: str | None = None,
    committer_login: str | None = None,
    committer_type: str | None = None,
    message: str = "feat(identity): preserve attribution",
) -> dict:
    committer_name = committer_name if committer_name is not None else author_name
    committer_email = committer_email if committer_email is not None else author_email
    committer_login = committer_login if committer_login is not None else author_login
    committer_type = committer_type if committer_type is not None else author_type
    return {
        "sha": "a" * 40,
        "commit": {
            "author": {"name": author_name, "email": author_email},
            "committer": {"name": committer_name, "email": committer_email},
            "message": message,
        },
        "author": {"login": author_login, "type": author_type} if author_login else None,
        "committer": (
            {"login": committer_login, "type": committer_type} if committer_login else None
        ),
    }


def pr(body: str = "", *, automation: bool = False) -> dict:
    return {
        "body": body,
        "labels": [{"name": AUTO_LABEL}] if automation else [],
    }


def test_verified_maintainer_identity_is_accepted() -> None:
    assert validate(pr(MARKER), [commit(NAME, EMAIL, MAINTAINER, "User")]) == []


def test_external_human_authorship_is_preserved() -> None:
    external = commit("External Contributor", "person@example.org", "external-user", "User")
    assert validate(pr(), [external]) == []


def test_unlinked_external_human_identity_is_preserved() -> None:
    external = commit("Independent Contributor", "person@example.org", None, None)
    assert validate(pr(), [external]) == []


def test_maintainer_identity_cannot_be_claimed_by_another_account() -> None:
    forged = commit(NAME, EMAIL, "different-account", "User")
    assert any("does not resolve" in error for error in validate(pr(), [forged]))


def test_wrong_maintainer_name_is_rejected() -> None:
    forged = commit("Mojtaba", EMAIL, MAINTAINER, "User")
    assert any("must be" in error for error in validate(pr(), [forged]))


def test_ai_and_bot_authors_are_rejected() -> None:
    for name, email, login, account_type in (
        ("Copilot", "copilot@example.org", "copilot[bot]", "Bot"),
        ("Build Agent", "agent@example.org", "build-agent", "User"),
        ("GPT-4", "gpt@example.org", "model-runner", "User"),
        ("Release [bot]", "release@example.org", None, None),
    ):
        assert validate(pr(), [commit(name, email, login, account_type)])


def test_bot_committer_is_rejected_even_when_author_is_human() -> None:
    external = commit(
        "External Contributor",
        "person@example.org",
        "external-user",
        "User",
        committer_name="Dependabot",
        committer_email=AUTOMATION["dependabot[bot]"],
        committer_login="dependabot[bot]",
        committer_type="Bot",
    )
    assert any("committer rejected" in error for error in validate(pr(), [external]))


def test_bot_coauthor_trailers_are_rejected_but_human_coauthors_are_allowed() -> None:
    bot_trailer = commit(
        "External Contributor",
        "person@example.org",
        "external-user",
        "User",
        message=(
            "feat(identity): preserve attribution\n"
            "Co-authored-by: Copilot <copilot[bot]@users.noreply.github.com>"
        ),
    )
    human_trailer = commit(
        "External Contributor",
        "person@example.org",
        "external-user",
        "User",
        message=(
            "feat(identity): preserve attribution\n"
            "Co-authored-by: Another Human <other@example.org>"
        ),
    )
    assert any("Co-authored-by" in error for error in validate(pr(), [bot_trailer]))
    assert validate(pr(), [human_trailer]) == []


def test_genuine_github_actions_requires_label_and_originating_run_link() -> None:
    email = AUTOMATION["github-actions[bot]"]
    automation_commit = commit("github-actions[bot]", email, "github-actions[bot]", "Bot")
    evidence = (
        "https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/12345"
    )
    assert validate(pr(automation=True), [automation_commit])
    assert validate(pr(f"Run: {evidence}", automation=True), [automation_commit]) == []


def test_genuine_dependabot_requires_label_and_originating_pr_link() -> None:
    email = AUTOMATION["dependabot[bot]"]
    automation_commit = commit("dependabot[bot]", email, "dependabot[bot]", "Bot")
    evidence = "https://github.com/mojtaba-arvin/demand-forecast-kit/pull/124"
    assert validate(pr(f"PR: {evidence}", automation=True), [automation_commit]) == []


def test_automation_exception_does_not_allow_bot_coauthor_trailers() -> None:
    email = AUTOMATION["github-actions[bot]"]
    automation_commit = commit(
        "github-actions[bot]",
        email,
        "github-actions[bot]",
        "Bot",
        message=(
            "chore(release): update generated metadata\n"
            "Co-authored-by: Copilot <copilot[bot]@users.noreply.github.com>"
        ),
    )
    evidence = "https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/12345"
    assert any(
        "Co-authored-by" in error
        for error in validate(pr(f"Run: {evidence}", automation=True), [automation_commit])
    )


def test_ai_assistance_marker_requires_maintainer_authored_commit() -> None:
    external = commit("External Contributor", "person@example.org", "external-user", "User")
    assert any("maintainer-authored" in error for error in validate(pr(MARKER), [external]))


def test_empty_commit_list_fails_closed() -> None:
    assert validate(pr(), [])