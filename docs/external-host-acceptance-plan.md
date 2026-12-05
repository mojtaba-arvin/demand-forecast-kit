# External-host acceptance plan

## Experiment
- Repository: mojtaba-arvin/demand-forecast-kit; issues #123 and #31.
- Ten independent full-profile benchmark processes, five within-run repetitions.
- CI proves the exact final image executes the real smoke workload. A separate Linux x86_64 host proves registry pull, host-kernel/CPU behavior, live logs, exit semantics, and durable evidence upload.
- External execution does not establish production SLOs, retailer accuracy, ERPNext correctness, or multi-host reproducibility.

## Host contract
- Linux x86_64 native execution; Docker Engine/CLI, Bash 3.2+, curl.
- Network: GHCR and GitHub API/release uploads.
- No host project packages, source checkout, Docker socket, privileged container, compiler, or secondary image pulls. One writable host directory is mounted only for durable evidence.
- Image supports linux/amd64 only.

## Image contract
- Dockerfile: bench/reference-runner.Dockerfile.
- Python 3.13, project API/benchmark extras, Polars, StatsForecast, FastExcel, and transitive dependencies installed in build layers.
- Complete source tree and experiment scripts copied at build time.
- Entrypoint: /opt/dfk/bench/external_acceptance.py.
- Runtime package installation, source checkout, compilation, image build, and secondary image pull are forbidden.
- Source SHA embedded at /opt/dfk/SOURCE_REVISION and OCI revision label.

## Immutable publication and launcher
- Registry: ghcr.io/mojtaba-arvin/demand-forecast-kit-reference-runner.
- External input must be the full image@sha256 digest in image-lock.json; tags are rejected.
- Lock, SBOM, and provenance are source-SHA GitHub Release assets.
- Base image tag is resolved to an OCI digest by CI.
- Launcher: scripts/physical-acceptance/run-reference-acceptance.sh, fetched from a reviewed commit-pinned raw URL.
- Separate hidden credentials: classic GHCR read:packages token; fine-grained repository Actions:read + Contents:write token. Never paste tokens into chat.
- Launcher uses docker login --password-stdin, validates digest, logs out, cleans variables, and preserves the parent shell. Docker environment variables are inspectable by privileged host users; use a trusted dedicated host.

## Runtime and evidence
- Ten separate full-profile executions with distinct UUIDs, identical source/image/workload/host identity.
- UTC timestamped live logs; 24-hour default timeout; interruption/failure returns nonzero.
- Evidence includes ten raw JSON reports, combined log, calibrated baseline, batch summary, manifest, SHA256SUMS, source SHA, image digest, build run, external run ID, host OS/kernel/architecture and Docker version.
- Upload a unique external-acceptance-<run-id>.tar.gz plus manifest/checksums to a source-specific GitHub Release. Verify uploaded asset state and byte size.
- Secrets and environment dumps are forbidden in evidence.

## CI matrix
| Check | Exact image | Exact SHA | Required |
|---|---:|---:|---|
| Source tests | n/a | yes | pass |
| Build | yes | yes | pass |
| Runtime | yes | yes | actual smoke benchmark through real entrypoint |
| Embedded source/dependency checks | yes | yes | pass |
| Launcher mock tests | n/a | launcher SHA | success and failure paths |
| SBOM/provenance/lock | published image | yes | release assets verified |

## Completion gate
External acceptance remains pending until a separate Linux x86_64 host executes the exact published digest and GitHub reports the evidence assets uploaded and verified. CI and external-host proof must be reported separately.
