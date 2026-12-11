from __future__ import annotations

import copy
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
reconcile_inventory = MODULE.reconcile_inventory

SHA_A = "a" * 40
SHA_B = "b" * 40
BASE = {
    "schema_version": 1,
    "branch_inventory": {
        "repository": "acme/app",
        "pagination_complete": True,
        "pages_observed": 2,
        "branches": [
            {"repository": "acme/app", "ref": "refs/heads/feature", "sha": SHA_A}
        ],
    },
    "pull_request_inventory": {
        "pagination_complete": True,
        "pull_requests": [
            {
                "number": 7,
                "head_repository": "acme/app",
                "head_ref": "refs/heads/feature",
                "head_sha": SHA_A,
                "base_repository": "acme/app",
                "base_ref": "refs/heads/main",
                "base_sha": SHA_B,
            }
        ],
    },
    "direct_ref_lookups": [
        {
            "repository": "acme/app",
            "ref": "refs/heads/feature",
            "status": "FOUND",
            "sha": SHA_A,
        }
    ],
}


def copy_snapshot() -> dict[str, object]:
    return copy.deepcopy(BASE)


class BranchReconciliationTests(unittest.TestCase):
    def state(self, snapshot: dict[str, object]) -> dict[str, object]:
        return reconcile_inventory(snapshot)["pull_requests"][0]

    def test_exact_repository_ref_and_sha_match(self) -> None:
        self.assertEqual(self.state(copy_snapshot())["state"], "MATCHED")

    def test_pr_head_omitted_from_branch_inventory_but_direct_ref_exists(self) -> None:
        data = copy_snapshot()
        data["branch_inventory"]["branches"] = []
        self.assertEqual(self.state(data)["state"], "PR_HEAD_RESOLVED")

    def test_fork_head_is_resolved_in_head_repository(self) -> None:
        data = copy_snapshot()
        data["pull_request_inventory"]["pull_requests"][0]["head_repository"] = (
            "contributor/app"
        )
        data["direct_ref_lookups"][0]["repository"] = "contributor/app"
        self.assertEqual(self.state(data)["state"], "PR_HEAD_RESOLVED")

    def test_incomplete_branch_pagination_never_proves_absence(self) -> None:
        data = copy_snapshot()
        data["branch_inventory"]["pagination_complete"] = False
        data["branch_inventory"]["branches"] = []
        self.assertEqual(self.state(data)["state"], "INVENTORY_INCOMPLETE")

    def test_incomplete_pr_pagination_is_explicit(self) -> None:
        data = copy_snapshot()
        data["pull_request_inventory"]["pagination_complete"] = False
        self.assertEqual(self.state(data)["state"], "INVENTORY_INCOMPLETE")

    def test_branch_page_errors_make_inventory_incomplete(self) -> None:
        data = copy_snapshot()
        data["branch_inventory"]["page_errors"] = ["page 2: rate limited"]
        self.assertEqual(self.state(data)["state"], "INVENTORY_INCOMPLETE")

    def test_pr_page_errors_make_inventory_incomplete(self) -> None:
        data = copy_snapshot()
        data["pull_request_inventory"]["page_errors"] = ["page 2: forbidden"]
        self.assertEqual(self.state(data)["state"], "INVENTORY_INCOMPLETE")

    def test_truncated_branch_inventory_is_incomplete(self) -> None:
        data = copy_snapshot()
        data["branch_inventory"]["truncated"] = True
        self.assertEqual(self.state(data)["state"], "INVENTORY_INCOMPLETE")

    def test_authoritative_not_found_is_distinct_but_unresolved(self) -> None:
        data = copy_snapshot()
        data["direct_ref_lookups"][0] = {
            "repository": "acme/app",
            "ref": "refs/heads/feature",
            "status": "NOT_FOUND",
        }
        result = self.state(data)
        self.assertEqual(result["state"], "UNRESOLVED")
        self.assertIn("REF_ABSENT", result["reasons"])

    def test_lookup_error_is_not_absence(self) -> None:
        data = copy_snapshot()
        data["direct_ref_lookups"][0] = {
            "repository": "acme/app",
            "ref": "refs/heads/feature",
            "status": "ERROR",
            "error": "FORBIDDEN",
        }
        result = self.state(data)
        self.assertEqual(result["state"], "UNRESOLVED")
        self.assertNotIn("REF_ABSENT", result["reasons"])

    def test_missing_lookup_is_not_absence(self) -> None:
        data = copy_snapshot()
        data["direct_ref_lookups"] = []
        self.assertEqual(self.state(data)["state"], "UNRESOLVED")

    def test_changed_head_sha_is_stale(self) -> None:
        data = copy_snapshot()
        data["direct_ref_lookups"][0]["sha"] = SHA_B
        self.assertEqual(self.state(data)["state"], "STALE")

    def test_inventory_sha_disagreement_is_stale(self) -> None:
        data = copy_snapshot()
        data["branch_inventory"]["branches"][0]["sha"] = SHA_B
        self.assertEqual(self.state(data)["state"], "STALE")

    def test_same_ref_name_in_different_repository_does_not_match(self) -> None:
        data = copy_snapshot()
        data["branch_inventory"]["branches"][0]["repository"] = "other/app"
        result = self.state(data)
        self.assertEqual(result["state"], "PR_HEAD_RESOLVED")
        self.assertIsNone(result["branch_inventory_sha"])

    def test_branch_without_pr_is_preserved(self) -> None:
        data = copy_snapshot()
        data["branch_inventory"]["branches"].append(
            {
                "repository": "acme/app",
                "ref": "refs/heads/no-pr",
                "sha": SHA_B,
            }
        )
        result = reconcile_inventory(data)
        self.assertEqual(len(result["branches"]), 2)
        self.assertFalse(result["branches"][1]["has_open_pr_head"])

    def test_large_inventory_is_not_capped(self) -> None:
        data = copy_snapshot()
        data["branch_inventory"]["branches"] += [
            {
                "repository": "acme/app",
                "ref": f"refs/heads/branch-{index}",
                "sha": SHA_B,
            }
            for index in range(1500)
        ]
        self.assertEqual(len(reconcile_inventory(data)["branches"]), 1501)

    def test_duplicate_direct_lookup_is_rejected(self) -> None:
        data = copy_snapshot()
        data["direct_ref_lookups"].append(dict(data["direct_ref_lookups"][0]))
        with self.assertRaises(ValueError):
            reconcile_inventory(data)


if __name__ == "__main__":
    unittest.main()
