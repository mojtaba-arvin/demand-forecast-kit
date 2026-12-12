# Benchmark execution environments

> **Current policy (2026-12-12):** GitHub-hosted Actions `ubuntu-24.04` Linux x64 is the default and supported reference environment for code-level benchmarks, repeated Full Profile calibration, load tests, and disposable failure/recovery drills. A dedicated self-hosted machine is not a prerequisite. See [GitHub Actions-first benchmark acceptance](github-actions-first-benchmark-acceptance.md) and [ADR 0010](adr/0010-github-actions-first-class-benchmark-acceptance.md).

# Legacy external-host reference benchmark acceptance

The reference benchmark image is a complete Linux/amd64 executable artifact. Its Python runtime, API and HTTP test-client dependencies, project source, and only the benchmark runner/calibration modules required by the external entrypoint are installed or copied during the image build. It deliberately does not install the general benchmark extra (StatsForecast/FastExcel and their transitive stack), because the external Full Profile currently exercises Polars, FastAPI, and httpx rather than those optional backends. Container startup does not install packages, download a runner, clone source, compile code, build another image, or contact a Docker socket.

## Legacy external-host CI contract

The `Build, execute, and publish external acceptance image` workflow:

1. Checks out and verifies the exact event SHA.
2. Resolves `python:3.13-slim` to an OCI digest and builds against that immutable base.
3. Builds the final image and executes its actual entrypoint with the real smoke benchmark before publication; records the local uncompressed image size and per-layer Docker history for build diagnostics.
4. On `main` only, publishes with BuildKit SBOM and SLSA provenance attestations.
5. Pulls the exact published image digest and executes the same image/entrypoint with one complete Full Profile run.
6. Measures the exact published platform manifest's compressed layer byte sizes (the registry transfer payload), publishes `image-size-report.json` beside `image-lock.json` in a source-SHA Release, and downloads both again to verify byte-for-byte identity.

The lock records the full source SHA, image digest, base image digest, platform, Dockerfile, and exact build workflow run URL. The external runner independently verifies the successful main-branch workflow run and downloads/checks the source-SHA image-lock before any full experiment starts. A mutable tag is never an accepted external-run input. The external runner verifies that the embedded build run completed successfully on main for the exact source SHA, downloads the matching image-lock Release asset, and checks its image/base digests plus SBOM/provenance references before starting. CI runtime success and external-host acceptance are separate evidence classes.

## Legacy external-host contract

- Native Linux x86_64; no ARM emulation.
- Docker Engine/CLI, Bash 3.2+, curl, and standard `sed` (used only to extract the image digest from the published lock).
- Network access to GHCR and GitHub API/Release uploads.
- No local Python, Git, compiler, repository clone, Docker socket mount, privileged container, or secondary image pull. The launcher mounts one writable evidence directory in the current working directory; no other host path is mounted.
- The image runs as an unprivileged user.
- Use a dedicated, trusted host. Docker users and privileged host administrators can inspect container process environments.

The GHCR package is private unless the owner explicitly changes its visibility. The launcher therefore asks for two separate credentials:
- A classic GitHub PAT with `read:packages` for GHCR pull.
- A fine-grained token scoped to this repository with `Actions: read` and `Contents: write` for build-run verification and release/tag/evidence publication.

Do not paste tokens into chat, shell command arguments, or command history. The launcher reads them without echo through `/dev/tty`, authenticates with `docker login --password-stdin`, and logs out on completion or failure. For automation, inject both values through a secret manager; do not put them in a command line.

## Legacy one-command external execution

Current published image for source SHA `ac44052a27b232b51706acb9d395b6afc6aec18b`:

- Immutable image-lock Release: https://github.com/mojtaba-arvin/demand-forecast-kit/releases/tag/reference-image-ac44052a27b232b51706acb9d395b6afc6aec18b
- Build/publication workflow run: https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/48755576684 (success; exact published digest pulled and executed in CI).
- Commit-pinned launcher: `ac44052a27b232b51706acb9d395b6afc6aec18b`
- The Release's `image-lock.json` is authoritative for the immutable `image_ref`; the command below reads that field and rejects anything that is not a SHA-256 digest. Do not copy a mutable `latest` or source tag into the launcher.

Run this command on the dedicated Linux x86_64 host (Bash, curl, and standard sed are required):

```bash
set -Eeuo pipefail
IMAGE_LOCK_URL='https://github.com/mojtaba-arvin/demand-forecast-kit/releases/download/reference-image-ac44052a27b232b51706acb9d395b6afc6aec18b/image-lock.json'
IMAGE_REF="$(curl -fsSL "$IMAGE_LOCK_URL" | sed -n 's/^[[:space:]]*"image_ref":[[:space:]]*"\([^"]*\)".*/\1/p')"
[[ "$IMAGE_REF" =~ @sha256:[a-f0-9]{64}$ ]] || { echo "Invalid or missing immutable image_ref in image-lock.json" >&2; exit 1; }
curl -fsSL https://raw.githubusercontent.com/mojtaba-arvin/demand-forecast-kit/ac44052a27b232b51706acb9d395b6afc6aec18b/scripts/physical-acceptance/run-reference-acceptance.sh \
  | bash -s -- "$IMAGE_REF"
```

