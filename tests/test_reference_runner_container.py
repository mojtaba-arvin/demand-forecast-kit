# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_external_host_launcher_has_valid_bash_syntax() -> None:
    bash = shutil.which("bash")
    if bash is None:
        return
    subprocess.run(
        [
            bash,
            "-n",
            str(ROOT / "scripts" / "physical-acceptance" / "run-reference-acceptance.sh"),
        ],
        check=True,
        capture_output=True,
        text=True,
    )


def test_reference_image_bakes_source_and_runtime_dependencies() -> None:
    dockerfile = (ROOT / "bench" / "reference-runner.Dockerfile").read_text(encoding="utf-8")
    assert "ARG PYTHON_BASE" in dockerfile
    assert "ARG SOURCE_SHA" in dockerfile
    assert "ARG BUILD_RUN_ID" in dockerfile
    assert "COPY src/ src/" in dockerfile
    assert "bench/run_benchmarks.py" in dockerfile
    assert "bench/calibrate_baseline.py" in dockerfile
    assert "bench/compare_baselines.py" in dockerfile
    assert "bench/external_acceptance.py" in dockerfile
    assert '".[api,api-test]"' in dockerfile
    assert "statsforecast" not in dockerfile
    assert "fastexcel" not in dockerfile
    assert "chown -R" not in dockerfile
    dockerignore = (ROOT / "bench" / "reference-runner.Dockerfile.dockerignore").read_text(
        encoding="utf-8"
    )
    assert "bench/*" in dockerignore
    assert "!bench/run_benchmarks.py" in dockerignore
    assert "/opt/dfk/SOURCE_REVISION" in dockerfile
    assert "/opt/dfk/IMAGE_BUILD.json" in dockerfile
    assert 'ENTRYPOINT ["python", "/opt/dfk/bench/external_acceptance.py"]' in dockerfile


def test_external_image_does_not_require_docker_socket_or_runtime_installs() -> None:
    dockerfile = (ROOT / "bench" / "reference-runner.Dockerfile").read_text(encoding="utf-8")
    runner = (ROOT / "bench" / "external_acceptance.py").read_text(encoding="utf-8")
    assert "/var/run/docker.sock" not in dockerfile + runner
    assert "apt-get" not in runner
    assert "pip install" not in runner
    assert "git clone" not in runner
    assert "docker pull" not in runner
    assert "run_benchmarks.py" in runner
    assert "calibration_command = [" in runner
    assert '"--minimum-runs"' in runner
    assert "RUN_COUNT = 10" in runner
    assert "SHA256SUMS" in runner
    assert "upload_asset" in runner
    assert "image-size-report.json" in runner
    assert "image_size_report_sha256" in runner
    assert "compressed_layer_bytes" in runner
    assert "platform_manifest_digest" in runner


def test_reference_workflow_executes_exact_image_and_publishes_digest_lock() -> None:
    workflow = (ROOT / ".github" / "workflows" / "publish-reference-runner.yml").read_text(
        encoding="utf-8"
    )
    assert "git rev-parse HEAD" in workflow
    assert "org.opencontainers.image.revision" in workflow
    assert "com.github.actions.run-id" in workflow
    assert "--ci-smoke" in workflow
    assert "--ci-validate" in workflow
    runner = (ROOT / "bench" / "external_acceptance.py").read_text(encoding="utf-8")
    assert "CI exact-digest Full Profile" in runner
    assert 'docker pull --platform linux/amd64 "$IMAGE_REF"' in workflow
    assert "containerimage.digest" in workflow
    assert "--sbom=true" in workflow
    assert "--provenance=mode=max" in workflow
    assert "image-lock.json" in workflow
    assert "image-size-report.json" in workflow
    assert "imagetools inspect --raw" in workflow
    assert "compressed_layer_bytes" in workflow
    assert "image_uncompressed_bytes" in workflow
    assert "platform_manifest_digest" in workflow
    assert "gh release create" in workflow


