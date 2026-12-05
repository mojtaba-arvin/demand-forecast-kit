#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
set -Eeuo pipefail
umask 077

REPO="${GITHUB_REPOSITORY:-mojtaba-arvin/demand-forecast-kit}"
API="https://api.github.com/repos/${REPO}"
RUNS="${BENCHMARK_RUNS:-10}"
REPEATS="${BENCHMARK_REPEATS:-5}"
SOURCE_REF="${BENCHMARK_SOURCE_REF:-main}"
TIMEOUT="${BENCHMARK_TIMEOUT_SECONDS:-86400}"
RUNNER_DIR="/opt/actions-runner"
ARTIFACT_DIR="/opt/dfk/artifacts"
RUNNER_NAME="dfk-reference-$(date -u +%Y%m%d%H%M%S)-$$"
RUNNER_PID=""
RUNNER_TOKEN=""
RELEASE_ID=""
TAG=""
START_EPOCH="$(date -u +%s)"

fail() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
api() {
  curl --fail-with-body --silent --show-error \
    --header "Accept: application/vnd.github+json" \
    --header "Authorization: Bearer ${GH_TOKEN}" \
    --header "X-GitHub-Api-Version: 2022-11-28" "$@"
}
runner_registration_token() {
  api --request POST "${API}/actions/runners/registration-token" | jq -er '.token'
}
cleanup() {
  set +e
  if [[ -n "${RUNNER_PID}" ]]; then
    kill -TERM "${RUNNER_PID}" 2>/dev/null
    wait "${RUNNER_PID}" 2>/dev/null
  fi
  if [[ -x "${RUNNER_DIR}/config.sh" && -n "${GH_TOKEN:-}" ]]; then
    REMOVE_TOKEN="$(api --request POST "${API}/actions/runners/remove-token" 2>/dev/null | jq -er '.token' 2>/dev/null)"
    if [[ -n "${REMOVE_TOKEN}" ]]; then
      runuser -u runner -- "${RUNNER_DIR}/config.sh" remove --unattended --token "${REMOVE_TOKEN}" >/dev/null 2>&1
    fi
  fi
}
trap cleanup EXIT INT TERM

[[ "$(id -u)" -eq 0 ]] || fail "Run this container as root; the entrypoint drops to the unprivileged runner account."
[[ -n "${GH_TOKEN:-}" ]] || fail "Set GH_TOKEN to a fine-grained token with repository Administration:write, Actions:write, and Contents:write."
[[ "$RUNS" =~ ^[0-9]+$ ]] && (( RUNS == 10 )) || fail "BENCHMARK_RUNS is fixed at 10 to satisfy Issue #31/#123 independence requirements."
[[ "$REPEATS" =~ ^[0-9]+$ ]] && (( REPEATS >= 3 )) || fail "BENCHMARK_REPEATS must be >= 3."
[[ -S /var/run/docker.sock ]] || fail "Mount the dedicated Linux host Docker socket at /var/run/docker.sock."
[[ "$(uname -m)" == "x86_64" ]] || fail "A physical Linux x86_64 host is required; emulation/ARM is not a reference runner."

SOCKET_GID="$(stat -c '%g' /var/run/docker.sock)"
if ! getent group "$SOCKET_GID" >/dev/null; then groupadd --gid "$SOCKET_GID" hostdocker; fi
usermod -aG "$SOCKET_GID" runner

printf 'Checking source revision: %s\n' "$SOURCE_REF"
SOURCE_SHA="$(api "${API}/commits/${SOURCE_REF}" | jq -er '.sha')"
SHORT_SHA="${SOURCE_SHA:0:8}"
TAG="benchmark-reference-$(date -u +%Y%m%d%H%M%S)-${SHORT_SHA}"

if api "${API}/git/ref/tags/${TAG}" >/dev/null 2>&1; then
  fail "Immutable benchmark tag already exists: ${TAG}; refusing to move or reuse it."
fi
api --request POST "${API}/git/refs" \
  --data "$(jq -nc --arg ref "refs/tags/${TAG}" --arg sha "$SOURCE_SHA" '{ref:$ref,sha:$sha}')" >/dev/null

RELEASE_JSON="$(api --request POST "${API}/releases" \
  --data "$(jq -nc --arg tag "$TAG" --arg name "Reference performance baseline ${SHORT_SHA}" \
    --arg body "Ten independent full-profile runs on one dedicated Linux x86_64 host. Source: ${SOURCE_SHA}. This release remains draft until all runs and variance-aware calibration pass." \
    '{tag_name:$tag,name:$name,body:$body,draft:true,prerelease:true}')")"
RELEASE_ID="$(printf '%s' "$RELEASE_JSON" | jq -er '.id')"

printf 'Frozen source SHA: %s\nBenchmark release: %s (draft)\n' "$SOURCE_SHA" "$TAG"

RUNNER_RELEASE="$(curl --fail-with-body --silent --show-error \
  https://api.github.com/repos/actions/runner/releases/latest)"
RUNNER_TAG="$(printf '%s' "$RUNNER_RELEASE" | jq -er '.tag_name')"
RUNNER_URL="$(printf '%s' "$RUNNER_RELEASE" | jq -er \
  '[.assets[] | select(.name | test("^actions-runner-linux-x64-[0-9.]+\\.tar\\.gz$"))][0].browser_download_url')"
