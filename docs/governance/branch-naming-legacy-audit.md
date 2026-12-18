# Legacy branch audit

**Snapshot:** 2026-11-29 UTC  
**Repository:** `mojtaba-arvin/demand-forecast-kit`  
**Default branch:** `main`  
**Default-branch HEAD at audit:** `48ea1f016a178a623792a8d24dac25e65b3ea7db`

This is a point-in-time inventory of all 9 branch refs returned by GitHub at audit time. Every listed ref reported `protected: false`; the repository ruleset named `protect main` reported `enforcement: disabled`. The branch-protection endpoint itself returned HTTP 403 to the connected integration, so no additional protection settings are inferred from that endpoint. No bot-generated refs were present.

| Branch | SHA | Default/protected | PR reference | Disposition |
| --- | --- | --- | --- | --- |
| `main` | `48ea1f016a178a623792a8d24dac25e65b3ea7db` | default; protected=false | — | Keep as sole exception |
| `chore/issue-95-commit-identity-policy` | `31a51866c77e98fa24ba47ef4bc6d30e00605382` | protected=false | #96 open | Already canonical; preserve |
| `docs/issue-73-erpnext-live-validation` | `d58f1793a07a337cf0641f80cb9508119b4a4940` | protected=false | #97 open | Already canonical; preserve |
| `work/issue-74-startup-backup-verification` | `2135a42e9e260cd87a336c0893ca6b1c1a2b5455` | protected=false | #99 open | **Nonconforming active PR head**; preserve unchanged, migration blocker |
| `work/retail-evidence-gate-75` | `4c568ddf2307b7cdfd8cdeaa37e887c4ce76099d` | protected=false | #98 open | **Nonconforming active PR head**; preserve unchanged, migration blocker |
| `work/benchmark-ci-path-gating` | `bbc8549ad9dfec4a7fff2a60d4c63274fae684f9` | protected=false | #83 closed, merged | Historical legacy ref; preserve |
| `work/benchmark-merge-base-detection` | `189c7ca023119b2f02eb5340abec83555c3b4157` | protected=false | #84 closed, merged | Historical legacy ref; preserve |
| `work/erpnext-full-reconciliation` | `7327ea86ad948cb9dd7f949d16cdfba0b15a1f15` | protected=false | No matching PR head found in the complete PR inventory | Unclassified historical work; preserve SHA and investigate before any cleanup |
| `work/sqlite-backup-restore` | `f38e4688194b67daa570efbb378086122792ce07` | protected=false | No matching PR head found in the complete PR inventory | Unclassified historical work; preserve SHA and investigate before any cleanup |

## Open PR compatibility

- PRs #96 and #97 already use the canonical pattern.
- PRs #98 and #99 use the legacy `work/` prefix and will fail the new PR-time branch-name gate until migrated.
- Their branches, PRs, review records, labels, and base branches were not modified. Renaming a PR head may close the PR or disturb review references; a lossless replacement requires a separately authorized migration plan and explicit verification.
- No branch was deleted, renamed, force-pushed, or rewritten as part of this audit.

## Scope and limitations

The inventory covers the complete branch-ref collection and complete PR collection returned by GitHub during the audit. Closed PR history is retained. The audit does not claim that every orphaned ref has been proven redundant or that external operational acceptance gates are satisfied.

## Migration checkpoint — 2026-12-18

- The nonconforming branch `docs/evidence-gates-2026-12-18` at source SHA `507f9bb1aa63c44bfa44a7da75605e8b81c461a3` was migrated without changing its tree to the canonical Issue-linked branch `docs/issue-500-reconcile-evidence-gates` under Issue #500 and replacement PR #501.
- Superseded PR #499 was closed after the replacement branch and PR were verified. Its roadmap content remains unchanged in the replacement tree; the original source commit remains in the replacement branch history.
- The superseded source ref remains pending guarded Gateway deletion after PR #501 merges. No deletion, archive, or discard is claimed at this checkpoint.


## Post-merge read-back — 2026-12-18

