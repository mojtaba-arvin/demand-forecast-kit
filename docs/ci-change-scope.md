# CI change-scope policy

The pull-request CI workflow classifies changed paths before deciding whether runtime-heavy jobs are necessary.

## Documentation-only allowlist

A pull request is documentation-only only when it changes at least one path and every changed path is one of:

- A Markdown (`.md`) or reStructuredText (`.rst`) file anywhere below `docs/`.
- A root-level `CHANGELOG.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, or `SECURITY.md` file (case-insensitive stem matching).

An empty change set or any path outside this allowlist is not documentation-only. Renames are evaluated as their old and new paths; a rename remains documentation-only only when both paths are in the allowlist. In particular, `README.md`, source, tests, workflow/configuration files, data files, and license files require the full applicable validation suite.

## Required checks

Every pull request continues to run change-scope classification, branch-name validation, commit-message policy, commit identity validation, and the aggregate `PR gate`. For a verified documentation-only pull request, Python quality/tests, package build, and Restic/systemd integration may be intentionally skipped. The aggregate gate accepts those jobs only when their result is `success` or `skipped`; a failed, cancelled, or missing result still fails the gate.

Classification failures fail closed: the aggregate gate fails and the heavy jobs are not treated as safely skipped. Push and workflow-dispatch events always run the full applicable validation suite.
