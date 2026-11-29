#!/usr/bin/env python3
"""Validate a human-authored task branch against the canonical repository policy."""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Sequence

BRANCH_PATTERN = re.compile(
    r"^(main|(feat|fix|test|docs|refactor|perf|ci|build|"
    r"chore|audit|quality)/issue-[0-9]+-[a-z0-9]+(-[a-z0-9]+)*)$"
)


def validate_branch_name(name: str) -> bool:
    """Return whether name is exactly main or a canonical issue-linked branch."""
    return isinstance(name, str) and BRANCH_PATTERN.fullmatch(name) is not None


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate a branch name against the canonical issue-linked policy."
    )
    parser.add_argument("branch_name", help="branch name to validate")
    args = parser.parse_args(argv)
    if validate_branch_name(args.branch_name):
        print(f"valid branch name: {args.branch_name}")
        return 0
    print(
        "invalid branch name: expected 'main' or "
        "'<type>/issue-<number>-<lowercase-kebab-slug>' "
        "(types: feat, fix, test, docs, refactor, perf, ci, build, chore, audit, quality)",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
