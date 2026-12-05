#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
#
# Best-effort, read-only GHCR data-plane probe. Never prints bearer tokens or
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
if [[ "$BLOB_URL" == *'"'* || "$BLOB_URL" == *'\\'* || "$BLOB_URL" == *$'\n'* ]]; then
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
