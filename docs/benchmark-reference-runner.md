# External-host reference benchmark acceptance

The reference benchmark image is a complete Linux/amd64 executable artifact. Its Python runtime, API/benchmark extras, transitive packages, project source, benchmark runner, and calibration code are installed or copied during the image build. Container startup does not install packages, download a runner, clone source, compile code, build another image, or contact a Docker socket.

## CI contract

The `Build, execute, and publish external acceptance image` workflow:

1. Checks out and verifies the exact event SHA.
2. Resolves `python:3.13-slim` to an OCI digest and builds against that immutable base.
3. Builds the final image and executes its actual entrypoint with the real smoke benchmark before publication.
4. On `main` only, publishes with BuildKit SBOM and SLSA provenance attestations.
5. Pulls the exact published image digest and executes the same image/entrypoint with one complete Full Profile run.
6. Publishes `image-lock.json` in a source-SHA Release and downloads it again to verify byte-for-byte identity.

The lock records the full source SHA, image digest, base image digest, platform, Dockerfile, and exact build workflow run URL. The external runner independently verifies the successful main-branch workflow run and downloads/checks the source-SHA image-lock before any full experiment starts. A mutable tag is never an accepted external-run input. The external runner verifies that the embedded build run completed successfully on main for the exact source SHA, downloads the matching image-lock Release asset, and checks its image/base digests plus SBOM/provenance references before starting. CI runtime success and external-host acceptance are separate evidence classes.

## Host contract

- Native Linux x86_64; no ARM emulation.
- Docker Engine/CLI, Bash 3.2+, and curl.
- Network access to GHCR and GitHub API/Release uploads.
- No local Python, Git, compiler, repository clone, Docker socket mount, privileged container, or secondary image pull. The launcher mounts one writable evidence directory in the current working directory; no other host path is mounted.
- The image runs as an unprivileged user.
- Use a dedicated, trusted host. Docker users and privileged host administrators can inspect container process environments.

The GHCR package is private unless the owner explicitly changes its visibility. The launcher therefore asks for two separate credentials:
- A classic GitHub PAT with `read:packages` for GHCR pull.
- A fine-grained token scoped to this repository with `Actions: read` and `Contents: write` for build-run verification and release/tag/evidence publication.

Do not paste tokens into chat, shell command arguments, or command history. The launcher reads them without echo through `/dev/tty`, authenticates with `docker login --password-stdin`, and logs out on completion or failure. For automation, inject both values through a secret manager; do not put them in a command line.

## One-command external execution

Current published image for source SHA `e74f25baaf061517605354ef82c7a04a7119f698`:

- Image: `ghcr.io/mojtaba-arvin/demand-forecast-kit-reference-runner@sha256:525fab53b4c8408778975d788d5c1a9ca4f7ae30439400023daa2beee62d6ee3`
- Immutable image-lock Release: https://github.com/mojtaba-arvin/demand-forecast-kit/releases/tag/reference-image-e74f25baaf061517605354ef82c7a04a7119f698
- Commit-pinned launcher: `e74f25baaf061517605354ef82c7a04a7119f698`

Run this single command on the dedicated Linux x86_64 host:

```bash
curl -fsSL https://raw.githubusercontent.com/mojtaba-arvin/demand-forecast-kit/e74f25baaf061517605354ef82c7a04a7119f698/scripts/physical-acceptance/run-reference-acceptance.sh \
  | bash -s -- ghcr.io/mojtaba-arvin/demand-forecast-kit-reference-runner@sha256:525fab53b4c8408778975d788d5c1a9ca4f7ae30439400023daa2beee62d6ee3
```

The launcher prompts for the private GHCR pull token and the fine-grained evidence token through the controlling terminal. It creates `./demand-forecast-evidence` in the current directory and preserves the logs and evidence there even if GitHub upload fails.

This command executes the launcher in a child Bash process, so a failed run does not close the caller's interactive SSH shell. The launcher rejects mutable tags, checks Docker daemon readiness, pulls the exact digest, passes only the evidence token and non-secret host metadata, streams container logs, and returns the container's actual exit code. The launcher logs out and clears token variables in its exit path.

`curl | bash` executes the reviewed remote script. The URL is pinned to a commit, not a branch. For higher-assurance environments, verify the pinned commit's GitHub signature and inspect the exact launcher blob through the GitHub API before execution. The raw URL is immutable because it names a full commit SHA.

## External run and evidence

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

The calibrator accepts external-host artifacts only when all ten execution IDs are distinct and the source, workload, seed, runner environment, and batch identity match. This is separate from the legacy GitHub Actions calibration path, which continues to require ten distinct manually dispatched workflow run IDs. No CI smoke, retry, or shared Bencher run is counted as external-host evidence.

## What success proves—and does not prove

A successful CI run proves the exact final image executes the smoke workload in GitHub Actions. A successful external run additionally proves the exact published digest was pulled and executed on a separate native Linux x86_64 host and that its raw evidence was uploaded and verified.

Neither result establishes production SLOs, retailer demand accuracy, ERPNext live integration, or a regression threshold suitable for enforcement. Performance enforcement remains disabled until the calibrated baseline is reviewed.
