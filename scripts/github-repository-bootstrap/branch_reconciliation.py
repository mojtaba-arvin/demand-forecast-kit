"""Pure reconciliation of independently collected GitHub branch and PR inventories.

This module deliberately performs no network access and makes no lifecycle or
cleanup authorization decisions. Collection and authorization belong elsewhere.
"""

from __future__ import annotations

from typing import Any

SCHEMA_VERSION = 1
PR_STATES = {"MATCHED", "PR_HEAD_RESOLVED", "UNRESOLVED", "STALE", "INVENTORY_INCOMPLETE"}


def _key(repository: str, ref: str) -> tuple[str, str]:
    if not isinstance(repository, str) or not repository.strip() or "/" not in repository:
        raise ValueError("repository must be a non-empty owner/name string")
    if not isinstance(ref, str) or not ref.startswith("refs/heads/") or ref == "refs/heads/":
        raise ValueError("ref must be an exact refs/heads/<branch> value")
    return repository.lower(), ref


def reconcile_inventory(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Reconcile branch, PR-head, and direct-ref observations deterministically.

    Required input keys:
      schema_version, branch_inventory, pull_request_inventory, direct_ref_lookups

    Incomplete inventories always produce INVENTORY_INCOMPLETE for each PR.
    A lookup error or missing lookup never means REF_ABSENT. Only an explicit
    NOT_FOUND lookup is reported as REF_ABSENT, and still maps to UNRESOLVED.
    """
    if not isinstance(snapshot, dict) or snapshot.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"schema_version must be {SCHEMA_VERSION}")

    branches_doc = snapshot.get("branch_inventory")
    prs_doc = snapshot.get("pull_request_inventory")
    lookups = snapshot.get("direct_ref_lookups")
    if (
        not isinstance(branches_doc, dict)
        or not isinstance(prs_doc, dict)
        or not isinstance(lookups, list)
    ):
        raise ValueError(
            "branch_inventory, pull_request_inventory, and direct_ref_lookups are required"
        )

    branch_complete = (
        branches_doc.get("pagination_complete") is True
        and not branches_doc.get("page_errors")
        and branches_doc.get("truncated") is not True
    )
    pr_complete = (
        prs_doc.get("pagination_complete") is True
        and not prs_doc.get("page_errors")
        and prs_doc.get("truncated") is not True
    )

    branches: dict[tuple[str, str], str] = {}
    for item in branches_doc.get("branches", []):
        key = _key(item["repository"], item["ref"])
        if key in branches:
            raise ValueError(f"duplicate branch observation: {key}")
        branches[key] = item["sha"]

    lookup_map: dict[tuple[str, str], dict[str, Any]] = {}
    for item in lookups:
        key = _key(item["repository"], item["ref"])
        if key in lookup_map:
            raise ValueError(f"duplicate direct-ref lookup: {key}")
        if item.get("status") not in {"FOUND", "NOT_FOUND", "ERROR"}:
            raise ValueError("direct-ref status must be FOUND, NOT_FOUND, or ERROR")
        lookup_map[key] = item

    results = []
    for pr in sorted(prs_doc.get("pull_requests", []), key=lambda x: x["number"]):
        number = pr["number"]
        head_repo = pr["head_repository"]
        head_ref = pr["head_ref"]
        head_sha = pr["head_sha"]
        key = _key(head_repo, head_ref)
        reasons: list[str] = []
        branch_sha = branches.get(key)
        lookup = lookup_map.get(key)

        if not branch_complete or not pr_complete:
            state = "INVENTORY_INCOMPLETE"
            if not branch_complete:
                reasons.append("BRANCH_PAGINATION_INCOMPLETE")
            if not pr_complete:
                reasons.append("PR_PAGINATION_INCOMPLETE")
        elif lookup is None:
            state = "UNRESOLVED"
            reasons.append("DIRECT_REF_LOOKUP_MISSING")
        elif lookup["status"] == "ERROR":
            state = "UNRESOLVED"
            reasons.append("DIRECT_REF_LOOKUP_FAILED")
            if lookup.get("error"):
                reasons.append(str(lookup["error"]))
        elif lookup["status"] == "NOT_FOUND":
            state = "UNRESOLVED"
            reasons.append("REF_ABSENT")
        elif lookup.get("sha") != head_sha:
            state = "STALE"
            reasons.append("PR_HEAD_SHA_DIFFERS_FROM_DIRECT_REF")
        elif branch_sha is not None and branch_sha != lookup.get("sha"):
            state = "STALE"
            reasons.append("BRANCH_INVENTORY_SHA_DIFFERS_FROM_DIRECT_REF")
        elif branch_sha is None:
            state = "PR_HEAD_RESOLVED"
            reasons.append("DIRECT_REF_PRESENT_BUT_OMITTED_FROM_BRANCH_INVENTORY")
        else:
            state = "MATCHED"

        results.append(
            {
                "number": number,
                "head_repository": head_repo,
                "head_ref": head_ref,
                "head_sha": head_sha,
                "branch_inventory_sha": branch_sha,
                "direct_ref_status": lookup["status"] if lookup else "NOT_OBSERVED",
                "direct_ref_sha": lookup.get("sha") if lookup else None,
                "state": state,
                "reasons": reasons,
            }
        )

    independent_branches = [
        {
            "repository": repo,
            "ref": ref,
            "sha": sha,
            "has_open_pr_head": any(
                item["head_repository"].lower() == repo and item["head_ref"] == ref
                for item in results
            ),
        }
        for (repo, ref), sha in sorted(branches.items())
    ]
    return {
        "schema_version": SCHEMA_VERSION,
        "inventory_complete": branch_complete and pr_complete,
        "pull_requests": results,
        "branches": independent_branches,
    }
