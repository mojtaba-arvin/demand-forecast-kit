# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_reference_runner_entrypoint_has_valid_bash_syntax() -> None:
    bash = shutil.which("bash")
    if bash is None:
        return
    subprocess.run(
        [bash, "-n", str(ROOT / "bench" / "reference-runner-entrypoint.sh")],
        check=True,
        capture_output=True,
        text=True,
    )


def test_reference_runner_docker_context_includes_bench_sources() -> None:
    dockerfile = ROOT / "bench" / "reference-runner.Dockerfile"
    ignore = ROOT / "bench" / "reference-runner.Dockerfile.dockerignore"
    assert dockerfile.is_file()
    assert ignore.is_file()
    ignored = {
        line.strip()
        for line in ignore.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }
    assert "bench" not in ignored


def test_reference_batch_uses_ten_distinct_runs_and_does_not_leak_token() -> None:
    script = (ROOT / "bench" / "reference-runner-entrypoint.sh").read_text(
        encoding="utf-8"
    )
    assert 'RUNS="${BENCHMARK_RUNS:-10}"' in script
    assert "(( RUNS == 10 ))" in script
    assert 'env -u GH_TOKEN "${RUNNER_DIR}/run.sh"' in script
    assert "gh workflow run performance-benchmarks.yml" in script
    assert "calibrate_baseline.py" in script
    assert '"draft":false' in script


def test_reference_workflow_attaches_unique_assets_to_release() -> None:
    workflow = (
        ROOT / ".github" / "workflows" / "performance-benchmarks.yml"
    ).read_text(encoding="utf-8")
    assert "release_tag:" in workflow
    assert "contents: write" in workflow
    assert "performance-run-${GITHUB_RUN_ID}-${GITHUB_RUN_ATTEMPT}.json" in workflow
    assert 'gh release upload "$RELEASE_TAG"' in workflow
    assert "performance-benchmarks-${{ github.ref }}-${{ github.run_id }}" in workflow
