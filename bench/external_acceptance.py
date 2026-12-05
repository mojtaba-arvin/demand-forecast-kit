#!/usr/bin/env python3
"""Run ten independent full-profile benchmarks and publish verifiable evidence."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import signal
import subprocess
import sys
import tarfile
import threading
import time
import urllib.parse
import urllib.request
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path("/opt/dfk")
SOURCE_SHA = (ROOT / "SOURCE_REVISION").read_text(encoding="utf-8").strip()
REPO = "mojtaba-arvin/demand-forecast-kit"
IMAGE_NAME = "ghcr.io/mojtaba-arvin/demand-forecast-kit-reference-runner"
EVIDENCE_ROOT = Path("/work/evidence")
TIMEOUT_SECONDS = int(os.environ.get("BENCHMARK_TIMEOUT_SECONDS", "86400"))
REPEATS = int(os.environ.get("BENCHMARK_REPEATS", "5"))
RUN_COUNT = 10
STOP_REQUESTED = False
ACTIVE_PROCESS: subprocess.Popen[str] | None = None
LOG_PATH: Path | None = None
BATCH_DEADLINE = 0.0


def log(message: str) -> None:
    line = f"[{datetime.now(UTC).isoformat()}] {message}"
    print(line, flush=True)
    if LOG_PATH is not None:
        with LOG_PATH.open("a", encoding="utf-8") as stream:
            stream.write(line + "\n")


def request_json(
    url: str,
    token: str,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "Content-Type": "application/json",
            "User-Agent": "demand-forecast-kit-external-acceptance",
        },
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read())


def verify_image_build(token: str, image_build: dict[str, Any], image_ref: str) -> dict[str, str]:
    build_run_id = str(image_build.get("build_run_id", ""))
    if not build_run_id.isdecimal():
        raise RuntimeError("embedded build workflow run ID is invalid")
    build_run = request_json(
        f"https://api.github.com/repos/{REPO}/actions/runs/{build_run_id}", token
    )
    if (
        build_run.get("id") != int(build_run_id)
        or build_run.get("head_sha") != SOURCE_SHA
        or build_run.get("head_branch") != "main"
        or build_run.get("status") != "completed"
        or build_run.get("conclusion") != "success"
        or build_run.get("event") not in {"push", "workflow_dispatch"}
        or build_run.get("path") != ".github/workflows/publish-reference-runner.yml"
        or build_run.get("html_url") != image_build.get("build_run_url")
    ):
        raise RuntimeError(
            "embedded image does not map to a successful main-branch source-SHA build"
        )

    lock_tag = f"reference-image-{SOURCE_SHA}"
    release = request_json(f"https://api.github.com/repos/{REPO}/releases/tags/{lock_tag}", token)
    if release.get("draft") or release.get("tag_name") != lock_tag:
        raise RuntimeError("source-SHA image-lock Release is missing or still a draft")
    lock_asset = next(
        (asset for asset in release.get("assets", []) if asset.get("name") == "image-lock.json"),
        None,
    )
    if (
        lock_asset is None
        or lock_asset.get("state") != "uploaded"
        or not isinstance(lock_asset.get("size"), int)
    ):
        raise RuntimeError("source-SHA image-lock Release asset is missing or not uploaded")
    request = urllib.request.Request(
        lock_asset["browser_download_url"],
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/octet-stream",
            "User-Agent": "demand-forecast-kit-external-acceptance",
        },
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        lock_bytes = response.read()
    if len(lock_bytes) != lock_asset["size"]:
        raise RuntimeError("downloaded image-lock size differs from GitHub Release metadata")
    lock = json.loads(lock_bytes)
    expected_base = str(image_build.get("base_image", ""))
    expected = {
        "source_sha": SOURCE_SHA,
        "image": IMAGE_NAME,
        "image_ref": image_ref,
        "image_digest": image_ref.rsplit("@", 1)[-1],
        "base_image": expected_base,
        "base_digest": expected_base.rsplit("@", 1)[-1],
        "build_run_id": build_run_id,
        "build_run_url": build_run["html_url"],
        "platform": "linux/amd64",
    }
    for key, value in expected.items():
        if lock.get(key) != value:
            raise RuntimeError(f"image-lock mismatch for {key}")
    sbom = lock.get("sbom")
    provenance = lock.get("provenance")
    digest = image_ref.rsplit("@", 1)[-1]
    if (
        not isinstance(sbom, dict)
        or sbom.get("format") != "SPDX-JSON"
        or sbom.get("attestation_type") != "https://spdx.dev/Document"
        or sbom.get("subject_digest") != digest
    ):
        raise RuntimeError("image-lock does not identify the SBOM attestation for this digest")
    if (
        not isinstance(provenance, dict)
        or provenance.get("format") != "SLSA"
        or provenance.get("predicate_type") != "https://slsa.dev/provenance/v1"
        or provenance.get("subject_digest") != digest
    ):
        raise RuntimeError("image-lock does not identify the SLSA provenance for this digest")
    size_report_asset = next(
        (
            asset
            for asset in release.get("assets", [])
            if asset.get("name") == "image-size-report.json"
        ),
        None,
    )
    if (
        size_report_asset is None
        or size_report_asset.get("state") != "uploaded"
        or not isinstance(size_report_asset.get("size"), int)
    ):
        raise RuntimeError("source-SHA image-size-report Release asset is missing or not uploaded")
    size_request = urllib.request.Request(
        size_report_asset["browser_download_url"],
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/octet-stream",
            "User-Agent": "demand-forecast-kit-external-acceptance",
        },
    )
    with urllib.request.urlopen(size_request, timeout=60) as response:
        size_report_bytes = response.read()
    if len(size_report_bytes) != size_report_asset["size"]:
        raise RuntimeError("downloaded image-size-report size differs from GitHub Release metadata")
    size_report_sha256 = hashlib.sha256(size_report_bytes).hexdigest()
    if size_report_sha256 != lock.get("image_size_report_sha256"):
        raise RuntimeError("image-size-report SHA-256 differs from image-lock.json")
    size_report = json.loads(size_report_bytes)
    layers = size_report.get("layers")
    compressed_bytes = size_report.get("compressed_layer_bytes")
    if (
        size_report.get("source_sha") != SOURCE_SHA
        or size_report.get("image_ref") != image_ref
        or size_report.get("platform") != "linux/amd64"
        or not isinstance(size_report.get("platform_manifest_digest"), str)
        or not size_report["platform_manifest_digest"].startswith("sha256:")
        or len(size_report["platform_manifest_digest"]) != 71
        or size_report.get("platform_manifest_digest") != lock.get("platform_manifest_digest")
        or not isinstance(layers, list)
        or not layers
        or any(
            not isinstance(item, dict)
            or not isinstance(item.get("digest"), str)
            or not item["digest"].startswith("sha256:")
            or len(item["digest"]) != 71
            or isinstance(item.get("compressed_bytes"), bool)
            or not isinstance(item.get("compressed_bytes"), int)
            or item["compressed_bytes"] < 0
            or not isinstance(item.get("media_type"), str)
            for item in layers
        )
        or isinstance(compressed_bytes, bool)
        or not isinstance(compressed_bytes, int)
        or compressed_bytes != lock.get("compressed_layer_bytes")
        or sum(item["compressed_bytes"] for item in layers) != compressed_bytes
    ):
        raise RuntimeError("image-size-report metadata is inconsistent with image-lock.json")
    return {
        "build_run_url": build_run["html_url"],
        "image_lock_release_url": release["html_url"],
        "image_lock_sha256": hashlib.sha256(lock_bytes).hexdigest(),
        "image_size_report_sha256": size_report_sha256,
        "compressed_layer_bytes": str(compressed_bytes),
    }


def upload_asset(upload_url: str, token: str, path: Path) -> dict[str, Any]:
    url = upload_url.split("{", 1)[0] + "?" + urllib.parse.urlencode({"name": path.name})
    request = urllib.request.Request(
        url,
        data=path.read_bytes(),
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/octet-stream",
            "Content-Length": str(path.stat().st_size),
            "User-Agent": "demand-forecast-kit-external-acceptance",
        },
    )
    with urllib.request.urlopen(request, timeout=300) as response:
        return json.loads(response.read())


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def create_release(token: str, batch_id: str) -> tuple[str, str]:
    tag = f"external-acceptance-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}-{batch_id[:8]}"
    request_json(
        f"https://api.github.com/repos/{REPO}/git/refs",
        token,
        "POST",
        {"ref": f"refs/tags/{tag}", "sha": SOURCE_SHA},
    )
    release = request_json(
        f"https://api.github.com/repos/{REPO}/releases",
        token,
        "POST",
        {
            "tag_name": tag,
            "target_commitish": SOURCE_SHA,
            "name": f"External benchmark acceptance {batch_id}",
            "body": (
                f"External-host benchmark batch. Source SHA: {SOURCE_SHA}. "
                "Draft remains unpublished unless all ten runs, calibration, "
                "asset uploads, and remote verification succeed."
            ),
            "draft": True,
            "prerelease": True,
        },
    )
    return tag, release["upload_url"]


def run_one(index: int, batch_id: str, run_id: str, output: Path, log_path: Path) -> dict[str, Any]:
    env = os.environ.copy()
    env.pop("GH_TOKEN", None)
    env.update(
        {
            "GITHUB_SHA": SOURCE_SHA,
            "EXECUTION_MODE": "external-host",
            "GITHUB_RUN_ID": "",
            "GITHUB_RUN_ATTEMPT": "1",
            "GITHUB_WORKFLOW": "external-host-reference-batch",
            "GITHUB_EVENT_NAME": "external-host",
            "GITHUB_REF": SOURCE_SHA,
            "REFERENCE_RUNNER_LABEL": "demand-forecast-reference",
            "RUNNER_OS": "Linux",
            "RUNNER_ARCH": "X64",
            "RUNNER_NAME": env.get("HOSTNAME", "external-linux-x64"),
            "EXTERNAL_BATCH_ID": batch_id,
            "EXTERNAL_RUN_ID": run_id,
            "REFERENCE_IMAGE_DIGEST": env.get("IMAGE_REF", ""),
            "REFERENCE_HOST_OS": env.get("HOST_OS", "Linux"),
            "REFERENCE_HOST_OS_RELEASE": env.get("HOST_OS_RELEASE", "unknown"),
            "REFERENCE_HOST_ARCH": env.get("HOST_ARCH", platform.machine()),
            "REFERENCE_DOCKER_VERSION": env.get("DOCKER_VERSION", "not-reported"),
        }
    )
    command = [
        sys.executable,
        str(ROOT / "bench" / "run_benchmarks.py"),
        "--profile",
        "full",
        "--repeats",
        str(REPEATS),
        "--output",
        str(output),
    ]
    log(f"RUN {index}/{RUN_COUNT} starting; external_run_id={run_id}")
    started = time.monotonic()
    global ACTIVE_PROCESS
    with log_path.open("w", encoding="utf-8") as log_file:
        log_file.write("COMMAND: bench/run_benchmarks.py profile=full repeats=configured\n")
        log_file.flush()
        process = subprocess.Popen(
            command,
            cwd=ROOT,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        ACTIVE_PROCESS = process

        def stream_output() -> None:
            assert process.stdout is not None
            for line in process.stdout:
                log_file.write(line)
                log_file.flush()
                print(f"[run {index:02d}] {line}", end="", flush=True)

        stream = threading.Thread(target=stream_output, daemon=True)
        stream.start()
        try:
            remaining = BATCH_DEADLINE - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("external acceptance batch deadline elapsed")
            code = process.wait(timeout=remaining)
        except subprocess.TimeoutExpired as exc:
            process.terminate()
            try:
                process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
            raise TimeoutError(f"run {index} exceeded {TIMEOUT_SECONDS} seconds") from exc
        finally:
            ACTIVE_PROCESS = None
            stream.join(timeout=30)
            if process.stdout is not None:
                process.stdout.close()
    if STOP_REQUESTED:
        raise InterruptedError("external batch interrupted")
    if code != 0:
        raise RuntimeError(f"benchmark process {index} returned exit code {code}")
    report = json.loads(output.read_text(encoding="utf-8"))
    execution = report.setdefault("execution", {})
    execution.update(
        {
            "mode": "external-host",
            "external_batch_id": batch_id,
            "external_run_id": run_id,
            "workflow": "external-host-reference-batch",
            "event": "external-host",
            "ref": SOURCE_SHA,
            "workflow_run_attempt": "1",
        }
    )
    report["source_revision"] = SOURCE_SHA
    report["external_image_ref"] = env["REFERENCE_IMAGE_DIGEST"]
    output.write_text(json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n")
    log(f"RUN {index}/{RUN_COUNT} completed in {time.monotonic() - started:.1f}s")
    return report


def signal_handler(signum: int, _frame: Any) -> None:
    global STOP_REQUESTED
    STOP_REQUESTED = True
    log(f"Received signal {signum}; terminating active benchmark and marking batch incomplete.")
    if ACTIVE_PROCESS is not None and ACTIVE_PROCESS.poll() is None:
        ACTIVE_PROCESS.terminate()


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "--ci-validate":
        if os.environ.get("GITHUB_SHA") != SOURCE_SHA:
            raise RuntimeError("CI source SHA does not match the image's embedded source revision")
        log("CI exact-digest Full Profile validation starting.")
        report_path = EVIDENCE_ROOT / "ci-full-profile.json"
        report_path.parent.mkdir(parents=True, exist_ok=True)
        full_command = [
            sys.executable,
            str(ROOT / "bench" / "run_benchmarks.py"),
            "--profile",
            "full",
            "--repeats",
            str(REPEATS),
            "--output",
            str(report_path),
        ]
        completed = subprocess.run(full_command, cwd=ROOT, check=False)
        if completed.returncode != 0:
            raise RuntimeError(f"CI Full Profile exited with {completed.returncode}")
        result = json.loads(report_path.read_text(encoding="utf-8"))
        result["source_revision"] = SOURCE_SHA
        result["execution"]["mode"] = "ci-full-profile"
        report_path.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")
        log(f"CI exact-digest Full Profile passed: {report_path}")
        return 0

    if len(sys.argv) > 1 and sys.argv[1] == "--ci-smoke":
        if os.environ.get("GITHUB_SHA") != SOURCE_SHA:
            raise RuntimeError("CI source SHA does not match the image's embedded source revision")
        log("CI exact-image smoke starting.")
        report_path = EVIDENCE_ROOT / "ci-smoke.json"
        report_path.parent.mkdir(parents=True, exist_ok=True)
        smoke_command = [
            sys.executable,
            str(ROOT / "bench" / "run_benchmarks.py"),
            "--profile",
            "smoke",
            "--repeats",
            "3",
            "--output",
            str(report_path),
        ]
        completed = subprocess.run(smoke_command, cwd=ROOT, check=False)
        if completed.returncode != 0:
            raise RuntimeError(f"CI smoke benchmark exited with {completed.returncode}")
        result = json.loads(report_path.read_text(encoding="utf-8"))
        result["source_revision"] = SOURCE_SHA
        result["execution"]["mode"] = "ci-smoke"
        report_path.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")
        log(f"CI exact-image smoke passed: {report_path}")
        return 0

    token = os.environ.get("GH_TOKEN", "")
    image_ref = os.environ.get("IMAGE_REF", "")
    if not token:
        raise RuntimeError("GH_TOKEN is required for evidence publication")
    digest = image_ref.rsplit("@sha256:", 1)[-1] if "@sha256:" in image_ref else ""
    if (
        not image_ref.startswith(IMAGE_NAME + "@sha256:")
        or len(digest) != 64
        or any(ch not in "0123456789abcdef" for ch in digest)
    ):
        raise RuntimeError("IMAGE_REF must be the exact immutable published image digest")
    if platform.system() != "Linux" or platform.machine().lower() not in {"x86_64", "amd64"}:
        raise RuntimeError("external acceptance supports native Linux x86_64 only")
    if REPEATS < 3:
        raise RuntimeError("BENCHMARK_REPEATS must be at least 3")
    if os.environ.get("GITHUB_SHA") not in (None, "", SOURCE_SHA):
        raise RuntimeError("Runtime source SHA differs from the image's embedded source SHA")

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    batch_id = uuid.uuid4().hex
    started = datetime.now(UTC)
    global BATCH_DEADLINE
    BATCH_DEADLINE = time.monotonic() + TIMEOUT_SECONDS
    root = EVIDENCE_ROOT / batch_id
    root.mkdir(parents=True, exist_ok=False)
    global LOG_PATH
    LOG_PATH = root / "batch.log"
    (root / "runs").mkdir()
    (root / "logs").mkdir()
    image_build: dict[str, Any] = {}
    tag = ""
    upload_url = ""
    status = "incomplete"
    error: str | None = None
    reports: list[dict[str, Any]] = []
    try:
        image_build = json.loads((ROOT / "IMAGE_BUILD.json").read_text(encoding="utf-8"))
        if image_build.get("source_sha") != SOURCE_SHA or image_build.get("build_run_id") in (
            None,
            "",
        ):
            raise RuntimeError(
                "embedded image build provenance is missing or does not match the source SHA"
            )
        image_build["verified_build"] = verify_image_build(token, image_build, image_ref)
        log(
            "Verified image build and lock: "
            f"{image_build['verified_build']['image_lock_release_url']}"
        )
        log(f"External batch {batch_id}; source={SOURCE_SHA}; image={image_ref}")
        log(
            f"Host: os={os.environ.get('HOST_OS')} "
            f"arch={os.environ.get('HOST_ARCH')} "
            f"docker={os.environ.get('DOCKER_VERSION')}"
        )
        tag, upload_url = create_release(token, batch_id)
        log(f"Created immutable draft evidence release: {tag}")
        for index in range(1, RUN_COUNT + 1):
            if STOP_REQUESTED:
                raise InterruptedError("external batch interrupted")
            run_id = uuid.uuid4().hex
            output = root / "runs" / f"performance-run-{index:02d}-{run_id}.json"
            log_file = root / "logs" / f"run-{index:02d}.log"
            reports.append(run_one(index, batch_id, run_id, output, log_file))
        baseline_path = root / "calibrated-baseline.json"
        calibration_command = [
            sys.executable,
            str(ROOT / "bench" / "calibrate_baseline.py"),
            *[str(path) for path in sorted((root / "runs").glob("*.json"))],
            "--minimum-runs",
            "10",
            "--minimum-tolerance",
            "0.05",
            "--sigma-multiplier",
            "3.0",
            "--output",
            str(baseline_path),
        ]
        calibration_env = os.environ.copy()
        calibration_env.pop("GH_TOKEN", None)
        completed = subprocess.run(calibration_command, cwd=ROOT, env=calibration_env, check=False)
        if completed.returncode != 0:
            raise RuntimeError(f"baseline calibration exited with {completed.returncode}")
        baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
        baseline["source_revision"] = SOURCE_SHA
        baseline["external_batch_id"] = batch_id
        baseline["image_ref"] = image_ref
        baseline_path.write_text(json.dumps(baseline, sort_keys=True, indent=2) + "\n")
        summary = {
            "status": "completed",
            "batch_id": batch_id,
            "source_sha": SOURCE_SHA,
            "image_ref": image_ref,
            "image_build": image_build,
            "host": {
                "os": os.environ.get("HOST_OS"),
                "os_release": os.environ.get("HOST_OS_RELEASE"),
                "kernel": platform.release(),
                "architecture": os.environ.get("HOST_ARCH"),
                "docker_version": os.environ.get("DOCKER_VERSION"),
            },
            "started_at": started.isoformat(),
            "completed_at": datetime.now(UTC).isoformat(),
            "run_count": len(reports),
            "external_run_ids": [item["execution"]["external_run_id"] for item in reports],
            "calibration": "passed",
        }
        status = "completed"
    except BaseException as exc:
        error = f"{type(exc).__name__}: {exc}"
        status = "incomplete"
        log(f"ERROR: {error}")
        summary = {
            "status": status,
            "batch_id": batch_id,
            "source_sha": SOURCE_SHA,
            "image_ref": image_ref,
            "image_build": image_build,
            "started_at": started.isoformat(),
            "completed_at": datetime.now(UTC).isoformat(),
            "completed_run_count": len(reports),
            "error": error,
        }

    summary_path = root / "runner-batch-summary.json"
    summary_path.write_text(json.dumps(summary, sort_keys=True, indent=2) + "\n")
    manifest = {
        "schema_version": 1,
        "image_build": image_build,
        "status": status,
        "source_sha": SOURCE_SHA,
        "image_ref": image_ref,
        "batch_id": batch_id,
        "started_at": started.isoformat(),
        "completed_at": datetime.now(UTC).isoformat(),
        "files": [],
    }
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        manifest["files"].append(
            {
                "path": str(path.relative_to(root)),
                "size_bytes": path.stat().st_size,
                "sha256": sha256(path),
            }
        )
    manifest_path = root / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n")
    sums_path = root / "SHA256SUMS"
    sum_lines = (
        f"{sha256(path)}  {path.relative_to(root)}\n"
        for path in sorted(item for item in root.rglob("*") if item.is_file() and item != sums_path)
    )
    sums_path.write_text("".join(sum_lines), encoding="utf-8")
    archive = root.parent / f"external-acceptance-{batch_id}.tar.gz"
    with tarfile.open(archive, "w:gz") as bundle:
        bundle.add(root, arcname=f"external-acceptance-{batch_id}")

    if not tag:
        try:
            tag, upload_url = create_release(token, batch_id)
        except Exception as exc:
            log(f"Could not create failure-evidence Release: {exc}")
            return 1
    try:
        upload_paths = [archive, manifest_path, sums_path, summary_path]
        uploaded = []
        for path in upload_paths:
            result = upload_asset(upload_url, token, path)
            uploaded.append(
                {
                    "name": result["name"],
                    "size": result["size"],
                    "state": result["state"],
                    "url": result["browser_download_url"],
                }
            )
            log(f"Uploaded evidence asset: {result['name']} ({result['size']} bytes)")
        assets = request_json(f"https://api.github.com/repos/{REPO}/releases/tags/{tag}", token)[
            "assets"
        ]
        for item in uploaded:
            match = next((asset for asset in assets if asset["name"] == item["name"]), None)
            if match is None or match["state"] != "uploaded" or match["size"] != item["size"]:
                raise RuntimeError(f"GitHub asset verification failed: {item['name']}")
        log(f"Verified {len(uploaded)} GitHub Release assets.")
        verification_path = root.parent / f"evidence-publication-verification-{batch_id}.json"
        verification_path.write_text(
            json.dumps(
                {
                    "status": "verified",
                    "release_tag": tag,
                    "release_url": f"https://github.com/{REPO}/releases/tag/{tag}",
                    "verified_at": datetime.now(UTC).isoformat(),
                    "assets": uploaded,
                },
                sort_keys=True,
                indent=2,
            )
            + "\n"
        )
        verification_asset = upload_asset(upload_url, token, verification_path)
        verified_assets = request_json(
            f"https://api.github.com/repos/{REPO}/releases/tags/{tag}", token
        )["assets"]
        verification_match = next(
            (asset for asset in verified_assets if asset["name"] == verification_path.name),
            None,
        )
        if (
            verification_match is None
            or verification_match["state"] != "uploaded"
            or verification_match["size"] != verification_path.stat().st_size
            or verification_asset["size"] != verification_path.stat().st_size
        ):
            raise RuntimeError(
                "GitHub evidence-publication verification asset failed size/state validation"
            )
        log(f"Verified publication record asset: {verification_path.name}")
        if status == "completed":
            release = request_json(
                f"https://api.github.com/repos/{REPO}/releases/tags/{tag}",
                token,
            )
            request_json(
                f"https://api.github.com/repos/{REPO}/releases/{release['id']}",
                token,
                "PATCH",
                {"draft": False, "prerelease": True},
            )
            log(
                "SUCCESS: external acceptance evidence published: "
                f"https://github.com/{REPO}/releases/tag/{tag}"
            )
            return 0
        log(
            "INCOMPLETE: failure evidence retained in draft release "
            f"https://github.com/{REPO}/releases/tag/{tag}"
        )
        return 1
    except Exception as exc:
        log(f"EVIDENCE_PUBLICATION_FAILED: {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        log(f"FATAL: {type(exc).__name__}: {exc}")
        raise SystemExit(1) from exc
