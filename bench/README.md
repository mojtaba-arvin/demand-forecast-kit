No performance target has been measured or achieved yet.

Every benchmark must publish hardware and operating system, Python and dependency versions, data shape and dtypes, generation seed, warm-up policy, repetition count, exact command, source revision, elapsed-time artifact, and peak-memory artifact.

The engineering brief's targets are design goals only. Do not place performance numbers in README or release notes until CI artifacts support them. Benchmark data must be synthetic or separately licensed and locked.


## Baseline calibration

Run `full` only on the dedicated `demand-forecast-reference` self-hosted runner when collecting calibration evidence. Each workflow run produces one independent artifact; use at least 10 runs at the same source revision. See [the calibration protocol](../docs/benchmarking-protocol.md#performance-baseline-calibration) for the required provenance, calibration command, and comparison procedure.


The reference workflow builds `bench/reference.Dockerfile` from the exact source SHA and runs the benchmark inside that Linux/AMD64 image with networking disabled. The dedicated host needs Docker Engine and the GitHub Actions runner, but no host Python packages or repository clone.
