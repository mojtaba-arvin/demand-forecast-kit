"""Positive and negative tests for the canonical branch-name validator."""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

from scripts.validate_branch_name import validate_branch_name

ROOT = Path(__file__).resolve().parents[1]
VALIDATOR = ROOT / "scripts" / "validate_branch_name.py"
ALLOWED_TYPES = (
    "feat",
    "fix",
    "test",
    "docs",
    "refactor",
    "perf",
    "ci",
    "build",
    "chore",
    "audit",
    "quality",
)


class BranchNameTests(unittest.TestCase):
    def test_main_is_the_only_non_task_exception(self) -> None:
        self.assertTrue(validate_branch_name("main"))

    def test_every_allowed_type_accepts_issue_linked_kebab_slug(self) -> None:
        for branch_type in ALLOWED_TYPES:
            with self.subTest(branch_type=branch_type):
                self.assertTrue(validate_branch_name(f"{branch_type}/issue-123-add-branch-policy"))

    def test_rejects_missing_issue_marker_or_number(self) -> None:
        for name in (
            "feat/add-feature",
            "feat/issue-add-feature",
            "feat/issue-abc-add-feature",
            "feat/123-add-feature",
        ):
            with self.subTest(name=name):
                self.assertFalse(validate_branch_name(name))

    def test_rejects_missing_or_malformed_slug(self) -> None:
        for name in (
            "feat/issue-1",
            "feat/issue-1-",
            "feat/issue-1--slug",
            "feat/issue-1-slug-",
            "feat/issue-1--",
        ):
            with self.subTest(name=name):
                self.assertFalse(validate_branch_name(name))

    def test_rejects_unsupported_and_legacy_prefixes(self) -> None:
        for prefix in ("agent", "work", "integration", "release", "hotfix", "feature"):
            with self.subTest(prefix=prefix):
                self.assertFalse(validate_branch_name(f"{prefix}/issue-123-some-task"))

    def test_bot_generated_names_are_not_human_policy_exceptions(self) -> None:
        self.assertFalse(validate_branch_name("dependabot/pip/example-1.2.3"))
        self.assertFalse(validate_branch_name("renovate/issue-123-dependency-update"))

    def test_rejects_uppercase_underscores_whitespace_and_bad_separators(self) -> None:
        for name in (
            "Feat/issue-1-some-task",
            "feat/issue-1-Some-task",
            "feat/issue-1-some_task",
            "feat/issue-1-some task",
            " feat/issue-1-some-task",
            "feat/issue-1-some-task ",
            "feat//issue-1-some-task",
            "feat/issue-1-some--task",
            "feat/issue-1--some-task",
        ):
            with self.subTest(name=repr(name)):
                self.assertFalse(validate_branch_name(name))

    def test_rejects_extra_segments_and_newlines(self) -> None:
        for name in (
            "feat/issue-1-some-task/extra",
            "feat/issue-1-some-task\n",
            "main\n",
            "main/extra",
        ):
            with self.subTest(name=repr(name)):
                self.assertFalse(validate_branch_name(name))

    def test_rejects_non_string_values(self) -> None:
        self.assertFalse(validate_branch_name(None))  # type: ignore[arg-type]
        self.assertFalse(validate_branch_name(123))  # type: ignore[arg-type]

    def test_cli_valid_and_invalid_exit_codes(self) -> None:
        valid = subprocess.run(
            [sys.executable, str(VALIDATOR), "docs/issue-123-update-guide"],
            cwd=ROOT,
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(valid.returncode, 0)
        self.assertIn("valid branch name", valid.stdout)
        invalid = subprocess.run(
            [sys.executable, str(VALIDATOR), "work/old-style"],
            cwd=ROOT,
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(invalid.returncode, 1)
        self.assertIn("invalid branch name", invalid.stderr)

    def test_cli_help_exits_successfully(self) -> None:
        result = subprocess.run(
            [sys.executable, str(VALIDATOR), "--help"],
            cwd=ROOT,
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("Validate a branch name", result.stdout)


if __name__ == "__main__":
    unittest.main()
