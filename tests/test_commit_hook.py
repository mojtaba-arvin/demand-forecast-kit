# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Exercise the advisory commit-msg hook in a disposable Git repository."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path


def test_installed_hook_rejects_invalid_and_accepts_valid_commit(tmp_path: Path) -> None:
    source_root = Path(__file__).resolve().parents[1]
    sandbox = tmp_path / "repository"
    sandbox.mkdir()
    (sandbox / ".githooks").mkdir()
    (sandbox / "scripts").mkdir()

    for relative in (
        ".githooks/commit-msg",
        "scripts/check_commit_message.py",
        "scripts/install_commit_msg_hook.py",
    ):
        shutil.copy2(source_root / relative, sandbox / relative)

    subprocess.run(["git", "init", "--quiet"], cwd=sandbox, check=True)
    env = os.environ.copy()
    subprocess.run(
        ["python", "scripts/install_commit_msg_hook.py"],
        cwd=sandbox,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    subprocess.run(["git", "config", "user.name", "Hook Test"], cwd=sandbox, check=True)
    subprocess.run(
        ["git", "config", "user.email", "hook-test@example.org"],
        cwd=sandbox,
        check=True,
    )
    (sandbox / "README.md").write_text("hook test\n", encoding="utf-8")

    invalid = subprocess.run(
        ["git", "add", "README.md"],
        cwd=sandbox,
        check=True,
        capture_output=True,
        text=True,
    )
    assert invalid.returncode == 0
    rejected = subprocess.run(
        ["git", "commit", "-m", "work in progress"],
        cwd=sandbox,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )
    assert rejected.returncode != 0
    assert "must use" in rejected.stderr

    accepted = subprocess.run(
        ["git", "commit", "-m", "feat(core): add baseline"],
        cwd=sandbox,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )
    assert accepted.returncode == 0, accepted.stderr
