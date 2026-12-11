from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "scripts"
    / "github-repository-bootstrap"
    / "branch_reconciliation.py"
)
SPEC = importlib.util.spec_from_file_location("branch_reconciliation", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

REPOSITORY = "owner/repository"
HEAD_SHA = "1" * 40
OTHER_SHA = "2" * 40
HEAD_REF = "refs/heads/feature/example"


def make_snapshot(
    *,
    branches: list[dict[str, str]] | None = None,
    pull_requests: list[dict[str, object]] | None = None,
    lookups: list[dict[str, object]] | None = None,
    branch_complete: bool = True,
    pr_complete: bool = True,
    branch_truncated: bool = False,
) -> dict[str, object]:
    branches = branches if branches is not None else [
        {"repository": REPOSITORY, "ref": HEAD_REF, "sha": HEAD_SHA}
    ]
    pull_requests = pull_requests if pull_requests is not None else [
        {
            "number": 7,
            "state": "open",
            "head_repository": REPOSITORY,
            "head_ref": HEAD_REF,
            "head_sha": HEAD_SHA,
            "base_ref": "refs/heads/main",
            "base_sha": OTHER_SHA,
            "draft": False,
            "updated_at": "2026-12-11T00:00:00Z",
        }
    ]
    lookups = lookups if lookups is not None else [
        {
            "repository": REPOSITORY,
            "ref": HEAD_REF,
            "status": "resolved",
            "sha": HEAD_SHA,
        }
    ]
    return {
        "schema_version": 1,
        "repository": REPOSITORY,
        "branch_inventory": {
            "repository": REPOSITORY,
            "complete": branch_complete,
            "truncated": branch_truncated,
            "pages": [{"page": 1, "returned_count": len(branches), "has_next_page": False}],
            "errors": [],
            "branches": branches,
        },
        "open_pr_inventory": {
            "repository": REPOSITORY,
            "complete": pr_complete,
            "truncated": False,
            "pages": [{"page": 1, "returned_count": len(pull_requests), "has_next_page": False}],
            "errors": [],
            "pull_requests": pull_requests,
        },
        "direct_ref_lookups": lookups,
    }


class BranchInventoryReconciliationTests(unittest.TestCase):
    def test_exact_branch_and_direct_ref_match(self) -> None:
        result = MODULE.reconcile_inventory(make_snapshot())
        self.assertEqual(result["inventory_state"], "COMPLETE")
        self.assertEqual(result["pr_reconciliations"][0]["reconciliation_state"], "MATCHED")

    def test_pr_head_resolved_when_branch_list_entry_is_absent(self) -> None:
        snapshot = make_snapshot(
            branches=[],
            pull_requests=[
                {
                    "number": 8,
                    "state": "open",
                    "head_repository": "fork/repository",
                    "head_ref": HEAD_REF,
                    "head_sha": HEAD_SHA,
                    "base_ref": "refs/heads/main",
                    "base_sha": OTHER_SHA,
                    "draft": True,
                    "updated_at": "2026-12-11T00:00:00Z",
                }
            ],
            lookups=[
                {
                    "repository": "fork/repository",
                    "ref": HEAD_REF,
                    "status": "resolved",
                    "sha": HEAD_SHA,
                }
            ],
        )
        result = MODULE.reconcile_inventory(snapshot)
        self.assertEqual(
            result["pr_reconciliations"][0]["reconciliation_state"], "PR_HEAD_RESOLVED"
        )

    def test_same_branch_name_in_another_repository_does_not_match(self) -> None:
        snapshot = make_snapshot(
            branches=[{"repository": REPOSITORY, "ref": HEAD_REF, "sha": HEAD_SHA}],
            pull_requests=[
                {
                    "number": 9,
                    "state": "open",
                    "head_repository": "fork/repository",
                    "head_ref": HEAD_REF,
                    "head_sha": HEAD_SHA,
                    "base_ref": "refs/heads/main",
                    "base_sha": OTHER_SHA,
                    "draft": False,
                    "updated_at": "2026-12-11T00:00:00Z",
                }
            ],
            lookups=[
                {
                    "repository": "fork/repository",
                    "ref": HEAD_REF,
                    "status": "resolved",
                    "sha": HEAD_SHA,
                }
            ],
        )
        result = MODULE.reconcile_inventory(snapshot)
        self.assertEqual(
            result["pr_reconciliations"][0]["reconciliation_state"], "PR_HEAD_RESOLVED"
        )

    def test_disagreeing_sha_is_stale(self) -> None:
        snapshot = make_snapshot(
            lookups=[
                {
                    "repository": REPOSITORY,
                    "ref": HEAD_REF,
                    "status": "resolved",
                    "sha": OTHER_SHA,
                }
            ]
        )
        result = MODULE.reconcile_inventory(snapshot)
        self.assertEqual(result["pr_reconciliations"][0]["reconciliation_state"], "STALE")

    def test_explicit_404_is_unresolved_and_reports_ref_absent(self) -> None:
        snapshot = make_snapshot(
            branches=[],
            lookups=[
                {
                    "repository": REPOSITORY,
                    "ref": HEAD_REF,
                    "status": "not_found",
                    "http_status": 404,
                }
            ],
        )
        result = MODULE.reconcile_inventory(snapshot)
        item = result["pr_reconciliations"][0]
        self.assertEqual(item["reconciliation_state"], "UNRESOLVED")
        self.assertEqual(item["direct_ref_state"], "REF_ABSENT")
        self.assertIn("REF_ABSENT", item["reason"])

    def test_failed_lookup_is_not_treated_as_absence(self) -> None:
        snapshot = make_snapshot(
            branches=[],
            lookups=[
                {
                    "repository": REPOSITORY,
                    "ref": HEAD_REF,
                    "status": "failed",
                    "error": "permission denied",
                }
            ],
        )
        result = MODULE.reconcile_inventory(snapshot)
        item = result["pr_reconciliations"][0]
        self.assertEqual(item["reconciliation_state"], "UNRESOLVED")
        self.assertEqual(item["direct_ref_state"], "REF_LOOKUP_FAILED")
        self.assertNotIn("REF_ABSENT", item["reason"])

    def test_incomplete_pagination_prevents_absence_inference(self) -> None:
        snapshot = make_snapshot(branches=[], branch_complete=False)
        result = MODULE.reconcile_inventory(snapshot)
        self.assertEqual(result["inventory_state"], "INCOMPLETE")
        self.assertEqual(
            result["pr_reconciliations"][0]["reconciliation_state"],
            "INVENTORY_INCOMPLETE",
        )

    def test_truncated_inventory_is_incomplete_even_if_flag_says_complete(self) -> None:
        snapshot = make_snapshot(branch_truncated=True)
        result = MODULE.reconcile_inventory(snapshot)
        self.assertEqual(
            result["pr_reconciliations"][0]["reconciliation_state"], "INVENTORY_INCOMPLETE"
        )

    def test_non_contiguous_pages_mark_inventory_incomplete(self) -> None:
        snapshot = make_snapshot()
        snapshot["branch_inventory"]["pages"] = [
            {"page": 1, "returned_count": 1, "has_next_page": True},
            {"page": 3, "returned_count": 0, "has_next_page": False},
        ]
        result = MODULE.reconcile_inventory(snapshot)
        self.assertEqual(result["inventory_state"], "INCOMPLETE")
        self.assertEqual(
            result["pr_reconciliations"][0]["reconciliation_state"],
            "INVENTORY_INCOMPLETE",
        )

    def test_returned_count_mismatch_marks_inventory_incomplete(self) -> None:
        snapshot = make_snapshot()
        snapshot["branch_inventory"]["pages"][0]["returned_count"] = 0
        result = MODULE.reconcile_inventory(snapshot)
        self.assertEqual(result["inventory_state"], "INCOMPLETE")
        self.assertEqual(
            result["pr_reconciliations"][0]["reconciliation_state"],
            "INVENTORY_INCOMPLETE",
        )


if __name__ == "__main__":
    unittest.main()
