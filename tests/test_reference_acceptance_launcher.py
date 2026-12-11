# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT

from __future__ import annotations

import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAUNCHER = ROOT / "scripts" / "physical-acceptance" / "run-reference-acceptance.sh"
DIGEST = "sha256:" + "a" * 64
IMAGE_REF = f"ghcr.io/mojtaba-arvin/demand-forecast-kit-reference-runner@{DIGEST}"


def _mock_docker(tmp_path: Path) -> tuple[Path, Path]:
    bindir = tmp_path / "bin"
    bindir.mkdir()
    log = tmp_path / "docker.log"
    docker = bindir / "docker"
    docker.write_text(
        """#!/bin/sh
printf '%s\\n' "$*" >> "$DOCKER_LOG"
case "$1" in
  info)
    case "$*" in
      *--format*) printf 'mock-daemon-info\\n' ;;
    esac
    exit 0
    ;;
  version) printf '27.5.1/27.5.1\\n'; exit 0 ;;
  login)
    printf 'DOCKER_CONFIG=%s\\n' "$DOCKER_CONFIG" >> "$DOCKER_LOG"
    cat >/dev/null
    exit "${MOCK_LOGIN_EXIT:-0}"
    ;;
  pull)
    attempts="$(grep -c '^pull ' "$DOCKER_LOG")"
    if [ "$attempts" -le "${MOCK_PULL_FAIL_COUNT:-0}" ]; then
      printf '%s\\n' "${MOCK_PULL_MESSAGE:-simulated unexpected EOF}" >&2
      exit "${MOCK_PULL_EXIT:-24}"
    fi
    printf 'mock pull complete\\n'
    exit 0
    ;;
  logout) exit 0 ;;
  run) exit "${MOCK_RUN_EXIT:-0}" ;;
  *) exit 91 ;;
esac
""",
        encoding="utf-8",
    )
    docker.chmod(0o755)
    curl = bindir / "curl"
    curl.write_text(
        """#!/bin/sh
printf '%s\\n' 'http_status=401 dns=0.001s connect=0.002s tls=0.010s total=0.011s'
exit 0
""",
        encoding="utf-8",
    )
    curl.chmod(0o755)
    return bindir, log


def _run_launcher(
    tmp_path: Path,
    image_ref: str = IMAGE_REF,
    run_exit: int = 0,
    login_exit: int = 0,
    pull_exit: int = 24,
    pull_fail_count: int = 0,
    pull_message: str = "simulated unexpected EOF",
) -> subprocess.CompletedProcess[str]:
    bindir, log = _mock_docker(tmp_path)
    env = os.environ.copy()
    env.update(
        {
            "PATH": f"{bindir}:{env['PATH']}",
            "DOCKER_LOG": str(log),
            "GHCR_TOKEN": "ghcr-secret-not-for-argv",
            "GH_TOKEN": "upload-secret-not-for-argv",
            "MOCK_RUN_EXIT": str(run_exit),
            "MOCK_LOGIN_EXIT": str(login_exit),
            "MOCK_PULL_EXIT": str(pull_exit),
            "MOCK_PULL_FAIL_COUNT": str(pull_fail_count),
            "MOCK_PULL_MESSAGE": pull_message,
        }
    )
    return subprocess.run(
        ["bash", str(LAUNCHER), image_ref],
        cwd=tmp_path,
        env=env,
        text=True,
        capture_output=True,
        check=False,
        timeout=30,
    )


def test_launcher_accepts_only_immutable_digest_and_propagates_success(tmp_path: Path) -> None:
    result = _run_launcher(tmp_path)
    assert result.returncode == 0, result.stderr
    log = (tmp_path / "docker.log").read_text(encoding="utf-8")
    assert f"pull --platform linux/amd64 {IMAGE_REF}" in log
    assert f"--env IMAGE_REF={IMAGE_REF}" in log
    assert "run --rm --init --platform linux/amd64" in log
    assert "PULL_START stage=image-pull attempt=1/3" in result.stdout
    assert "PULL_SUCCESS attempt=1" in result.stdout
    assert "GHCR endpoint probe: http_status=401" in result.stdout
    assert "BLOB_PROBE_" in result.stdout
    assert "--user" in log
    assert "--read-only" in log
    assert "--cap-drop ALL" in log
    assert "--security-opt no-new-privileges" in log
    assert "/work/evidence" in log
    assert "GH_TOKEN" in log
    assert "ghcr-secret-not-for-argv" not in log
    assert "upload-secret-not-for-argv" not in log
    assert "ghcr-secret-not-for-argv" not in result.stdout + result.stderr
    assert "upload-secret-not-for-argv" not in result.stdout + result.stderr
    config_line = next(line for line in log.splitlines() if line.startswith("DOCKER_CONFIG="))
    assert not Path(config_line.split("=", 1)[1]).exists()
    assert "logout ghcr.io" in log


def test_launcher_rejects_mutable_tag_before_docker_operations(tmp_path: Path) -> None:
    mutable_ref = "ghcr.io/mojtaba-arvin/demand-forecast-kit-reference-runner:latest"
    result = _run_launcher(tmp_path, mutable_ref)
    assert result.returncode == 2
    assert "mutable tags are rejected" in result.stderr
    assert not (tmp_path / "docker.log").exists()


