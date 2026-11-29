# Branch naming policy

This document is the single source of truth for newly created human-authored branches.

## Canonical pattern

```regex
^(main|(feat|fix|test|docs|refactor|perf|ci|build|chore|audit|quality)/issue-[0-9]+-[a-z0-9]+(-[a-z0-9]+)*)$
```

Allowed type prefixes are exactly: `feat`, `fix`, `test`, `docs`, `refactor`, `perf`, `ci`, `build`, `chore`, `audit`, and `quality`.

The only human-authored exception is the branch named exactly `main`. The repository default branch must remain `main`.

## Issue and slug requirements

- Create or reuse a real, relevant GitHub Issue in this repository before creating a task branch.
- Use that Issue's actual number in `issue-<number>`; do not use a PR number, command ID, session ID, date, or invented number.
- Use a short lowercase ASCII kebab-case slug that describes the work.
- Do not encode contributor, agent, command, session, or automation identity in a public branch name.

Examples:

- Valid: `main`
- Valid: `feat/issue-123-add-demand-adapter`
- Valid: `fix/issue-124-handle-empty-history`
- Valid: `docs/issue-125-update-operator-guide`
- Invalid: `work/issue-123-add-demand-adapter`
- Invalid: `agent/issue-123-add-demand-adapter`
- Invalid: `feat/add-demand-adapter`
- Invalid: `feat/issue-123_Add_adapter`

## Local validation

Before pushing a new branch, run:

```bash
python scripts/validate_branch_name.py "$(git branch --show-current)"
python -m unittest discover -s tests -p 'test_branch_name.py' -v
```

The dependency-free validator in `scripts/validate_branch_name.py` is the executable source of truth. Its tests cover every allowed prefix, malformed names, legacy prefixes, bot-style names, newline handling, and CLI exit behavior.

## CI enforcement boundary

The `branch-name` GitHub Actions job runs for pull requests and validates the actual PR head ref using `${{ github.head_ref }}`. This is a pull-request-time gate after a Git ref has already been created. It is not a GitHub branch-creation hook and does not prevent arbitrary refs from being created.

No bot branch exception is currently configured because the audited repository inventory contained no bot-generated refs. Bot-style names remain invalid under the human validator.

## Legacy transition

Branches created before this policy are historical artifacts, not valid examples or permitted names for new work. They are inventoried in [the legacy branch audit](branch-naming-legacy-audit.md).

- Preserve existing branches, SHAs, open PRs, and review history during initial rollout.
- Do not rename or delete legacy branches merely for cosmetic consistency.
- Nonconforming open PR heads remain explicit migration blockers until a lossless, separately authorized migration is completed.
- New human-authored branches and PR heads must comply immediately.

## Policy ownership

Changes to this contract require an Issue, updates to this document and validator/tests, and a passing PR CI gate. Do not introduce a second naming convention in scripts, templates, or contributor instructions.
