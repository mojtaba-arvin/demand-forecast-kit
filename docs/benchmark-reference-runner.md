# Reference benchmark runner runbook

Issue #31 is a measurement task, not a code-only task. Calibration requires ten independent Full Profile workflow runs on one stable Linux x86_64 self-hosted runner. GitHub-hosted and shared Bencher runners are not substitutes.

## Recommended: prebuilt Docker image and one-shot runner

The repository provides \`bench/reference-runner.Dockerfile\` and
\`bench/reference-runner-entrypoint.sh\`. The image contains the pinned GitHub
Actions runner, its system dependencies, Docker CLI, GitHub CLI, Python, and the
benchmark calibrator. These are installed while the image is built and
published by \`.github/workflows/publish-reference-runner.yml\`; the running
container does not download or install packages.

The image is published to:

\`\`\`text
ghcr.io/mojtaba-arvin/demand-forecast-kit-reference-runner:latest
\`\`\`

The publish workflow also emits an immutable \`sha-<commit>\` tag. After the
first successful publish, make the GitHub Container Registry package public
once in the package settings if it was created private. The physical host can
then pull it without a registry login.

The host needs only Docker Engine and outbound HTTPS access. It does not need
Python, Git, the GitHub Actions runner package, or a repository clone. The
container uses the host Docker socket to build/run the isolated benchmark image;
therefore use a dedicated physical Linux x86_64 host, not a shared or production
server. Do not run unrelated workloads during the batch.

### Token

Create a fine-grained GitHub token restricted to
\`mojtaba-arvin/demand-forecast-kit\` with:

- **Administration: Read and write** — temporary runner registration/removal.
- **Actions: Read and write** — workflow dispatch and run inspection.
- **Contents: Read and write** — immutable tag and draft Release assets.

The token is passed only to the orchestrator. It is explicitly removed from the
environment inherited by the GitHub Actions runner process. Do not put it in
the repository, issue comments, command history, or logs.

### One command on the dedicated Linux x86_64 host

This command pulls the already-built image and runs the ten-run batch. It does
not clone the repository, build an image, or install dependencies on the host
or after the image starts.

\`\`\`bash
(
  set -euo pipefail
  read -s -p "GitHub fine-grained token: " GH_TOKEN
  printf '\n'
  docker pull ghcr.io/mojtaba-arvin/demand-forecast-kit-reference-runner:latest
  docker run --rm --init \
    --name demand-forecast-reference-batch \
    --platform linux/amd64 \
    --volume /var/run/docker.sock:/var/run/docker.sock \
    --env GH_TOKEN \
    --env GITHUB_REPOSITORY=mojtaba-arvin/demand-forecast-kit \
    --env BENCHMARK_SOURCE_REF=main \
    ghcr.io/mojtaba-arvin/demand-forecast-kit-reference-runner:latest
)
\`\`\`

The batch intentionally fixes the number of independent workflow runs at ten.
Each run uses \`profile=full\`, five within-run repetitions, the same immutable
source tag, and the same runner identity. The workflow uploads
\`performance-run-<run-id>-<attempt>.json\` to the draft Release. The orchestrator
accepts the batch only if all ten distinct workflow run IDs completed
successfully on the frozen SHA and the calibrator accepts all ten artifacts.

### Release output

On success, the published prerelease contains:

- Ten independent \`performance-run-*.json\` artifacts.
- \`calibrated-baseline.json\`, with per-workload median, within-run dispersion,
  between-run dispersion and calibrated regression tolerance.
- \`runner-batch-summary.json\`, with source SHA, runner identity/version and
  the ten GitHub workflow run IDs.

The calibrator uses the predeclared method in
[the benchmarking protocol](benchmarking-protocol.md#performance-baseline-calibration):
median run-level measurements and per-workload tolerance
\`max(5%, 3 × between-run robust sigma / baseline median)\`. A 5% threshold is
used only where measured noise supports it. Environment, source, workload,
seed, workflow and runner mismatches fail closed. No gate is enabled by this
batch; the baseline must be reviewed before enforcement is proposed.

If any run fails, the image exits non-zero and retains the draft Release and
its diagnostic assets. Do not delete the draft; inspect the failed run and
repair the cause before creating a new batch/tag.

## Manual fallback

If you prefer to manage the Actions runner yourself, install the official
GitHub Actions runner on the dedicated Linux x86_64 host, register it with the
\`demand-forecast-reference\` label, and keep it online. The benchmark workflow
builds \`bench/reference.Dockerfile\` from the exact source SHA and executes the
offline workloads with container networking disabled.

Freeze the exact source revision in a new immutable tag and create a draft
Release for that tag. Never move or reuse an existing benchmark tag. Dispatch
ten separate runs:

\`\`\`bash
for i in {1..10}; do
  gh workflow run performance-benchmarks.yml \
    --repo mojtaba-arvin/demand-forecast-kit \
    --ref YOUR_IMMUTABLE_TAG \
    -f profile=full -f repeats=5 \
    -f runner_class=reference-self-hosted \
    -f release_tag=YOUR_IMMUTABLE_TAG
done
\`\`\`

Confirm all ten runs use the exact same tag SHA and reference runner. Retries,
multiple repeats inside one workflow run, GitHub-hosted runs and shared Bencher
runs do not count as independent calibration artifacts.

## Closure criteria

Close #123 only after the stable runner identity and ten successful distinct
workflow runs are evidenced. Close #31 only after the ten artifacts pass the
calibrator, the generated baseline is reviewed, and the regression comparison
is verified on the same environment. Keep performance enforcement disabled
until that evidence exists.
