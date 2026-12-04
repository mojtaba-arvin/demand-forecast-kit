#!/usr/bin/env python3
"""Validate commit subjects and every commit in a GitHub pull request."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

ALLOWED_TYPES = {
    "feat",
    "fix",
    "docs",
    "refactor",
    "test",
    "build",
    "ci",
    "chore",
    "perf",
    "style",
    "bench",
    "eval",
    "revert",
}
MAX_SUBJECT_LENGTH = 100
HEADER = re.compile(
    r"^(?P<type>[a-z][a-z0-9-]*)(?:\((?P<scope>[a-z0-9]+(?:-[a-z0-9]+)*)\))?"
    r"(?P<breaking>!)?: (?P<summary>\S.*)$"
)
MERGE_SUBJECT = re.compile(
    r"^Merge pull request #[0-9]+ from [A-Za-z0-9_.-]+/"
    r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*$"
)
MAIN_SYNC_SUBJECT = re.compile(r"^Merge main into [a-z0-9][a-z0-9._/-]*$")
MERGE_BRANCH_MAIN_SYNC_SUBJECT = re.compile(
    r"^Merge branch 'main' into (?P<branch>[a-z0-9][a-z0-9._/-]*)$"
)
GITHUB_SYNC_SUBJECT = re.compile(r"^Merge (?P<head>[0-9a-f]{40}) into (?P<base>[0-9a-f]{40})$")
BREAKING_FOOTER = "BREAKING CHANGE:"
API_ROOT = "https://api.github.com"


def validate_message(
    message: str,
    *,
    allow_merge: bool = False,
    allow_github_sync: bool = False,
    allow_branch_main_sync: bool = False,
) -> list[str]:
    """Return deterministic policy violations for a complete Git commit message."""
    if not isinstance(message, str) or not message.strip():
        return ["message is empty"]
    lines = message.splitlines()
    subject = lines[0]
    if subject != subject.strip():
        return ["subject has leading or trailing whitespace"]
    if allow_merge and (
        MERGE_SUBJECT.fullmatch(subject)
        or MAIN_SYNC_SUBJECT.fullmatch(subject)
        or (
            allow_branch_main_sync
            and MERGE_BRANCH_MAIN_SYNC_SUBJECT.fullmatch(subject)
        )
        or (allow_github_sync and GITHUB_SYNC_SUBJECT.fullmatch(subject))
    ):
        return []
    if len(subject) > MAX_SUBJECT_LENGTH:
        return [f"subject exceeds {MAX_SUBJECT_LENGTH} characters ({len(subject)})"]
    match = HEADER.fullmatch(subject)
    if match is None:
        return ["subject must use '<type>(<optional-scope>)!: <lowercase summary>'"]
    if match.group("type") not in ALLOWED_TYPES:
        return [f"unsupported commit type: {match.group('type')}"]
    summary = match.group("summary")
    if not (summary[0].islower() or summary[0].isdigit()):
        return ["summary must start with a lowercase letter or digit"]
    if summary.endswith("."):
        return ["summary must not end with a period"]

    footer_lines = [line for line in lines[1:] if line.startswith(BREAKING_FOOTER)]
    breaking_marker = match.group("breaking") == "!"
    if breaking_marker and len(footer_lines) != 1:
        return ["breaking '!' marker requires exactly one BREAKING CHANGE: footer"]
    if footer_lines and not breaking_marker:
        return ["BREAKING CHANGE: footer requires a '!' header marker"]
    if any(not line[len(BREAKING_FOOTER) :].strip() for line in footer_lines):
        return ["BREAKING CHANGE: footer must contain a non-empty explanation"]
    return []


def validate_pull_request(pr: dict[str, Any], commits: list[dict[str, Any]]) -> list[str]:
    """Validate the PR title and every commit, not only the head commit."""
    title = pr.get("title")
    if not isinstance(title, str):
        return ["pull request title is missing or malformed"]
    body = pr.get("body") or ""
    if not isinstance(body, str):
        return ["pull request body is malformed"]
    errors = [f"PR title: {error}" for error in validate_message(f"{title}\n\n{body}")]
    if not commits:
        errors.append("PR commit list is empty; refusing to pass")
    seen: set[str] = set()
    for index, item in enumerate(commits, start=1):
        if not isinstance(item, dict):
            errors.append(f"commit #{index}: malformed commit record")
            continue
        sha = item.get("sha")
        commit = item.get("commit")
        message = commit.get("message") if isinstance(commit, dict) else None
        if not isinstance(sha, str) or not isinstance(message, str):
            errors.append(f"commit #{index}: missing SHA or full commit message")
            continue
        if sha in seen:
            errors.append(f"commit #{index}: duplicate SHA {sha}")
            continue
        seen.add(sha)
        parents = item.get("parents")
        sync_match = GITHUB_SYNC_SUBJECT.fullmatch(message.splitlines()[0])
        parent_shas = (
            {
                parent.get("sha")
                for parent in parents
                if isinstance(parent, dict) and isinstance(parent.get("sha"), str)
            }
            if isinstance(parents, list)
            else set()
        )
        allow_github_sync = (
            sync_match is not None
            and isinstance(parents, list)
            and len(parents) == 2
            and len(parent_shas) == 2
            and parent_shas == {sync_match.group("head"), sync_match.group("base")}
        )
        branch_sync_match = MERGE_BRANCH_MAIN_SYNC_SUBJECT.fullmatch(
            message.splitlines()[0]
        )
        head = pr.get("head")
        head_ref = head.get("ref") if isinstance(head, dict) else None
        allow_branch_main_sync = (
            branch_sync_match is not None
            and isinstance(head_ref, str)
            and branch_sync_match.group("branch") == head_ref
            and isinstance(parents, list)
            and len(parents) == 2
            and len(parent_shas) == 2
        )
        errors.extend(
            f"commit {sha[:12]}: {error}"
            for error in validate_message(
                message,
                allow_merge=True,
                allow_github_sync=allow_github_sync,
                allow_branch_main_sync=allow_branch_main_sync,
            )
        )
    return errors


def get_json(url: str, token: str) -> Any:
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": "Bearer " + token,
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "demand-forecast-commit-message-policy",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def fetch_all_pr_commits(
    repository: str,
    pr_number: int,
    token: str,
    fetch: Callable[[str, str], Any] = get_json,
) -> list[dict[str, Any]]:
    """Fetch all PR commits; malformed responses or incomplete pages fail closed."""
    commits: list[dict[str, Any]] = []
    seen: set[str] = set()
    page = 1
    while True:
        query = urllib.parse.urlencode({"per_page": 100, "page": page})
        url = f"{API_ROOT}/repos/{repository}/pulls/{pr_number}/commits?{query}"
        batch = fetch(url, token)
        if not isinstance(batch, list):
            raise RuntimeError(f"GitHub API page {page} did not return a commit list")
        if page == 1 and not batch:
            raise RuntimeError("GitHub API returned an empty PR commit list")
        for item in batch:
            if not isinstance(item, dict):
                raise RuntimeError(f"GitHub API page {page} contains a malformed commit")
            sha = item.get("sha")
            commit = item.get("commit")
            if not isinstance(sha, str) or not isinstance(commit, dict):
                raise RuntimeError(f"GitHub API page {page} omitted commit identity")
            if not isinstance(commit.get("message"), str):
                raise RuntimeError(f"GitHub API page {page} omitted a commit message")
            if sha in seen:
                raise RuntimeError(f"GitHub API pagination repeated commit {sha}")
            seen.add(sha)
            commits.append(item)
        if len(batch) < 100:
            return commits
        page += 1


def audit_pull_request(repository: str, pr_number: int, token: str) -> list[str]:
    pr_url = f"{API_ROOT}/repos/{repository}/pulls/{pr_number}"
    pr = get_json(pr_url, token)
    if not isinstance(pr, dict):
        raise RuntimeError("GitHub API returned malformed pull request metadata")
    commits = fetch_all_pr_commits(repository, pr_number, token)
    return validate_pull_request(pr, commits)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--message-file", type=Path)
    parser.add_argument("--repository", default=os.getenv("GITHUB_REPOSITORY"))
    parser.add_argument("--pr-number", type=int, default=int(os.getenv("PR_NUMBER", "0")))
    parser.add_argument("--token", default=os.getenv("GITHUB_TOKEN"))
    args = parser.parse_args()

    if args.message_file:
        errors = validate_message(args.message_file.read_text(encoding="utf-8"))
        if errors:
            print("\n".join("ERROR: " + error for error in errors), file=sys.stderr)
            return 1
        print("PASS: commit message satisfies policy")
        return 0

    if not (args.repository and args.pr_number > 0 and args.token):
        parser.error("--repository, --pr-number and --token are required for PR validation")
    errors = audit_pull_request(args.repository, args.pr_number, args.token)
    if errors:
        print("\n".join("ERROR: " + error for error in errors), file=sys.stderr)
        return 1
    print(f"PASS: PR title and all commits satisfy policy ({args.repository}#{args.pr_number})")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except urllib.error.HTTPError as error:
        print(f"ERROR: GitHub API HTTP {error.code}: {error.reason}", file=sys.stderr)
        raise SystemExit(2) from error
    except (urllib.error.URLError, TimeoutError, ValueError, RuntimeError) as error:
        print(f"ERROR: commit-message audit incomplete: {error}", file=sys.stderr)
        raise SystemExit(2) from error