def test_reference_workflow_uploads_run_scoped_artifact() -> None:
    workflow = (ROOT / ".github" / "workflows" / "performance-benchmarks.yml").read_text(
        encoding="utf-8"
    )
    assert "actions/upload-artifact@" in workflow
    artifact_name = (
        "name: performance-${{ github.event_name == 'workflow_dispatch' "
        "&& inputs.profile || 'smoke' }}-${{ steps.source.outputs.source_sha }}"
    )
    assert artifact_name in workflow
    assert "id: source" in workflow
    assert "source_sha=$SOURCE_SHA" in workflow
    assert "path: artifacts/performance-baseline.json" in workflow
    assert "if-no-files-found: error" in workflow
    assert "retention-days: 90" in workflow
    assert "contents: write" not in workflow
    assert "release_tag:" not in workflow
    assert 'gh release upload "$RELEASE_TAG"' not in workflow
    assert "concurrency:" in workflow


def test_reference_runner_image_is_published_to_ghcr() -> None:
    workflow = (ROOT / ".github" / "workflows" / "publish-reference-runner.yml").read_text(
        encoding="utf-8"
    )
    assert "packages: write" in workflow
    assert "ghcr.io/mojtaba-arvin/demand-forecast-kit-reference-runner" in workflow
    launcher = (ROOT / "scripts" / "physical-acceptance" / "run-reference-acceptance.sh").read_text(
        encoding="utf-8"
    )
    assert "BLOB_PROBE_START" in launcher
    assert "BLOB_HOST_DNS" in launcher
    assert "--range 0-65535" in launcher
    assert "--ipv4" in launcher
    assert "--ipv6" in launcher
    assert "docker buildx build" in workflow
    assert "--push" in workflow
    assert "--platform linux/amd64" in workflow


def test_private_image_lock_download_uses_authenticated_release_request() -> None:
    runner = (ROOT / "bench" / "external_acceptance.py").read_text(encoding="utf-8")
    verify_block = runner.split("def verify_image_build(", 1)[1].split("def upload_asset(", 1)[0]
    assert 'lock_asset["browser_download_url"]' in verify_block
    assert '"Authorization": f"Bearer {token}"' in verify_block
    assert '"Accept": "application/octet-stream"' in verify_block



def test_reference_benchmark_environment_is_locked_to_canonical_cohort() -> None:
    dockerfile = (ROOT / "bench" / "reference.Dockerfile").read_text(encoding="utf-8")
    constraints = (ROOT / "bench" / "reference-constraints.txt").read_text(encoding="utf-8")
    assert (
        "FROM python:3.13-slim@sha256:"
        "168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7"
    ) in dockerfile
    assert "--constraint bench/reference-constraints.txt" in dockerfile
    assert "filelock==4.5.1" in constraints
    assert "pip==26.2.2" in constraints
    pinned = [line for line in constraints.splitlines() if line and not line.startswith("#")]
    baseline = json.loads(
        (
            ROOT / "benchmarks" / "baselines" / "github-hosted-epyc-7763-2026-12-12.json"
        ).read_text(encoding="utf-8")
    )
    expected = {
        f"{name}=={version}"
        for name, version in baseline["environment"]["dependencies"].items()
    }
    assert len(pinned) == 87
    assert len(pinned) == len(set(pinned))
    assert set(pinned) == expected


def test_reference_benchmark_workflow_checks_out_immutable_source_ref() -> None:
    workflow = (ROOT / ".github" / "workflows" / "performance-benchmarks.yml").read_text(
        encoding="utf-8"
    )
    assert "source_ref:" in workflow
    assert "ref: ${{ inputs.source_ref || github.sha }}" in workflow
    assert "path: source" in workflow
    assert "path: workflow-source" in workflow
    assert (
        "cp workflow-source/bench/reference-constraints.txt "
        "source/bench/reference-constraints.txt"
    ) in workflow
    assert '--env "GITHUB_SHA=$SOURCE_SHA"' in workflow
    assert '--env "GITHUB_REF=$SOURCE_REF"' in workflow
