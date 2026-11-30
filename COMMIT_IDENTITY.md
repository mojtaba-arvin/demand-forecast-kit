# Commit identity and attribution policy

For maintainer-directed AI-assisted implementation, use Git author `Mojtaba Arvin <m.arvin@live.com>` only when GitHub links that exact commit email to the maintainer account. The linked commit metadata is evidence of account association, not proof of who physically typed the changes. Do not use model, assistant, AI-agent, Copilot, Claude, Cursor, Codex, Gemini, generic agent, or bot identities as implementation authors or committers.

Include `<!-- maintainer-directed-ai-work -->` in the PR body for owner-authorized AI-assisted work. The marker requires at least one commit whose Git author and linked GitHub author account both resolve to the exact maintainer identity. Every commit attributed to `mojtaba-arvin` must use the exact maintainer name/email. Other human contributors' original author name/email and linked account are preserved; never relabel another person as the maintainer or rewrite historical commits.

Genuine GitHub Actions/Dependabot commits are permitted only with the explicit `allow-automation-commits` label, matching linked bot author and committer accounts, exact canonical GitHub no-reply addresses, and the same allowlisted automation identity in both roles. The PR description must link the originating GitHub Actions run for Actions commits or the originating Dependabot PR for Dependabot commits. The validator requires the matching provenance URL shape as well as the label and identity metadata. A maintainer must apply the label only after inspecting that evidence. These checks cannot cryptographically prove the commit's generation process; the label and evidence link are an auditable human authorization boundary, not proof by themselves. The label alone is insufficient and does not permit agent-written implementation. Bot/AI `Co-authored-by` trailers are always prohibited. A GitHub `web-flow` identity is allowed only as the committer with its canonical no-reply address; it never replaces the actual human author.

Convenience defaults (not enforcement):

```sh
git config --global user.name "Mojtaba Arvin"
git config --global user.email "m.arvin@live.com"
```

`scripts/check_commit_identity.py` validates every PR commit author, committer, linked GitHub account, co-author trailer, and the narrow automation exception. The `Commit identity` job is part of the existing `CI` workflow and is a prerequisite of the aggregate `PR gate`; a failed or skipped identity job therefore fails that aggregate check. The workflow has only `contents: read` and `pull-requests: read` permissions. It reads PR metadata and cannot write repository contents, labels, or reviews. Configure the exact `PR gate` check as required in branch protection/rulesets where governance permits; a workflow alone does not block merges.

Git metadata is self-asserted and cannot prove who physically typed code or detect every disguised agent identity. Disclose AI assistance transparently in the PR description. Never amend, rebase, or cherry-pick a contributor's work under the maintainer identity; add a separate maintainer-authored commit for AI-assisted changes.
