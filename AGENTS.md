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

## Benchmark and operational acceptance policy

- Follow [the accepted GitHub Actions-first benchmark policy](docs/github-actions-first-benchmark-acceptance.md) and its issue criteria. GitHub-hosted Actions `ubuntu-24.04` Linux x64 is the default accepted environment for code-level benchmarks, Full Profile calibration, load tests, and disposable failure/recovery drills.
- **Do not require a dedicated self-hosted or external host** for code-level benchmark acceptance. Ten-run calibration uses ten distinct successful workflow runs with compatible recorded source/workload/seed and CPU/memory/OS/kernel/Python/dependency provenance. Ephemeral runner names are recorded but are not an equality requirement.
- A separate host is relevant only when the explicit acceptance claim concerns a named deployment's own hardware, storage, network, kernel, or hosting configuration. Such a deployment-specific measurement must not block code-level benchmark completion.
- A 24-hour soak is optional operational evidence, not a prerequisite for code-level acceptance. Never infer production capacity/SLOs from hosted-runner measurements.
- If an Issue or older document conflicts with this policy, update its acceptance criteria and mark the superseded contract clearly; do not silently reintroduce an external-host blocker. Reconsider only through a documented decision naming a property Actions cannot measure.


## Commit messages

Follow [the canonical commit message policy](docs/governance/commit-message-policy.md). Do not rewrite existing public history; use the local validator and preserve the PR title and every commit subject contract.

## Commit identity

Follow [COMMIT_IDENTITY.md](COMMIT_IDENTITY.md). Preserve external human authorship, use the verified maintainer identity only for maintainer-directed work, and never fabricate bot/AI identities or co-author trailers.

## Portable engineering baseline

- The [Engineering Baseline v1](.github/policies/engineering/v1/STANDARD.md) is a portable minimum for issue quality, PR evidence, traceability, architecture decisions, provenance, privacy, and licensing.
- This baseline supplements, and never replaces or weakens, repository-specific governance, security, architecture, branch, CI, release, dataset, and holdout controls. Where requirements differ, preserve the stronger applicable target-local control and fail closed on unresolved conflicts.
- The editable target-owned configuration is [`.github/engineering-policy.json`](.github/engineering-policy.json). Dataset readiness remains disabled and advisory; it is not an ordinary PR merge gate.
- The source revision and exact managed-file Git blob IDs are pinned in [`SOURCE.lock.json`](.github/policies/engineering/v1/SOURCE.lock.json). Update managed files only through an explicit reviewed baseline upgrade; never silently overwrite repository-owned configuration or templates.

<!-- github-repository-bootstrap:skill-catalog:start -->
## Bootstrap Agent Skills

The public Bootstrap Agent Skills catalog is at `.agents/skills/README.md`. Load only Skills whose explicit triggers match the current task. This catalog is additive guidance: repository-local instructions, security requirements, privacy rules, and stronger governance always take precedence. Shared Bootstrap updates arrive through reviewed pull requests; never overwrite local customizations.
<!-- github-repository-bootstrap:skill-catalog:end -->

<!-- github-agent-gateway:required-operation-routing:start -->
## GitHub Agent Gateway

Resolve the configured Gateway instance from `.github/agent-gateway.json`; load its canonical Skill using `.github/agent-gateway-skill.json`. The complete capability and security contract is in `.github/agent-capabilities.md`. Follow the required operation-routing procedure below.

## Required operation routing — do not stop at Connector capability gaps

### Canonical Gateway lifecycle Skill

For an existing Gateway installation, first read `.github/agent-gateway-skill.json`. Resolve the configured source repository through the exact `repository_config` and `repository_field` in that lock; resolve the pin through `source.ref_field`, then load `source.path` at the exact immutable `source.ref`. Confirm that `source.ref` equals `.github/agent-gateway.json`'s `gateway_ref`, and that the lock's `version` matches `VERSION` at that same source commit. Never load a floating branch/tag or silently substitute a local copy. A missing lock is expected during first-time INSTALL: use only the already-loaded, immutable, qualified Skill source and the operator-selected Gateway repository, then create the lock in the installation PR. Never infer or silently default the source repository. If an existing lock, configured repository, or pin is inconsistent, report the exact audit state and do not perform an upgrade until source qualification succeeds.

