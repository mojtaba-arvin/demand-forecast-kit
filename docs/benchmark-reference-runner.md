# Reference benchmark runner runbook

Issue #31 must not be closed using GitHub-hosted runners. The reference baseline
requires ten independent full-profile workflow runs on one stable Linux x64
self-hosted runner. Install the official GitHub Actions runner package and Docker Engine on the
dedicated Linux x64 host first; do not run unrelated workloads on that host
during the benchmark. Python and benchmark dependencies are installed inside
the immutable `bench/reference.Dockerfile` image, not on the host. The workflow
builds the image from the exact source SHA and runs the offline workload with
container networking disabled. The host therefore needs Docker, not a local
Python environment or a cloned repository.

## 1. Inspect and register the runner

Check existing runners:

    gh api --repo mojtaba-arvin/demand-forecast-kit \
      repos/mojtaba-arvin/demand-forecast-kit/actions/runners \
      | python3 -c 'import json,sys; data=json.load(sys.stdin); [print("\\t".join([r["name"], r["status"], ",".join(label["name"] for label in r["labels"])])) for r in data["runners"]]'

If there is no dedicated runner with the required labels, request a one-time
registration token (valid for a limited time):

    RUNNER_TOKEN="$(gh api --method POST --repo mojtaba-arvin/demand-forecast-kit \
      repos/mojtaba-arvin/demand-forecast-kit/actions/runners/registration-token \
      | python3 -c 'import json,sys; print(json.load(sys.stdin)["token"])')"
    export RUNNER_TOKEN

From the extracted official Linux x64 runner directory on the dedicated host:

    ./config.sh \
      --url https://github.com/mojtaba-arvin/demand-forecast-kit \
      --token "$RUNNER_TOKEN" \
      --labels demand-forecast-reference \
      --unattended \
      --replace
    unset RUNNER_TOKEN
    ./run.sh

GitHub supplies the standard self-hosted, Linux, and X64 labels; the additional
label is demand-forecast-reference. Keep this runner online for the entire
benchmark batch. Do not paste the registration token into an issue or commit it.

## 2. Freeze the benchmark revision

After all intended code changes are merged, create an immutable tag pointing
to the exact main commit to be benchmarked:

    MAIN_SHA="$(gh api --repo mojtaba-arvin/demand-forecast-kit \
      repos/mojtaba-arvin/demand-forecast-kit/commits/main \
      | python3 -c 'import json,sys; print(json.load(sys.stdin)["sha"])')"
    gh api --method POST --repo mojtaba-arvin/demand-forecast-kit \
      repos/mojtaba-arvin/demand-forecast-kit/git/refs \
      -f ref=refs/tags/benchmark-reference-2026-11-25 \
      -f sha="$MAIN_SHA"

If that tag already exists, inspect its target; never move an existing
reference tag to a different commit. Use a new date/versioned tag instead.

## 3. Dispatch ten independent full-profile runs

Each loop iteration creates a separate workflow run. Five repeats inside one
workflow do not substitute for ten independent runs:

    for i in {1..10}; do
      gh workflow run performance-benchmarks.yml \
        --repo mojtaba-arvin/demand-forecast-kit \
        --ref benchmark-reference-2026-11-25 \
        -f profile=full \
        -f repeats=5 \
        -f runner_class=reference-self-hosted
    done

Inspect the manually dispatched runs and filter them by the frozen commit SHA.
Do not filter by `integration/parallel-workstreams`: that historical integration
branch is not the current benchmark target, and the benchmark workflow is now
configured on `main`.

    TAG_SHA="$(gh api --repo mojtaba-arvin/demand-forecast-kit \
      repos/mojtaba-arvin/demand-forecast-kit/git/ref/tags/benchmark-reference-2026-11-25 \
      | python3 -c 'import json,sys; print(json.load(sys.stdin)["object"]["sha"])')"
    gh run list \
      --repo mojtaba-arvin/demand-forecast-kit \
      --workflow performance-benchmarks.yml \
      --event workflow_dispatch \
      --limit 100 \
      --json databaseId,headSha,headBranch,event,status,conclusion \
      | TAG_SHA="$TAG_SHA" python3 -c 'import json,os,sys; sha=os.environ["TAG_SHA"]; [print("\\t".join(str(run[key]) for key in ("databaseId", "headSha", "headBranch", "event", "status", "conclusion"))) for run in json.load(sys.stdin) if run["headSha"] == sha]'

Confirm all ten runs used the same tagged SHA and the dedicated reference
runner. If any run used another runner class or a different SHA, it does not
count toward Issue #31. Record the hardware/OS/Python metadata and summarize
variance before proposing a regression threshold.

## 4. Closure criteria

Close Issue #31 only after all ten independent artifacts exist, their metadata
matches the frozen SHA and reference runner, and the resulting variance is
reviewed. Do not enable a performance regression gate until the measured
variance justifies a stable threshold.
