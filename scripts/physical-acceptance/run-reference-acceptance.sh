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

if [[ -t 0 || -t 1 || -t 2 ]] && [[ -r /dev/tty && -w /dev/tty ]]; then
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
proxy_env_configured=false
if [[ -n "${HTTP_PROXY:-}${HTTPS_PROXY:-}${ALL_PROXY:-}${http_proxy:-}${https_proxy:-}${all_proxy:-}" ]]; then
  proxy_env_configured=true
fi
daemon_proxy_configured=false
if docker info 2>/dev/null | grep -Eqi '^[[:space:]]+(HTTP Proxy|HTTPS Proxy):[[:space:]]*[^[:space:]]'; then
  daemon_proxy_configured=true
fi
log "Network proxy presence: environment=$proxy_env_configured docker_daemon=$daemon_proxy_configured (proxy values are intentionally redacted)."
if command -v getent >/dev/null 2>&1; then
  registry_dns_addresses="$(getent ahosts ghcr.io 2>/dev/null | awk '{print $1}' | sort -u | head -n 8 | paste -sd, - || true)"
  log "GHCR registry DNS addresses: ${registry_dns_addresses:-unresolved}"
else
  log "GHCR registry DNS lookup: getent unavailable; curl timing probe will report resolver outcome."
fi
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

log "Starting optional, bounded GHCR blob/CDN path diagnostics before the full image pull."
if GHCR_TOKEN="$GHCR_TOKEN" bash -s -- "$IMAGE_REF" <<'DFK_BLOB_PROBE'
# signed redirect URLs. This is diagnostic only and never blocks the real pull.
set -Eeuo pipefail
umask 077

log() { printf '[%s] %s\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" "$*"; }

IMAGE_REF="${1:-}"
GHCR_TOKEN="${GHCR_TOKEN:-}"
[[ -n "$IMAGE_REF" && -n "$GHCR_TOKEN" ]] || {
  log "BLOB_PROBE_SKIPPED reason=missing_image_or_registry_credential"
  exit 0
}
command -v curl >/dev/null 2>&1 || {
  log "BLOB_PROBE_SKIPPED reason=curl_unavailable"
  exit 0
}
command -v jq >/dev/null 2>&1 || {
  log "BLOB_PROBE_SKIPPED reason=jq_unavailable; registry endpoint and Docker pull diagnostics remain available"
  exit 0
}

IMAGE_NAME="${IMAGE_REF%@*}"
IMAGE_DIGEST="${IMAGE_REF##*@}"
[[ "$IMAGE_NAME" == "ghcr.io/mojtaba-arvin/demand-forecast-kit-reference-runner" ]] || {
  log "BLOB_PROBE_SKIPPED reason=unexpected_image_name"
  exit 0
}
[[ "$IMAGE_DIGEST" =~ ^sha256:[a-f0-9]{64}$ ]] || {
  log "BLOB_PROBE_SKIPPED reason=invalid_image_digest"
  exit 0
}

TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/dfk-blob-probe.XXXXXX" 2>/dev/null || true)"
[[ -n "$TMP_DIR" && -d "$TMP_DIR" ]] || {
  log "BLOB_PROBE_SKIPPED reason=no_private_temporary_storage"
  exit 0
}
chmod 700 "$TMP_DIR"
cleanup() {
  unset GHCR_TOKEN REGISTRY_TOKEN TOKEN_JSON BLOB_URL
  rm -rf "$TMP_DIR"
}
trap cleanup EXIT

log "BLOB_PROBE_START image_digest=$IMAGE_DIGEST platform=linux/amd64"
TOKEN_JSON="$(
  printf 'user = "mojtaba-arvin:%s"\n' "$GHCR_TOKEN" |
    curl --config - --silent --show-error --fail \
      --connect-timeout 8 --max-time 20 \
      'https://ghcr.io/token?service=ghcr.io&scope=repository:mojtaba-arvin/demand-forecast-kit-reference-runner:pull' \
      2>"$TMP_DIR/token.err" || true
)"
unset GHCR_TOKEN
REGISTRY_TOKEN="$(printf '%s' "$TOKEN_JSON" | jq -r '.token // .access_token // empty' 2>/dev/null || true)"
unset TOKEN_JSON
if [[ -z "$REGISTRY_TOKEN" ]]; then
  log "BLOB_PROBE_INCONCLUSIVE stage=registry_token curl_error=$(test -s "$TMP_DIR/token.err" && echo yes || echo no); package access or token exchange may be unavailable"
  exit 0
