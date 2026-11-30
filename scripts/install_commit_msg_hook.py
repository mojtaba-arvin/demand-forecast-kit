#!/usr/bin/env python3
"""Install the repository's advisory commit-msg hook without overwriting local hooks."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


def main() -> int:
    root = Path(
        subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
    )
    source = root / ".githooks" / "commit-msg"
    if not source.is_file():
        raise SystemExit(f"hook source not found: {source}")
    hook_path_text = subprocess.run(
        ["git", "rev-parse", "--git-path", "hooks/commit-msg"],
        check=True,
        capture_output=True,
        text=True,
        cwd=root,
    ).stdout.strip()
    hook_path = Path(hook_path_text)
    if not hook_path.is_absolute():
        hook_path = root / hook_path
    hook_path.parent.mkdir(parents=True, exist_ok=True)
    if hook_path.exists():
        if hook_path.read_bytes() == source.read_bytes():
            print(f"commit-msg hook already installed: {hook_path}")
            return 0
        raise SystemExit(
            f"refusing to overwrite existing hook: {hook_path}; "
            "combine it manually with .githooks/commit-msg"
        )
    shutil.copyfile(source, hook_path)
    hook_path.chmod(0o755)
    print(f"installed advisory commit-msg hook: {hook_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
