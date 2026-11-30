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


def test_installer_preserves_an_existing_custom_hook(tmp_path: Path) -> None:
    source_root = Path(__file__).resolve().parents[1]
    sandbox = tmp_path / "repository-with-hook"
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
    hook_dir = Path(
        subprocess.run(
            ["git", "rev-parse", "--git-path", "hooks"],
            cwd=sandbox,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
    )
    if not hook_dir.is_absolute():
        hook_dir = sandbox / hook_dir
    hook_dir.mkdir(parents=True, exist_ok=True)
    hook = hook_dir / "commit-msg"
    original = "#!/bin/sh\necho custom-hook\n"
    hook.write_text(original, encoding="utf-8")
    hook.chmod(0o755)

    result = subprocess.run(
        ["python", "scripts/install_commit_msg_hook.py"],
        cwd=sandbox,
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode != 0
    assert "refusing to overwrite existing hook" in result.stderr
    assert hook.read_text(encoding="utf-8") == original
