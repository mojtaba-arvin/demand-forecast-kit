# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Failure-path tests for Restic repository verification gates."""

from __future__ import annotations

import os
import shutil
import sqlite3
import subprocess
from contextlib import closing
from pathlib import Path


def _executable(path: Path, source: str) -> None:
    path.write_text(source, encoding="utf-8")
    path.chmod(0o755)


def _restic_environment(tmp_path: Path, services: str) -> tuple[dict[str, str], str]:
    real_restic = shutil.which("restic")
    if real_restic is None:
        import pytest

        pytest.skip("Restic is not installed")
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    service_state = tmp_path / "services"
    service_state.write_text(services, encoding="utf-8")
    _executable(
        fake_bin / "docker",
        """#!/usr/bin/env bash
set -Eeuo pipefail
[[ "${1:-}" == compose ]] || exit 64
case "${2:-}" in
  ps) cat "$FAKE_DOCKER_STATE" ;;
  stop) : > "$FAKE_DOCKER_STATE" ;;
  up)
    [[ "${3:-}" == "-d" && "${4:-}" == "api" && "${5:-}" == "worker" ]] || exit 65
    printf 'api\nworker\n' > "$FAKE_DOCKER_STATE"
    ;;
  *) exit 64 ;;
esac
""",
    )
    _executable(
        fake_bin / "restic",
        """#!/usr/bin/env bash
set -Eeuo pipefail
if [[ "${1:-}" == check && "${FAKE_RESTIC_FAIL_CHECK:-0}" == 1 ]]; then
  exit 43
fi
exec "$REAL_RESTIC" "$@"
""",
    )
    password = tmp_path / "password"
    password.write_text("test-only-password", encoding="utf-8")
    password.chmod(0o600)
    env = os.environ.copy()
    env.update(
        {
            "PATH": f"{fake_bin}{os.pathsep}{os.environ['PATH']}",
            "FAKE_DOCKER_STATE": str(service_state),
            "REAL_RESTIC": real_restic,
            "RESTIC_REPOSITORY": str(tmp_path / "repository"),
            "RESTIC_PASSWORD_FILE": str(password),
        }
    )
    subprocess.run([real_restic, "init"], env=env, check=True, capture_output=True)
    return env, str(service_state)


def test_backup_verification_failure_is_not_reported_as_success(tmp_path: Path) -> None:
    project = Path(__file__).resolve().parents[1]
    deployment = tmp_path / "deployment"
    (deployment / "scripts").mkdir(parents=True)
    shutil.copy2(project / "scripts" / "backup-restic.sh", deployment / "scripts")
    (deployment / "state").mkdir()
    env, service_state = _restic_environment(tmp_path, "api\nworker\n")
    env["FAKE_RESTIC_FAIL_CHECK"] = "1"

    result = subprocess.run(
        ["bash", str(deployment / "scripts" / "backup-restic.sh")],
        cwd=deployment,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 43
    assert Path(service_state).read_text(encoding="utf-8") == "api\nworker\n"
    assert "backup completed" not in result.stdout.lower()


def test_restore_verification_failure_does_not_extract_or_replace_state(
    tmp_path: Path,
) -> None:
    project = Path(__file__).resolve().parents[1]
    deployment = tmp_path / "deployment"
    (deployment / "scripts").mkdir(parents=True)
    shutil.copy2(project / "scripts" / "restore-restic.sh", deployment / "scripts")
    state = deployment / "state"
    state.mkdir()
    database = state / "operations.sqlite"
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("CREATE TABLE marker (value INTEGER NOT NULL)")
        connection.execute("INSERT INTO marker VALUES (99)")
    (state / "keep.txt").write_text("current state", encoding="utf-8")

    env, _ = _restic_environment(tmp_path, "")
    archive_root = tmp_path / "snapshot"
    archive_root.mkdir()
    snapshot_db = archive_root / "operations.sqlite"
    with closing(sqlite3.connect(snapshot_db)) as connection, connection:
        connection.execute("CREATE TABLE marker (value INTEGER NOT NULL)")
        connection.execute("INSERT INTO marker VALUES (7)")
    archive = tmp_path / "demand-forecast-kit-state-test.tar.gz"
    subprocess.run(
        ["tar", "-czf", str(archive), "-C", str(archive_root), "."],
        check=True,
    )
    subprocess.run(
        [env["REAL_RESTIC"], "backup", str(archive), "--tag", "demand-forecast-kit"],
        env=env,
        check=True,
        capture_output=True,
    )
    env["FAKE_RESTIC_FAIL_CHECK"] = "1"

    result = subprocess.run(
        ["bash", str(deployment / "scripts" / "restore-restic.sh"), "--confirm"],
        cwd=deployment,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 43
    with closing(sqlite3.connect(database)) as connection:
        assert connection.execute("SELECT value FROM marker").fetchone() == (99,)
    assert (state / "keep.txt").read_text(encoding="utf-8") == "current state"
    assert not list(deployment.glob("state.pre-restore-*"))