def test_launcher_returns_container_failure_and_logs_out(tmp_path: Path) -> None:
    result = _run_launcher(tmp_path, run_exit=17)
    assert result.returncode == 17
    log = (tmp_path / "docker.log").read_text(encoding="utf-8")
    assert "logout ghcr.io" in log
    assert "exit 17" in result.stdout
    config_line = next(line for line in log.splitlines() if line.startswith("DOCKER_CONFIG="))
    assert not Path(config_line.split("=", 1)[1]).exists()


def test_launcher_requires_both_credentials_in_noninteractive_mode(tmp_path: Path) -> None:
    bindir, log = _mock_docker(tmp_path)
    env = os.environ.copy()
    env.update(
        {
            "PATH": f"{bindir}:{env['PATH']}",
            "DOCKER_LOG": str(log),
            "GH_TOKEN": "upload-token",
        }
    )
    env.pop("GHCR_TOKEN", None)
    result = subprocess.run(
        ["bash", str(LAUNCHER), IMAGE_REF],
        cwd=tmp_path,
        env=env,
        text=True,
        capture_output=True,
        check=False,
        timeout=30,
    )
    assert result.returncode == 2
    assert "Non-interactive mode requires" in result.stderr


def test_launcher_stops_on_login_failure_and_cleans_credentials(tmp_path: Path) -> None:
    result = _run_launcher(tmp_path, login_exit=23)
    assert result.returncode == 23
    log = (tmp_path / "docker.log").read_text(encoding="utf-8")
    assert "login ghcr.io" in log
    assert "pull --platform" not in log
    assert "logout ghcr.io" in log
    config_line = next(line for line in log.splitlines() if line.startswith("DOCKER_CONFIG="))
    assert not Path(config_line.split("=", 1)[1]).exists()


def test_launcher_retries_transient_pull_failure_then_runs_image(tmp_path: Path) -> None:
    result = _run_launcher(tmp_path, pull_exit=24, pull_fail_count=1)
    assert result.returncode == 0, result.stderr
    log = (tmp_path / "docker.log").read_text(encoding="utf-8")
    assert log.count("pull --platform") == 2
    assert "run --rm --init" in log


def test_launcher_stops_after_three_pull_failures_and_cleans_credentials(tmp_path: Path) -> None:
    result = _run_launcher(tmp_path, pull_exit=24, pull_fail_count=3)
    assert result.returncode == 24
    log = (tmp_path / "docker.log").read_text(encoding="utf-8")
    assert log.count("pull --platform") == 3
    assert "run --rm" not in log
    assert "PULL_EXHAUSTED stage=image-pull attempts=3 last_exit_code=24" in result.stdout
    assert "PULL_DIAGNOSIS=interrupted_transfer" in result.stdout
    assert "No container was started" in result.stdout
    diagnostic_dir = tmp_path / "demand-forecast-evidence" / "launcher-diagnostics"
    first_pull_log = (diagnostic_dir / "pull-attempt-1.log").read_text(encoding="utf-8")
    assert first_pull_log.strip() == "simulated unexpected EOF"
    assert (diagnostic_dir / "pull-attempt-3.log").exists()
    # The mock records argv after the docker executable, not the executable name.
    assert "system df" in log
    assert "logout ghcr.io" in log
    config_line = next(line for line in log.splitlines() if line.startswith("DOCKER_CONFIG="))
    assert not Path(config_line.split("=", 1)[1]).exists()


def test_launcher_rejects_empty_noninteractive_token_before_login(tmp_path: Path) -> None:
    bindir, log = _mock_docker(tmp_path)
    env = os.environ.copy()
    env.update(
        {
            "PATH": f"{bindir}:{env['PATH']}",
            "DOCKER_LOG": str(log),
            "GHCR_TOKEN": "",
            "GH_TOKEN": "upload-token",
        }
    )
    result = subprocess.run(
        ["bash", str(LAUNCHER), IMAGE_REF],
        cwd=tmp_path,
        env=env,
        text=True,
        capture_output=True,
        check=False,
        timeout=30,
    )
    assert result.returncode == 2
    assert "Non-interactive mode requires" in result.stderr
    assert "login ghcr.io" not in log.read_text(encoding="utf-8")


def test_launcher_classifies_storage_exhaustion_and_preserves_pull_logs(tmp_path: Path) -> None:
    result = _run_launcher(
        tmp_path,
        pull_exit=28,
        pull_fail_count=3,
        pull_message="write /var/lib/docker/tmp: no space left on device",
    )
    assert result.returncode == 28
    assert "PULL_DIAGNOSIS=storage_exhaustion" in result.stdout
    assert "pull-attempt-3.log" in result.stdout

def test_launcher_prompts_only_when_standard_stream_is_interactive() -> None:
    script = LAUNCHER.read_text(encoding="utf-8")
    assert (
        "if [[ -t 0 || -t 1 || -t 2 ]] && [[ -r /dev/tty && -w /dev/tty ]]; then"
        in script
    )
