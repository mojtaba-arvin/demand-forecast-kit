"""Pure reconciliation of independently collected Git branch and PR evidence.

This module deliberately performs no network requests and never mutates refs.
Inventory collection and lifecycle decisions belong to the caller.
"""

from __future__ import annotations

import re
from typing import Any

_SHA = re.compile(r"^[0-9a-f]{40}$")
_REPOSITORY = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_HEAD_REF = re.compile(r"^refs/heads/.+")


class SnapshotError(ValueError):
    """Raised when an inventory snapshot violates the documented contract."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise SnapshotError(message)


def _is_complete(inventory: dict[str, Any]) -> bool:
    pages = inventory["pages"]
    return (
        inventory["complete"] is True
        and inventory["truncated"] is False
        and not inventory["errors"]
        and bool(pages)
        and pages[-1]["has_next_page"] is False
    )


def _validate_inventory(inventory: Any, *, name: str, item_key: str) -> None:
    _require(isinstance(inventory, dict), f"{name} must be an object")
    for key in ("repository", "complete", "truncated", "pages", "errors", item_key):
        _require(key in inventory, f"{name}.{key} is required")
    _require(
        isinstance(inventory["repository"], str)
        and _REPOSITORY.fullmatch(inventory["repository"]) is not None,
        f"{name}.repository is invalid",
    )
    _require(type(inventory["complete"]) is bool, f"{name}.complete must be boolean")
    _require(type(inventory["truncated"]) is bool, f"{name}.truncated must be boolean")
    _require(isinstance(inventory["pages"], list), f"{name}.pages must be an array")
    _require(isinstance(inventory["errors"], list), f"{name}.errors must be an array")
    _require(isinstance(inventory[item_key], list), f"{name}.{item_key} must be an array")
    previous_page = 0
    for page in inventory["pages"]:
        _require(isinstance(page, dict), f"{name}.pages entries must be objects")
        _require(type(page.get("page")) is int and page["page"] == previous_page + 1,
                 f"{name}.pages must contain increasing positive page numbers")
        _require(type(page.get("returned_count")) is int and page["returned_count"] >= 0,
                 f"{name}.pages returned_count must be non-negative")
        _require(type(page.get("has_next_page")) is bool,
                 f"{name}.pages has_next_page must be boolean")
        previous_page = page["page"]
    for error in inventory["errors"]:
        _require(
            isinstance(error, str) and error,
            f"{name}.errors entries must be non-empty strings",
        )
    if inventory["complete"] is True:
        _require(
            not inventory["truncated"] and not inventory["errors"] and bool(inventory["pages"]),
            f"{name} cannot be complete with truncation, errors, or no pages",
        )
        for index, page in enumerate(inventory["pages"]):
            expected_next = index < len(inventory["pages"]) - 1
            _require(
                page["has_next_page"] is expected_next,
                f"{name}.pages has inconsistent next-page metadata",
            )
        _require(
            sum(page["returned_count"] for page in inventory["pages"])
            == len(inventory[item_key]),
            f"{name}.pages returned_count does not match the collected items",
        )


def _validate_snapshot(snapshot: Any) -> None:
    _require(isinstance(snapshot, dict), "snapshot must be an object")
    _require(
        type(snapshot.get("schema_version")) is int and snapshot["schema_version"] == 1,
        "schema_version must equal 1",
    )
    repository = snapshot.get("repository")
    _require(
        isinstance(repository, str) and _REPOSITORY.fullmatch(repository) is not None,
        "repository is invalid",
    )
    _validate_inventory(
        snapshot.get("branch_inventory"), name="branch_inventory", item_key="branches"
    )
    _validate_inventory(
        snapshot.get("open_pr_inventory"), name="open_pr_inventory", item_key="pull_requests"
    )
    _require(
        snapshot["branch_inventory"]["repository"] == repository,
        "branch_inventory.repository must equal snapshot.repository",
    )
    _require(
        snapshot["open_pr_inventory"]["repository"] == repository,
        "open_pr_inventory.repository must equal snapshot.repository",
    )
    _require(isinstance(snapshot.get("direct_ref_lookups"), list),
             "direct_ref_lookups must be an array")

    seen_branches: set[tuple[str, str]] = set()
    for branch in snapshot["branch_inventory"]["branches"]:
        _require(isinstance(branch, dict), "branch entries must be objects")
        _require(
            branch.get("repository") == repository,
            "branch repository must equal branch inventory repository",
        )
        _require(
            isinstance(branch.get("ref"), str)
            and _HEAD_REF.fullmatch(branch["ref"]) is not None,
            "branch ref must be a full refs/heads ref",
        )
        _require(
            isinstance(branch.get("sha"), str)
            and _SHA.fullmatch(branch["sha"]) is not None,
            "branch sha must be a lowercase 40-character commit SHA",
        )
        branch_key = (branch["repository"], branch["ref"])
        _require(branch_key not in seen_branches, "duplicate branch inventory repository/ref")
        seen_branches.add(branch_key)

    seen_pr_numbers: set[int] = set()
    for pr in snapshot["open_pr_inventory"]["pull_requests"]:
        _require(isinstance(pr, dict), "pull request entries must be objects")
        _require(type(pr.get("number")) is int and pr["number"] > 0, "PR number must be positive")
        _require(pr["number"] not in seen_pr_numbers, "duplicate open PR number")
        seen_pr_numbers.add(pr["number"])
        _require(pr.get("state") == "open", "open_pr_inventory may contain only open PRs")
        _require(isinstance(pr.get("head_repository"), str)
                 and _REPOSITORY.fullmatch(pr["head_repository"]) is not None,
                 "PR head_repository is invalid")
        _require(
            isinstance(pr.get("head_ref"), str)
            and _HEAD_REF.fullmatch(pr["head_ref"]) is not None,
            "PR head_ref must be a full refs/heads ref",
        )
        _require(isinstance(pr.get("head_sha"), str) and _SHA.fullmatch(pr["head_sha"]) is not None,
                 "PR head_sha must be a lowercase 40-character commit SHA")
        _require(
            isinstance(pr.get("base_ref"), str)
            and _HEAD_REF.fullmatch(pr["base_ref"]) is not None,
            "PR base_ref must be a full refs/heads ref",
        )
        _require(isinstance(pr.get("base_sha"), str) and _SHA.fullmatch(pr["base_sha"]) is not None,
                 "PR base_sha must be a lowercase 40-character commit SHA")
        _require(type(pr.get("draft")) is bool, "PR draft must be boolean")
        _require(isinstance(pr.get("updated_at"), str) and pr["updated_at"],
                 "PR updated_at must be a non-empty timestamp string")

    seen_lookups: set[tuple[str, str]] = set()
    for lookup in snapshot["direct_ref_lookups"]:
        _require(isinstance(lookup, dict), "direct-ref lookup entries must be objects")
        repository_name = lookup.get("repository")
        ref = lookup.get("ref")
        status = lookup.get("status")
        _require(
            isinstance(repository_name, str)
            and _REPOSITORY.fullmatch(repository_name) is not None,
            "direct-ref lookup repository is invalid",
        )
        _require(isinstance(ref, str) and _HEAD_REF.fullmatch(ref) is not None,
                 "direct-ref lookup ref must be a full refs/heads ref")
        _require(isinstance(status, str) and status in {"resolved", "not_found", "failed"},
                 "direct-ref lookup status must be resolved, not_found, or failed")
        key = (repository_name, ref)
        _require(key not in seen_lookups, "duplicate direct-ref lookup for repository/ref")
        seen_lookups.add(key)
        if status == "resolved":
            _require(
                isinstance(lookup.get("sha"), str)
                and _SHA.fullmatch(lookup["sha"]) is not None,
                "resolved direct-ref lookup requires a lowercase 40-character sha",
            )
        else:
            _require("sha" not in lookup or lookup["sha"] is None,
                     "non-resolved direct-ref lookup must not contain a sha")
        if status == "not_found":
            _require(lookup.get("http_status") == 404,
                     "not_found is reserved for an explicit HTTP 404")
        if status == "failed":
            _require(isinstance(lookup.get("error"), str) and lookup["error"],
                     "failed direct-ref lookup requires a reason")


def reconcile_inventory(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Reconcile open PR heads with branch inventory and direct ref lookups.

    Matching is exact on (head_repository, refs/heads/head_ref). Missing refs
    are never inferred from a short or incomplete branch-list response.
    """
    _validate_snapshot(snapshot)

    branch_inventory = snapshot["branch_inventory"]
    pr_inventory = snapshot["open_pr_inventory"]
    inventory_complete = _is_complete(branch_inventory) and _is_complete(pr_inventory)

    branches = {
        (item["repository"], item["ref"]): item["sha"]
        for item in branch_inventory["branches"]
    }
    lookups = {
        (item["repository"], item["ref"]): item
        for item in snapshot["direct_ref_lookups"]
    }

    reconciliations: list[dict[str, Any]] = []
    for pr in sorted(pr_inventory["pull_requests"], key=lambda item: item["number"]):
        key = (pr["head_repository"], pr["head_ref"])
        branch_sha = branches.get(key)
        lookup = lookups.get(key)
        direct_status = lookup["status"] if lookup else "missing"
        direct_sha = lookup.get("sha") if lookup else None
        ref_state = (
            "REF_PRESENT"
            if direct_status == "resolved"
            else "REF_ABSENT"
            if direct_status == "not_found"
            else "REF_LOOKUP_FAILED"
        )
        reason: str

        if not inventory_complete:
            state = "INVENTORY_INCOMPLETE"
            reason = "branch or open-PR pagination is incomplete, truncated, or has errors"
        elif lookup is None:
            state = "UNRESOLVED"
            reason = "no direct head-ref lookup was supplied"
        elif direct_status == "not_found":
            state = "UNRESOLVED"
            reason = "direct head-ref lookup returned explicit HTTP 404 (REF_ABSENT)"
        elif direct_status == "failed":
            state = "UNRESOLVED"
            reason = f"direct head-ref lookup failed: {lookup['error']}"
        elif direct_sha != pr["head_sha"] or (
            branch_sha is not None and branch_sha != pr["head_sha"]
        ):
            state = "STALE"
            reason = "PR head SHA, direct-ref SHA, and/or branch-inventory SHA disagree"
        elif branch_sha is None:
            state = "PR_HEAD_RESOLVED"
            reason = "branch-list entry is absent, but direct lookup resolves the exact PR head SHA"
        else:
            state = "MATCHED"
            reason = "branch inventory and direct lookup agree with the exact PR head SHA"

        reconciliations.append(
            {
                "pr_number": pr["number"],
                "head_repository": pr["head_repository"],
                "head_ref": pr["head_ref"],
                "head_sha": pr["head_sha"],
                "branch_inventory_sha": branch_sha,
                "direct_ref_status": direct_status,
                "direct_ref_state": ref_state,
                "direct_ref_sha": direct_sha,
                "reconciliation_state": state,
                "reason": reason,
            }
        )

    return {
        "schema_version": 1,
        "repository": snapshot["repository"],
        "branch_inventory_complete": _is_complete(branch_inventory),
        "open_pr_inventory_complete": _is_complete(pr_inventory),
        "inventory_state": "COMPLETE" if inventory_complete else "INCOMPLETE",
        "pr_reconciliations": reconciliations,
    }