- Replacement PR #501 merged at `84289ea7b51d4456c44321a4ae8d1efe51adf88d` from head `6c3adfcd7d853734c963701b104563ca15640853`; exact-head CI and benchmark-image checks passed, and post-merge CI plus Release Candidate both succeeded.
- GitHub automatically deleted replacement branch `docs/issue-500-reconcile-evidence-gates`. Complete live branch inventory is protected `main` at `84289ea7b51d4456c44321a4ae8d1efe51adf88d` and the sole remaining non-default ref `docs/evidence-gates-2026-12-18` at `507f9bb1aa63c44bfa44a7da75605e8b81c461a3`; open-PR inventory is zero.
- The legacy source branch's only changed path is `docs/roadmap.md`. Its Git blob `f2fb3364022471ca14d3f273c961209973224aae` was verified identical to the merged PR #501 head; the source commit remains in PR #501 history and the content is on protected `main`.
- Gateway GH-022 request [#8326](https://github.com/mojtaba-arvin/github-agent-gateway/issues/8326) returned `GATEWAY_INSTALLATION_NOT_VERIFIED` at `app_installation`. No GH-005 mutation was attempted. Owner-side verification/installation of Gateway App ID `6081322` on this repository, with the exact GH-005 minimum permissions, is required before a new GH-022 qualification and guarded deletion. No archive or discard is authorized or claimed.


## Latest live inventory read-back — 2026-12-18 (after PR #504)

- Default branch `main` is at `7f7557bd650fd176169246df4250610bbdfa1887`, the merge commit of PR #504.
- Complete paginated branch search returned only `main`: page 1 contained the default branch and its continuation page returned zero refs with no further cursor. No non-default branch is currently present to transfer, merge, or delete.
- The previously recorded redundant ref `docs/evidence-gates-2026-12-18` at `507f9bb1aa63c44bfa44a7da75605e8b81c461a3` is absent from the current inventory. This read-back does not establish who removed it or which mechanism was used; no deletion provenance is inferred.
- Complete open-PR search returned zero pull requests.
- Exact-current-head push CI run [#50263164435](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/50263164435) completed successfully on `7f7557bd650fd176169246df4250610bbdfa1887`.
- PR #504's repository-administration manifest records observed `branch_protection_state: NOT_CONFIGURED` and reconciliation `NOT_REQUESTED`. The active `protect main` ruleset is preserved; this audit makes no claim that required status checks or branch-protection settings are configured.
- No branch was deleted or modified by this reconciliation. No repository setting, ruleset, evidence threshold, or acceptance boundary was changed.


## Post-PR #506 live read-back — 2026-12-18

- Issue #505 was completed by PR #506, merged at `b856b8a9ca09382c2cf403df9da56e3c345fb26b`.
- Protected default branch `main` points to that exact merge commit. Post-merge CI [#50271052565](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/50271052565) and Release Candidate [#50271052516](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/50271052516) both succeeded on the exact SHA.
- Complete paginated branch search returned only `main`; the continuation page was empty. Open-PR search returned zero. Temporary branch `docs/issue-505-reconcile-branch-inventory` is absent after PR #506 merged.
- The PR #504 inventory snapshot above is historical and its SHA `7f7557bd650fd176169246df4250610bbdfa1887` is the pre-PR-506 base, not current `main`.
- No remaining non-default branch exists to transfer, merge, or delete. No branch protection, ruleset, benchmark threshold, dataset qualification, or evidence gate was changed.
- This read-back is being recorded under Issue #507; it does not infer deletion provenance beyond the observed absence of the PR branch after merge.


## Historical live inventory read-back — after PR #511 (2026-12-18)

- Protected default branch `main` points to `4aa28b1610471042cbfbb64631f775de8c148235`, the verified PR #511 merge commit.
- Exact-head CI [#50272961470](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/50272961470) and Release Candidate [#50272961488](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/50272961488) both succeeded on that SHA.
- Complete branch pagination returned exactly one ref, `main`; the continuation page returned zero refs and no further cursor. The independent open-PR inventory returned zero.
- The branch endpoint reports `protected: true` for `main`. No non-default ref exists to classify, transfer, merge, archive, or delete. No branch deletion is claimed or needed.
- This current read-back supersedes the older post-PR #506 inventory above. Historical branch records remain intact for audit; no deletion provenance is inferred.
- No branch protection, ruleset, required check, evidence threshold, dataset qualification, or acceptance gate was changed.


## Verified post-PR #513 read-back (2026-12-18)

- PR #513 merged by squash at `fb9016590fb372db614a22fa881f42f437283427`; its issue-linked docs branch was automatically deleted and exact direct-ref lookup returned 404.
- Immediately after that merge and before the next reconciliation branch was created, the complete `branches?per_page=100` response contained only protected `main` at the merge SHA. The branch inventory was terminal (one page), and open-PR inventory returned zero.
- Exact-head PR gate [#50279452945](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/50279452945) and benchmark-image build [#50279452843](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/50279452843) succeeded. Post-merge Release Candidate [#50279982947](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/50279982947) succeeded. Post-merge CI [#50279982955](https://github.com/mojtaba-arvin/demand-forecast-kit/actions/runs/50279982955) had successful quality, packaging, and recovery jobs; the aggregate PR gate remained queued at this read-back.
- A separate continuation branch `docs/issue-512-finish-roadmap-reconciliation` was subsequently created from the verified merge SHA for the remaining stale P0/P1 roadmap bullets. It is the only temporary non-default ref for this follow-up; it must merge through the protected PR path and be deleted after merge.
- No other branch was archived, force-pushed, rewritten, or deleted. No protection or required-check setting changed.