The launcher prompts for the private GHCR pull token and the fine-grained evidence token through the controlling terminal. It creates `./demand-forecast-evidence` in the current directory and preserves the logs and evidence there even if GitHub upload fails.

This command executes the launcher in a child Bash process, so a failed run does not close the caller's interactive SSH shell. The launcher rejects mutable tags, checks Docker daemon readiness, pulls the exact digest, passes only the evidence token and non-secret host metadata, streams container logs, and returns the container's actual exit code. The launcher logs out and clears token variables in its exit path.

`curl | bash` executes the reviewed remote script. The URL is pinned to a commit, not a branch. For higher-assurance environments, verify the pinned commit's GitHub signature and inspect the exact launcher blob through the GitHub API before execution. The raw URL is immutable because it names a full commit SHA.

## Legacy external run and evidence

The image performs ten separate Full Profile benchmark processes. Each has a distinct execution UUID and all ten must share:
- the same embedded source SHA and immutable image digest;
- the same workload definition, seed, host kernel/architecture, CPU, OS image, Python and dependency versions;
- one external batch ID and one stable runner identity.

Each run uses at least three within-run repetitions (default five). The overall batch timeout defaults to 24 hours. SIGINT/SIGTERM terminate the active child, preserve incomplete evidence, and return nonzero. The benchmark emits timestamped stage progress to the terminal and records per-run stdout/stderr.

The runner creates a unique draft GitHub Release at the embedded source SHA. It uploads:
- ten raw JSON benchmark reports;
- per-run logs and a combined batch log;
- `calibrated-baseline.json` and `runner-batch-summary.json`;
- `manifest.json`, `SHA256SUMS`, and a compressed evidence archive.

GitHub's Release API must report every uploaded asset as `uploaded` with the exact local byte size. The Release is published only after all ten runs, calibration, upload, and remote asset verification succeed. A failed/incomplete experiment or failed upload returns nonzero and leaves diagnostic evidence in a draft Release where GitHub is reachable.

The external-host launcher and acceptance path are retained only for historical/reproducibility use; they are not required for current benchmark acceptance. Current GitHub-hosted calibration uses ten distinct manually dispatched workflow run IDs. No smoke, retry, or shared Bencher run is counted as an independent calibration sample.

## What success proves—and does not prove

A successful CI run proves the exact final image executes the smoke workload in GitHub Actions. A successful GitHub-hosted Full Profile run proves the workload executed in the documented hosted Linux x64 runner environment and preserves its raw provenance. An external-host run is only relevant when the claim explicitly concerns a separate named deployment host.

Neither result establishes production SLOs, retailer demand accuracy, ERPNext live integration, or a regression threshold suitable for enforcement. Performance enforcement remains disabled until the calibrated baseline is reviewed.


## Image size and registry transfer diagnostics

The Dockerfile installs only the runtime dependencies exercised by the Full Profile runner: the project base dependency (Polars), the API extra, and the HTTP test-client extra. The separate `benchmark` extra is intentionally omitted from this external image because its StatsForecast/FastExcel dependency tree is not imported by the Full Profile benchmark path. The image copies only `__init__.py`, `run_benchmarks.py`, `calibrate_baseline.py`, `compare_baselines.py`, `runner_compatibility.py`, and `external_acceptance.py` from `bench/`; the Dockerfile-specific ignore file excludes the other benchmark utilities from the build context.

The publication workflow emits two different size measurements:
- `image_uncompressed_bytes` and `docker history` during the PR image build describe local image/layer sizes after extraction. They are useful for locating expensive Dockerfile instructions, but are **not** registry transfer sizes.
- `image-size-report.json` records each compressed layer descriptor size from the exact `linux/amd64` platform manifest (resolved through the top-level OCI attestation index when present) and their total. The report records both the immutable image/index digest and the platform-manifest digest. This is the closest direct measurement of the layer payload a clean host must download; manifest/config metadata and protocol overhead are not included.

The external runner downloads the report from the same source-SHA Release, verifies its byte size and SHA-256 against `image-lock.json`, and checks that its source SHA, image digest, platform, layer list, and compressed-byte total are consistent. The report is diagnostic metadata, not external-host acceptance evidence.

If a pull still fails, the launcher diagnostics should be correlated with a separate blob/CDN-path probe. A successful `https://ghcr.io/v2/` response does not prove that the redirected layer host resolves or transfers data correctly. Do not log bearer tokens, Authorization headers, or signed blob redirect URLs.

The launcher also runs a best-effort, read-only blob-path probe after GHCR authentication and before the normal Docker pull. It resolves the immutable image's `linux/amd64` manifest, selects its largest compressed layer, captures the registry's redirect privately, logs only the redirect hostname/DNS addresses and bounded IPv4/IPv6 range-transfer timings, and never prints bearer tokens or signed redirect URLs. The probe is capped to a 64 KiB range, 1 MiB maximum response, 64 KiB/s, and 12 seconds per address family. It is diagnostic only: a missing optional host `jq`, failed token exchange, or probe timeout is logged as inconclusive and does not prevent the normal digest-pinned Docker pull. No host packages are installed and no DNS/proxy/firewall settings are changed.
