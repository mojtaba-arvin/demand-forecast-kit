# Commit message policy

This repository uses a history-adapted Conventional Commits contract for new
commit messages and pull-request titles. The audit covered all 457 commits
reachable from `main` at SHA `81d6d31224753be508decb9aece49c7a2c54a927` and all 94 PR
titles returned by the complete first page of the repository's PR collection.

## Header contract

Use:

```text
<type>(<optional-scope>)!: <short summary>
```

- Allowed types: `feat`, `fix`, `docs`, `refactor`, `test`, `build`,
  `ci`, `chore`, `perf`, `style`, `bench`, `eval`, and `revert`.
  The `style`, `bench`, and `eval` types are retained because they are
  established by this repository's actual commit history.
- Scope is optional. When present, it must be lowercase kebab-case.
- Keep the subject at or below 100 characters.
- Start the summary with a lowercase letter or digit. Prefer a concise,
  imperative, action-oriented description; imperative quality is editorial,
  not a claim the regular-expression validator can prove.
- Do not end the subject with a period.
- Avoid progress-only messages such as `updates`, `work`, `misc`, and `WIP`.

Examples:

```text
feat(api): add forecast endpoint
fix(worker): preserve retry deadline
test(retail): reject malformed holdout artifacts
docs(governance): document merge contract
style(test): format regression fixtures
bench: record reproducible baseline
eval: add leakage-safe evaluation
```

## Breaking changes

Mark a breaking header with `!` and include exactly one non-empty
`BREAKING CHANGE:` footer:

```text
feat(api)!: remove legacy response field

BREAKING CHANGE: clients must use the replacement field
```

The validator rejects a `!` without a footer and a footer without `!`.

## Exceptions and merge strategy

- Git-generated merge commits matching
  `Merge pull request #N from owner/branch` are accepted only when validating
  commit history. They are not valid PR titles.
- The root `Initial commit` is a historical root exception, not a template
  for new work.
- The repository currently uses merge commits on `main`; PR titles are still
  checked as contributor-facing metadata, while individual commit subjects
  are checked independently.
- No historical commit or merged PR title is rewritten. Legacy findings are
  report-only and enforcement is prospective.

## Validation

Run a single message check:

```bash
python scripts/check_commit_message.py --message-file /path/to/COMMIT_EDITMSG
```

Run the unit tests:

```bash
pytest tests/test_commit_message.py
```

Install the local advisory hook:

```bash
python scripts/install_commit_msg_hook.py
```

The hook is developer feedback only; it can be bypassed or omitted. PR CI
validates the PR title and every commit subject using paginated GitHub API
requests. The job is included in the `PR gate` aggregate check. CI validation
is not required-at-merge enforcement until GitHub branch protection/rulesets
actually require the exact `PR gate` check context on `main`.

## Historical audit at policy introduction

- 457 commits reachable from `main`: 322 Conventional-style headers, 15
  generated merge commits, one root initial commit, and 119 legacy or
  nonconforming subjects.
- 94 pull-request titles: 26 conforming titles and 68 legacy/nonconforming
  titles.
- Historical violations remain unchanged. The validator applies to new PR
  titles and all commit subjects in those PRs.