fi

ACCEPT_HEADER='application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json, application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json'
manifest_metrics="$(
  curl --config <(printf 'header = "Authorization: Bearer %s"\nheader = "Accept: %s"\n' "$REGISTRY_TOKEN" "$ACCEPT_HEADER") \
    --silent --show-error --fail --connect-timeout 8 --max-time 20 \
    --output "$TMP_DIR/image-manifest.json" \
    --write-out 'http_status=%{http_code} remote_ip=%{remote_ip} dns=%{time_namelookup}s connect=%{time_connect}s tls=%{time_appconnect}s first_byte=%{time_starttransfer}s total=%{time_total}s' \
    "https://ghcr.io/v2/mojtaba-arvin/demand-forecast-kit-reference-runner/manifests/$IMAGE_DIGEST" \
    2>"$TMP_DIR/manifest.err" || true
)"
if [[ ! -s "$TMP_DIR/image-manifest.json" ]]; then
  log "BLOB_PROBE_INCONCLUSIVE stage=manifest metrics=${manifest_metrics:-unavailable}; curl_error=$(test -s "$TMP_DIR/manifest.err" && echo yes || echo no)"
  exit 0
fi
log "REGISTRY_MANIFEST_PROBE $manifest_metrics"

if jq -e '(.layers | type == "array")' "$TMP_DIR/image-manifest.json" >/dev/null 2>&1; then
  cp "$TMP_DIR/image-manifest.json" "$TMP_DIR/platform-manifest.json"
else
  platform_digest="$(
    jq -er '[.manifests[] | select(.platform.os == "linux" and .platform.architecture == "amd64") | .digest] | if length == 1 then .[0] else empty end' \
      "$TMP_DIR/image-manifest.json" 2>/dev/null || true
  )"
  if [[ ! "$platform_digest" =~ ^sha256:[a-f0-9]{64}$ ]]; then
    log "BLOB_PROBE_INCONCLUSIVE stage=platform_manifest reason=linux_amd64_descriptor_not_unique"
    exit 0
  fi
  platform_metrics="$(
    curl --config <(printf 'header = "Authorization: Bearer %s"\nheader = "Accept: %s"\n' "$REGISTRY_TOKEN" "$ACCEPT_HEADER") \
      --silent --show-error --fail --connect-timeout 8 --max-time 20 \
      --output "$TMP_DIR/platform-manifest.json" \
      --write-out 'http_status=%{http_code} remote_ip=%{remote_ip} dns=%{time_namelookup}s connect=%{time_connect}s tls=%{time_appconnect}s total=%{time_total}s' \
      "https://ghcr.io/v2/mojtaba-arvin/demand-forecast-kit-reference-runner/manifests/$platform_digest" \
      2>"$TMP_DIR/platform-manifest.err" || true
  )"
  if [[ ! -s "$TMP_DIR/platform-manifest.json" ]]; then
    log "BLOB_PROBE_INCONCLUSIVE stage=platform_manifest metrics=${platform_metrics:-unavailable}"
    exit 0
  fi
  log "PLATFORM_MANIFEST_PROBE digest=$platform_digest $platform_metrics"
fi

LAYER_DIGEST="$(jq -er '.layers | max_by(.size) | .digest' "$TMP_DIR/platform-manifest.json" 2>/dev/null || true)"
LAYER_SIZE="$(jq -er '.layers | max_by(.size) | .size' "$TMP_DIR/platform-manifest.json" 2>/dev/null || true)"
if [[ ! "$LAYER_DIGEST" =~ ^sha256:[a-f0-9]{64}$ || ! "$LAYER_SIZE" =~ ^[0-9]+$ ]]; then
  log "BLOB_PROBE_INCONCLUSIVE stage=layer_selection reason=manifest_has_no_valid_layers"
  exit 0
fi
log "BLOB_TARGET largest_compressed_layer=$LAYER_DIGEST compressed_bytes=$LAYER_SIZE"

