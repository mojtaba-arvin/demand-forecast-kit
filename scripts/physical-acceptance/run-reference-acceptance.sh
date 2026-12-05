#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
set -Eeuo pipefail

fail() { printf 'ERROR: %s\n' "$*" >&2; exit 2; }
log() { printf '[%s] %s\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" "$*"; }

IMAGE_REF="${1:-}"
[[ "$IMAGE_REF" =~ ^ghcr\.io/mojtaba-arvin/demand-forecast-kit-reference-runner@sha256:[a-f0-9]{64}$ ]] \
  || fail "Pass the complete published ghcr.io image@sha256 digest; mutable tags are rejected."
command -v docker >/dev/null 2>&1 || fail "Docker CLI is required."
command -v curl >/dev/null 2>&1 || fail "curl is required."
docker info >/dev/null 2>&1 || fail "Docker daemon is unavailable."
[[ "$(id -u)" -ne 0 ]] || fail "Run the launcher as an unprivileged Linux user with Docker access."
[[ "$(uname -s)" == "Linux" ]] || fail "Native Linux is required; macOS/Windows hosts are not supported."
[[ "$(uname -m)" == "x86_64" ]] || fail "Native x86_64 is required; ARM and emulation are not supported."

GHCR_TOKEN="${GHCR_TOKEN:-}"
GH_TOKEN="${GH_TOKEN:-}"
DOCKER_CONFIG_DIR=""
cleanup() {
  status=$?
  trap - EXIT INT TERM
  [[ -z "${GHCR_TOKEN:-}" ]] || unset GHCR_TOKEN
  [[ -z "${GH_TOKEN:-}" ]] || unset GH_TOKEN
  docker logout ghcr.io >/dev/null 2>&1 || true
  if [[ -n "$DOCKER_CONFIG_DIR" ]]; then rm -rf "$DOCKER_CONFIG_DIR"; fi
  if (( status != 0 )); then log "External acceptance launcher failed with exit code $status"; fi
  exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

if ( : </dev/tty ) 2>/dev/null; then
  printf 'GHCR classic token (read:packages): ' >/dev/tty
  IFS= read -r -s GHCR_TOKEN </dev/tty || fail "Could not read GHCR token."
  printf '\n' >/dev/tty
  [[ -n "$GHCR_TOKEN" ]] || fail "GHCR token must not be empty."
  printf 'GitHub fine-grained token (repository Actions:read + Contents:write): ' >/dev/tty
  IFS= read -r -s GH_TOKEN </dev/tty || fail "Could not read evidence-upload token."
  printf '\n' >/dev/tty
  [[ -n "$GH_TOKEN" ]] || fail "Evidence-upload token must not be empty."
else
  [[ -n "${GHCR_TOKEN:-}" && -n "${GH_TOKEN:-}" ]] || fail "Non-interactive mode requires GHCR_TOKEN and GH_TOKEN to be securely injected."
fi
export GH_TOKEN
HOST_OS="$(uname -s)"
HOST_OS_RELEASE="$(sed -n 's/^PRETTY_NAME=//p' /etc/os-release | tr -d '"')"
HOST_ARCH="$(uname -m)"
DOCKER_VERSION="$(docker version --format '{{.Client.Version}}/{{.Server.Version}}' 2>/dev/null)"
[[ -n "$DOCKER_VERSION" ]] || fail "Could not read Docker client/server versions."

EVIDENCE_DIR="$PWD/demand-forecast-evidence"
PULL_DIAGNOSTICS_DIR="$EVIDENCE_DIR/launcher-diagnostics"
if ! mkdir -p "$PULL_DIAGNOSTICS_DIR" 2>/dev/null; then
  log "WARN: cannot create diagnostics directory beside the working directory; trying temporary storage."
  PULL_DIAGNOSTICS_DIR="$(mktemp -d "${TMPDIR:-/tmp}/dfk-pull-diagnostics.XXXXXX" 2>/dev/null || true)"
fi
if [[ -n "$PULL_DIAGNOSTICS_DIR" ]]; then
  log "Pull diagnostics will be saved under: $PULL_DIAGNOSTICS_DIR"
else
  log "WARN: no writable diagnostics directory is available; pull output will stream to the terminal only."
fi
DOCKER_ROOT_DIR="$(docker info --format '{{.DockerRootDir}}' 2>/dev/null || true)"
[[ -n "$DOCKER_ROOT_DIR" && -d "$DOCKER_ROOT_DIR" ]] || DOCKER_ROOT_DIR="$PWD"

log "Host preflight: os=$HOST_OS release=${HOST_OS_RELEASE:-unknown} arch=$HOST_ARCH docker=$DOCKER_VERSION"
log "Docker storage root: $DOCKER_ROOT_DIR"
if docker_info_summary="$(docker info --format 'server={{.ServerVersion}} storage_driver={{.Driver}} root={{.DockerRootDir}} os={{.OperatingSystem}} arch={{.Architecture}}' 2>/dev/null)" && [[ -n "$docker_info_summary" ]]; then
  log "Docker daemon: $docker_info_summary"
else
  log "Docker daemon summary unavailable; continuing with CLI/daemon version and filesystem probes."
fi
log "Filesystem capacity for Docker storage:"
if df -h "$DOCKER_ROOT_DIR"; then :; else log "Could not read Docker storage filesystem capacity."; fi
if df -i "$DOCKER_ROOT_DIR"; then :; else log "Could not read Docker storage filesystem inode usage."; fi
log "Docker image/container storage usage before pull:"
if docker system df; then :; else log "Docker storage usage query unavailable."; fi
log "Checking HTTPS reachability of the GHCR registry endpoint (HTTP 401 is expected without an anonymous registry token)."
if registry_probe="$(curl --silent --show-error --output /dev/null --write-out 'http_status=%{http_code} dns=%{time_namelookup}s connect=%{time_connect}s tls=%{time_appconnect}s total=%{time_total}s' --connect-timeout 10 --max-time 25 https://ghcr.io/v2/ 2>&1)"; then
  log "GHCR endpoint probe: $registry_probe"
else
  registry_probe_status=$?
  log "GHCR endpoint probe failed (curl exit $registry_probe_status): $registry_probe"
fi

DOCKER_CONFIG_DIR="$(mktemp -d "${TMPDIR:-/tmp}/dfk-docker-config.XXXXXX")"
chmod 700 "$DOCKER_CONFIG_DIR"
export DOCKER_CONFIG="$DOCKER_CONFIG_DIR"

log "Authenticating to GHCR using an isolated temporary Docker credential store."
printf '%s' "$GHCR_TOKEN" | docker login ghcr.io --username mojtaba-arvin --password-stdin

BLOB_PROBE_SCRIPT="$(dirname "$0")/probe-ghcr-blob-path.sh"
if [[ -f "$BLOB_PROBE_SCRIPT" ]]; then
  log "Starting optional, bounded GHCR blob/CDN path diagnostics before the full image pull."
  GHCR_TOKEN="$GHCR_TOKEN" bash "$BLOB_PROBE_SCRIPT" "$IMAGE_REF" || \
    log "BLOB_PROBE_INCONCLUSIVE helper_exit=$?; continuing to the normal Docker pull."
else
  log "BLOB_PROBE_SKIPPED reason=diagnostic_helper_missing"
fi
unset GHCR_TOKEN

PULL_ATTEMPTS=3
pull_attempt=1
pull_status=1
pulled=false
while (( pull_attempt <= PULL_ATTEMPTS )); do
  pull_started_epoch="$(date +%s)"
  if [[ -n "$PULL_DIAGNOSTICS_DIR" ]]; then
    pull_log="$PULL_DIAGNOSTICS_DIR/pull-attempt-$pull_attempt.log"
    log "PULL_START stage=image-pull attempt=$pull_attempt/$PULL_ATTEMPTS platform=linux/amd64 image=$IMAGE_REF log=$pull_log"
    set +e
    docker pull --platform linux/amd64 "$IMAGE_REF" 2>&1 | tee "$pull_log"
    pull_status=${PIPESTATUS[0]}
    set -e
  else
    pull_log="not-persisted"
    log "PULL_START stage=image-pull attempt=$pull_attempt/$PULL_ATTEMPTS platform=linux/amd64 image=$IMAGE_REF log=terminal-only"
    set +e
    docker pull --platform linux/amd64 "$IMAGE_REF"
    pull_status=$?
    set -e
  fi
  pull_finished_epoch="$(date +%s)"
  pull_elapsed=$((pull_finished_epoch - pull_started_epoch))
  if (( pull_status == 0 )); then
    log "PULL_SUCCESS attempt=$pull_attempt elapsed_seconds=$pull_elapsed image=$IMAGE_REF"
    pulled=true
    break
  fi

  log "PULL_FAILURE stage=image-pull attempt=$pull_attempt/$PULL_ATTEMPTS exit_code=$pull_status elapsed_seconds=$pull_elapsed log=$pull_log"
  if [[ -f "$pull_log" ]] && grep -Eqi 'no space left on device|disk quota exceeded|write.*no space' "$pull_log"; then
    log "PULL_DIAGNOSIS=storage_exhaustion: Docker reported insufficient disk space or quota."
  elif [[ -f "$pull_log" ]] && grep -Eqi 'unauthorized|authentication required|denied:|requested access to the resource is denied' "$pull_log"; then
    log "PULL_DIAGNOSIS=registry_auth_or_permission: verify package access and the read:packages token; this is not classified as a transport interruption."
  elif [[ -f "$pull_log" ]] && grep -Eqi 'unexpected EOF|connection reset|connection aborted|TLS handshake timeout|i/o timeout|context deadline exceeded|unexpected network error' "$pull_log"; then
    log "PULL_DIAGNOSIS=interrupted_transfer: the registry/blob response ended or timed out unexpectedly. Possible causes include network/proxy interruption, registry/CDN path instability, or a Docker daemon transfer interruption. The client log alone cannot identify the exact cause."
  else
    log "PULL_DIAGNOSIS=unclassified: inspect the streamed Docker output; no root cause is inferred."
  fi

  if (( pull_attempt < PULL_ATTEMPTS )); then
    delay=$((pull_attempt * 2))
    log "PULL_RETRY scheduled=true delay_seconds=$delay next_attempt=$((pull_attempt + 1))/$PULL_ATTEMPTS"
    sleep "$delay"
  fi
  ((pull_attempt += 1))
done
if [[ "$pulled" != true ]]; then
  log "PULL_EXHAUSTED stage=image-pull attempts=$PULL_ATTEMPTS last_exit_code=$pull_status"
  if [[ -n "$PULL_DIAGNOSTICS_DIR" ]]; then
    log "Pull logs preserved in: $PULL_DIAGNOSTICS_DIR"
  else
    log "Pull logs were streamed to the terminal only because no writable diagnostics directory was available."
  fi
  log "Docker daemon/storage diagnostics after failed pull:"
  if docker_info_summary="$(docker info --format 'server={{.ServerVersion}} storage_driver={{.Driver}} root={{.DockerRootDir}} os={{.OperatingSystem}} arch={{.Architecture}}' 2>/dev/null)" && [[ -n "$docker_info_summary" ]]; then
    log "Docker daemon: $docker_info_summary"
  else
    log "Docker daemon summary unavailable."
  fi
  if docker system df; then :; else log "Docker storage usage query unavailable."; fi
  if df -h "$DOCKER_ROOT_DIR"; then :; else log "Docker storage filesystem capacity unavailable."; fi
  if df -i "$DOCKER_ROOT_DIR"; then :; else log "Docker storage filesystem inode usage unavailable."; fi
  log "No container was started; external benchmark/acceptance did not run."
  exit "$pull_status"
fi
log "Starting external acceptance; live logs follow. Local evidence directory: $EVIDENCE_DIR"
set +e
docker run --rm --init --platform linux/amd64 \
  --read-only \
  --tmpfs /tmp:rw,nosuid,nodev,noexec,size=2g \
  --cap-drop ALL \
  --security-opt no-new-privileges \
  --user "$(id -u):$(id -g)" \
  --volume "$EVIDENCE_DIR:/work/evidence" \
  --env GH_TOKEN \
  --env IMAGE_REF="$IMAGE_REF" \
  --env ACCEPTANCE_STARTED_AT="$(date -u '+%Y-%m-%dT%H:%M:%SZ')" \
  --env "HOST_OS=$HOST_OS" \
  --env "HOST_OS_RELEASE=$HOST_OS_RELEASE" \
  --env "HOST_ARCH=$HOST_ARCH" \
  --env "DOCKER_VERSION=$DOCKER_VERSION" \
  "$IMAGE_REF"
status=$?
set -e

docker logout ghcr.io >/dev/null 2>&1 || true
unset GH_TOKEN
if (( status != 0 )); then
  log "Container reported failure/incomplete acceptance (exit $status)."
  exit "$status"
fi
log "External acceptance and evidence publication completed successfully."
