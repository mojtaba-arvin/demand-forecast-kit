# Bencher Free Bare Metal

The performance workflow supports a manual `bencher-free` runner class.

## Setup

- Configure repository Actions secret `BENCHER_API_KEY` with the Bencher **project-scoped** API key for project `demand-forecast-kit`.
- No separate registry secret is required. The same project key authenticates Docker to `registry.bencher.dev` using project slug `demand-forecast-kit` as the username.
- The workflow builds an immutable image tagged with the dispatched source SHA and submits BMF v1 results.

## Run

1. Merge the benchmark harness and Bencher integration.
2. Freeze the exact `main` commit and create a new immutable Git tag for that SHA.
3. In GitHub Actions, open **Reproducible performance benchmarks** and select **Run workflow**.
4. Set the ref to the immutable tag, choose `bencher-free`, choose `full`, and set repeats to at least 3.
5. Each dispatch creates a distinct GitHub workflow run and Bencher report. Repeat only when collecting a separately identified run.

## Evidence boundary

Bencher Free's `intel-v1` spec provides 4 vCPUs and 48 GiB RAM in a shared pool with a five-minute per-job limit and one concurrent Bare Metal job. The benchmark image and source SHA are immutable, and the runner fingerprint is reported.

The shared pool does **not** expose a pinned physical-host identity. Therefore these reports are useful for shared-pool trend/variance exploration, but they do not satisfy Issue #123's ten-run requirement for one dedicated self-hosted runner labelled `demand-forecast-reference`. Do not count them as accepted calibration runs or enable regression thresholds from them.

Performance enforcement remains disabled until the dedicated-runner calibration acceptance criteria are met.