curl --fail-with-body --location --silent --show-error "$RUNNER_URL" \
  --output /tmp/actions-runner.tar.gz
tar -xzf /tmp/actions-runner.tar.gz -C "$RUNNER_DIR"
rm -f /tmp/actions-runner.tar.gz
"${RUNNER_DIR}/bin/installdependencies.sh"

RUNNER_TOKEN="$(runner_registration_token)"
runuser -u runner -- "${RUNNER_DIR}/config.sh" \
  --url "https://github.com/${REPO}" \
  --token "$RUNNER_TOKEN" \
  --name "$RUNNER_NAME" \
  --labels demand-forecast-reference \
  --work "_work" \
  --unattended \
  --disableupdate
unset RUNNER_TOKEN

printf 'Starting temporary reference runner: %s\n' "$RUNNER_NAME"
runuser -u runner -- env -u GH_TOKEN "${RUNNER_DIR}/run.sh" &
RUNNER_PID=$!

for i in $(seq 1 60); do
  if ! kill -0 "$RUNNER_PID" 2>/dev/null; then fail "GitHub Actions runner exited before the batch started."; fi
  ONLINE="$(api "${API}/actions/runners?per_page=100" | jq --arg name "$RUNNER_NAME" '[.runners[] | select(.name==$name and .status=="online")] | length')"
  [[ "$ONLINE" == "1" ]] && break
  sleep 5
done
[[ "${ONLINE:-0}" == "1" ]] || fail "Runner did not become online."

export GH_TOKEN
for i in $(seq 1 "$RUNS"); do
  printf 'Dispatching independent full-profile run %s/%s\n' "$i" "$RUNS"
  gh workflow run performance-benchmarks.yml \
    --repo "$REPO" --ref "$TAG" \
    -f profile=full -f repeats="$REPEATS" \
    -f runner_class=reference-self-hosted -f release_tag="$TAG"
done

DEADLINE=$(( START_EPOCH + TIMEOUT ))
while true; do
  if ! kill -0 "$RUNNER_PID" 2>/dev/null; then fail "Reference runner exited during the batch; draft release retained."; fi
  RUN_JSON="$(gh run list --repo "$REPO" --workflow performance-benchmarks.yml \
    --event workflow_dispatch --branch "$TAG" --limit 100 \
    --json databaseId,headSha,status,conclusion)"
  COUNT="$(printf '%s' "$RUN_JSON" | jq --arg sha "$SOURCE_SHA" '[.[] | select(.headSha==$sha)] | length')"
  COMPLETED="$(printf '%s' "$RUN_JSON" | jq --arg sha "$SOURCE_SHA" '[.[] | select(.headSha==$sha and .status=="completed")] | length')"
  printf 'Runs created: %s/%s; completed: %s/%s\n' "$COUNT" "$RUNS" "$COMPLETED" "$RUNS"
  if (( COUNT >= RUNS && COMPLETED >= RUNS )); then break; fi
  (( $(date -u +%s) < DEADLINE )) || fail "Timed out waiting for benchmark runs; draft release retained for diagnosis."
  sleep 30
done

SUCCESS="$(printf '%s' "$RUN_JSON" | jq --arg sha "$SOURCE_SHA" '[.[] | select(.headSha==$sha and .status=="completed" and .conclusion=="success")] | length')"
UNIQUE="$(printf '%s' "$RUN_JSON" | jq --arg sha "$SOURCE_SHA" '[.[] | select(.headSha==$sha) | .databaseId] | unique | length')"
[[ "$SUCCESS" == "$RUNS" && "$UNIQUE" == "$RUNS" ]] || fail "Expected ten distinct successful runs on the frozen SHA; got success=$SUCCESS unique=$UNIQUE. Draft release retained."

mkdir -p "$ARTIFACT_DIR"
gh release download "$TAG" --repo "$REPO" --pattern 'performance-run-*.json' --dir "$ARTIFACT_DIR"
shopt -s nullglob
FILES=( "$ARTIFACT_DIR"/performance-run-*.json )
(( ${#FILES[@]} == RUNS )) || fail "Expected exactly ten release assets; found ${#FILES[@]}."
python3 /opt/dfk/bench/calibrate_baseline.py "${FILES[@]}" \
  --minimum-runs 10 --minimum-tolerance 0.05 --sigma-multiplier 3 \
  --output "$ARTIFACT_DIR/calibrated-baseline.json"

printf '%s' "$RUN_JSON" | jq --arg sha "$SOURCE_SHA" --arg tag "$TAG" \
  --arg runner "$RUNNER_NAME" --arg runner_version "$RUNNER_TAG" \
  '{tag:$tag,source_sha:$sha,runner_name:$runner,runner_version:$runner_version,workflow_runs:[.[] | select(.headSha==$sha) | {databaseId,headSha,status,conclusion}]}' \
  > "$ARTIFACT_DIR/runner-batch-summary.json"

gh release upload "$TAG" "$ARTIFACT_DIR/calibrated-baseline.json" \
  "$ARTIFACT_DIR/runner-batch-summary.json" --repo "$REPO"
api --request PATCH "${API}/releases/${RELEASE_ID}" \
  --data '{"draft":false,"prerelease":true}' >/dev/null

printf '\nSUCCESS: ten independent full-profile runs calibrated.\n'
printf 'Published release: https://github.com/%s/releases/tag/%s\n' "$REPO" "$TAG"