registry_blob_metrics="$(
  curl --config <(printf 'header = "Authorization: Bearer %s"\n' "$REGISTRY_TOKEN") \
    --silent --show-error --connect-timeout 8 --max-time 20 \
    --dump-header "$TMP_DIR/redirect.headers" --output /dev/null \
    --write-out 'http_status=%{http_code} remote_ip=%{remote_ip} dns=%{time_namelookup}s connect=%{time_connect}s tls=%{time_appconnect}s total=%{time_total}s' \
    "https://ghcr.io/v2/mojtaba-arvin/demand-forecast-kit-reference-runner/blobs/$LAYER_DIGEST" \
    2>"$TMP_DIR/blob-redirect.err" || true
)"
BLOB_URL="$(awk 'tolower($0) ~ /^location:/ { sub(/^[^:]*:[[:space:]]*/, ""); sub(/\r$/, ""); value=$0 } END { print value }' "$TMP_DIR/redirect.headers" 2>/dev/null || true)"
if [[ -z "$BLOB_URL" ]]; then
  log "BLOB_REDIRECT_PROBE $registry_blob_metrics"
  log "BLOB_PROBE_INCONCLUSIVE stage=blob_redirect reason=no_redirect_location curl_error=$(test -s "$TMP_DIR/blob-redirect.err" && echo yes || echo no)"
  exit 0
fi
if [[ "$BLOB_URL" == *'"'* || "$BLOB_URL" == *'\\'* || "$BLOB_URL" == *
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
\n'* ]]; then
  log "BLOB_PROBE_INCONCLUSIVE stage=blob_redirect reason=unsafe_redirect_url_encoding"
  exit 0
fi
BLOB_HOST="$(printf '%s' "$BLOB_URL" | sed -E 's#^[A-Za-z][A-Za-z0-9+.-]*://([^/:?]+).*#\1#')"
if [[ -z "$BLOB_HOST" || "$BLOB_HOST" == "$BLOB_URL" ]]; then
  log "BLOB_PROBE_INCONCLUSIVE stage=blob_redirect reason=redirect_host_unparseable"
  exit 0
fi
log "BLOB_REDIRECT_PROBE $registry_blob_metrics"
if command -v getent >/dev/null 2>&1; then
  dns_addresses="$(getent ahosts "$BLOB_HOST" 2>/dev/null | awk '{print $1}' | sort -u | head -n 8 | paste -sd, - || true)"
  log "BLOB_HOST_DNS hostname=$BLOB_HOST addresses=${dns_addresses:-unresolved}"
else
  log "BLOB_HOST_DNS hostname=$BLOB_HOST resolver=getent_unavailable"
fi

for family in ipv4 ipv6; do
  family_flag="--ipv4"
  [[ "$family" != "ipv6" ]] || family_flag="--ipv6"
  if blob_metrics="$(
    printf 'url = "%s"\n' "$BLOB_URL" |
      curl --config - "$family_flag" --silent --show-error --fail --location \
        --range 0-65535 --max-filesize 1048576 --limit-rate 65536 \
        --connect-timeout 8 --max-time 12 \
        --dump-header "$TMP_DIR/blob-$family.headers" --output /dev/null \
        --write-out 'http_status=%{http_code} remote_ip=%{remote_ip} downloaded=%{size_download} dns=%{time_namelookup}s connect=%{time_connect}s tls=%{time_appconnect}s first_byte=%{time_starttransfer}s total=%{time_total}s' \
        2>"$TMP_DIR/blob-$family.err"
  )"; then
    log "BLOB_RANGE_PROBE family=$family result=completed $blob_metrics"
  else
    probe_status=$?
    log "BLOB_RANGE_PROBE family=$family result=failed curl_exit=$probe_status metrics=${blob_metrics:-unavailable}; stderr_redacted=yes"
  fi
done

log "BLOB_PROBE_COMPLETE note=range_probe_is_bounded_and_does_not_download_the_full_layer"
exit 0
DFK_BLOB_PROBE
then
  :
else
  blob_probe_status=$?
  log "BLOB_PROBE_INCONCLUSIVE helper_exit=$blob_probe_status; continuing to the normal Docker pull."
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
