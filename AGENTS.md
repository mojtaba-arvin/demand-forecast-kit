# Repository agent instructions

## Branch naming

- Read [the canonical branch naming policy](docs/governance/branch-naming.md) before creating a branch.
- Create or reuse a real, relevant GitHub Issue before creating a human-authored task branch.
- Use exactly `<type>/issue-<number>-<lowercase-kebab-slug>`, where type is one of `feat`, `fix`, `test`, `docs`, `refactor`, `perf`, `ci`, `build`, `chore`, `audit`, or `quality`. The only exception is `main`.
- Validate the proposed name before creating/pushing it: `python scripts/validate_branch_name.py "<branch-name>"`.
- Never put agent, command, session, date, or automation identity in a public branch name.
- Preserve legacy branches and open PR heads. Do not rename or delete them as cosmetic cleanup; follow the documented migration requirements.

## Evidence and safety

- Use GitHub Issues as execution specifications and link the governing Issue from the PR.
- Never fabricate CI, benchmark, provenance, review, approval, or external acceptance evidence.
- Self-review is not independent peer review.
- Do not bypass branch protection/rulesets, rewrite history, force-push, or weaken required checks.
- Preserve dataset licensing/provenance and immutable holdouts. Default: CI does not download raw datasets or model weights. A dedicated issue-scoped acquisition workflow may perform a one-off ephemeral download only when owner-authorized and explicitly recorded in that issue; raw files must not be cached, uploaded, or committed, and only redacted aggregate diagnostics may be retained.
- A merged PR is not proof of benchmark quality, independent retailer replication, ERPNext live validation, or production acceptance.

## Commit messages

Follow [the canonical commit message policy](docs/governance/commit-message-policy.md). Do not rewrite existing public history; use the local validator and preserve the PR title and every commit subject contract.

## Commit identity

Follow [COMMIT_IDENTITY.md](COMMIT_IDENTITY.md). Preserve external human authorship, use the verified maintainer identity only for maintainer-directed work, and never fabricate bot/AI identities or co-author trailers.

## Portable engineering baseline

- The [Engineering Baseline v1](.github/policies/engineering/v1/STANDARD.md) is a portable minimum for issue quality, PR evidence, traceability, architecture decisions, provenance, privacy, and licensing.
- This baseline supplements, and never replaces or weakens, repository-specific governance, security, architecture, branch, CI, release, dataset, and holdout controls. Where requirements differ, preserve the stronger applicable target-local control and fail closed on unresolved conflicts.
- The editable target-owned configuration is [`.github/engineering-policy.json`](.github/engineering-policy.json). Dataset readiness remains disabled and advisory; it is not an ordinary PR merge gate.
- The source revision and exact managed-file Git blob IDs are pinned in [`SOURCE.lock.json`](.github/policies/engineering/v1/SOURCE.lock.json). Update managed files only through an explicit reviewed baseline upgrade; never silently overwrite repository-owned configuration or templates.
