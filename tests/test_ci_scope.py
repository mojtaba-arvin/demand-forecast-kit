# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Tests for conservative documentation-only CI classification."""

from __future__ import annotations

import pytest

from scripts.classify_ci_scope import is_docs_only, is_documentation_path


@pytest.mark.parametrize(
    "path",
    [
        "docs/roadmap.md",
        "docs/operations/backup.rst",
        "docs/reference/schema.rst",
        "CHANGELOG.md",
        "CONTRIBUTING.md",
    ],
)
def test_documentation_allowlist(path: str) -> None:
    assert is_documentation_path(path)


@pytest.mark.parametrize(
    "path",
    [
        "src/demand_forecast_kit/forecast.py",
        "tests/test_forecast.py",
        ".github/workflows/ci.yml",
        "docs/benchmark_runner.py",
        "docs/data.csv",
        "pyproject.toml",
        "LICENSE",
        "README.py",
        "README.md",
        "docs/reference/schema.txt",
    ],
)
def test_non_documentation_paths_require_full_validation(path: str) -> None:
    assert not is_documentation_path(path)


def test_non_empty_docs_only_change_skips_heavy_jobs() -> None:
    assert is_docs_only(["docs/roadmap.md", "CHANGELOG.md"])


def test_mixed_docs_and_code_change_requires_full_validation() -> None:
    assert not is_docs_only(["docs/roadmap.md", "src/demand_forecast_kit/forecast.py"])


def test_empty_change_set_does_not_skip_heavy_jobs() -> None:
    assert not is_docs_only([])


def test_path_separators_are_normalized() -> None:
    assert is_documentation_path(r"docs\roadmap.md")
