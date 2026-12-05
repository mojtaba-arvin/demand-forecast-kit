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

DOCKER_CONFIG_DIR="$(mktemp -d "${TMPDIR:-/tmp}/dfk-docker-config.XXXXXX")"
chmod 700 "$DOCKER_CONFIG_DIR"
export DOCKER_CONFIG="$DOCKER_CONFIG_DIR"

log "Authenticating to GHCR using an isolated temporary Docker credential store."
printf '%s' "$GHCR_TOKEN" | docker login ghcr.io --username mojtaba-arvin --password-stdin
unset GHCR_TOKEN

PULL_ATTEMPTS=3
pull_attempt=1
pull_status=1
pulled=false
while (( pull_attempt <= PULL_ATTEMPTS )); do
  log "Pulling immutable image (attempt $pull_attempt/$PULL_ATTEMPTS): $IMAGE_REF"
  if docker pull --platform linux/amd64 "$IMAGE_REF"; then
    pulled=true
    break
  else
    pull_status=$?
  fi
  if (( pull_attempt < PULL_ATTEMPTS )); then
    delay=$((pull_attempt * 2))
    log "Image pull failed with exit code $pull_status; retrying in ${delay}s."
    sleep "$delay"
  fi
  ((pull_attempt += 1))
done
if [[ "$pulled" != true ]]; then
  log "ERROR: immutable image pull failed after $PULL_ATTEMPTS attempts (last exit code $pull_status)."
  log "Docker storage diagnostics:"
  if docker system df; then :; else log "Docker storage diagnostics unavailable."; fi
  if df -h "$PWD"; then :; else log "Host filesystem diagnostics unavailable."; fi
  exit "$pull_status"
fi

EVIDENCE_DIR="$PWD/demand-forecast-evidence"
mkdir -p "$EVIDENCE_DIR"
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
