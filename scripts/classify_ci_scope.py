#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Classify pull-request changes conservatively for CI job selection."""

from __future__ import annotations

import argparse
import subprocess
from collections.abc import Iterable
from pathlib import PurePosixPath

DOC_SUFFIXES = frozenset({".md", ".rst", ".txt"})
ROOT_DOCUMENT_STEMS = frozenset(
    {"readme", "changelog", "contributing", "code_of_conduct", "security"}
)


def is_documentation_path(path: str) -> bool:
    """Return whether a path is documentation-only by strict allowlist."""
    normalized = path.replace("\\", "/")
    candidate = PurePosixPath(normalized)
    if candidate.suffix.lower() not in DOC_SUFFIXES:
        return False
    if len(candidate.parts) > 1 and candidate.parts[0] == "docs":
        return True
    return len(candidate.parts) == 1 and candidate.stem.lower() in ROOT_DOCUMENT_STEMS


def is_docs_only(paths: Iterable[str]) -> bool:
    """Return true only for a non-empty set containing exclusively docs paths."""
    changed = [path for path in paths if path]
    return bool(changed) and all(is_documentation_path(path) for path in changed)


def changed_paths(base_ref: str, head_sha: str) -> list[str]:
    """Fetch the target branch and return every changed path, with renames expanded."""
    if not base_ref or not head_sha:
        raise ValueError("base_ref and head_sha are required")
    remote_ref = f"refs/remotes/origin/{base_ref}"
    subprocess.run(
        [
            "git",
            "fetch",
            "--no-tags",
            "origin",
            f"+refs/heads/{base_ref}:{remote_ref}",
        ],
        check=True,
    )
    result = subprocess.run(
        [
            "git",
            "diff",
            "--name-only",
            "--no-renames",
            "-z",
            f"{remote_ref}...{head_sha}",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return [path for path in result.stdout.split("\\0") if path]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-ref", required=True)
    parser.add_argument("--head-sha", required=True)
    args = parser.parse_args()
    paths = changed_paths(args.base_ref, args.head_sha)
    print(f"docs_only={'true' if is_docs_only(paths) else 'false'}")
    print(f"changed_path_count={len(paths)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