This section is an installed consumer instruction. Follow it even when the canonical Gateway Skill is not loaded in the current conversation.

**Choose the execution path from the requested operation's meaning, not from the list of direct GitHub Connector actions.** A missing direct action for a privileged operation is a reason to use the central Gateway, not a reason to abandon the task or improvise a raw API/CLI mutation.

### Routing decision

1. Classify the requested action before checking tool availability:
   - Routine collaboration and ordinary reads (read files, inspect Issues/PRs, create/comment on Issues/PRs, apply an existing Issue label) may use the connected GitHub integration when supported and authorized.
   - Privileged repository administration (delete a branch/ref, change repository metadata/template flag, manage rulesets or milestones, manage Environments, dispatch an allowlisted workflow, or another operation in the Gateway catalog) must be evaluated against the central Gateway catalog first.
   - Repository-local inspect/test/build execution uses task-v1 only.
2. For a privileged operation, read `.github/agent-gateway.json`. Its `gateway_repository` is the operator-selected Gateway Issue Inbox. Do not infer it from the target owner, the current repository, a prior unrelated conversation, or the upstream author's repository. If it is null/missing/invalid, stop before any Inbox write and ask the operator for the exact `OWNER/REPOSITORY`; do not silently fall back to upstream.
3. Inspect the configured Gateway's live `docs/product/capabilities.md` and `gateway/api_contract.py`. If the exact operation is registered, continue through Gateway even when the active direct Connector does not expose a matching delete/admin action. Do not invent a direct tool name or report that the operation is impossible solely because the Connector lacks it.
4. Before creating an Issue, use the authenticated GitHub integration to read actual metadata and `visibility` for both the configured Gateway and exact target. A public Gateway may receive only a positively verified public target. For private/internal/unknown targets, do not disclose the target identifier, ref, SHA, or payload in a public Inbox. Use an authorized private Gateway if configured; otherwise stop with the precise privacy blocker. Never rely on post-submission redaction.
5. Confirm the target is included in the Gateway App installation, the current GitHub actor is trusted by that Gateway, and the App has the exact minimum permissions for the operation. Missing grants or unknown state fail closed; never broaden permissions or bypass target protections.
6. Create exactly one Issue in the configured Gateway repository using `gateway-request:v1`, the exact registered operation and parameters, and a unique request ID. Do not put credentials or actor identity in the body.
7. Read the same Issue until its `gateway-result:v1` comment contains the same request ID and a terminal result. A preview, dispatch, or queued workflow is not success. Do not create a duplicate request while the original outcome is pending or ambiguous.
8. Independently perform target read-back by reading the target resource after a mutation when supported. For workflow dispatch, correlate the exact target run and verify its terminal conclusion. Report the exact result and any remaining race/verification limitation.

If the exact operation is not in the live Gateway registry, state the missing capability precisely. Do not substitute a direct connector/API/CLI mutation unless the user explicitly authorizes that fallback or Gateway is ineligible and the operation is not required to pass through Gateway.

### Task-v1 is not the privileged Gateway

The installed target-local task-v1 workflow is limited to `inspect`, `test`, and `build`, with `contents: read` and no secrets. It cannot delete refs or perform repository administration. Never try to extend it for privileged operations.

The Gateway Issue Inbox is not a native ChatGPT tool or MCP endpoint. ChatGPT uses the authenticated GitHub integration to create/read Issues in the configured Gateway repository. If that integration cannot access the configured Inbox, report that exact transport blocker; do not claim the Gateway was invoked.
<!-- github-agent-gateway:required-operation-routing:end -->
