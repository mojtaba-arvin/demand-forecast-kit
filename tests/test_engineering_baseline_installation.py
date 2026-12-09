from __future__ import annotations

import hashlib
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POLICY_DIR = ROOT / ".github" / "policies" / "engineering" / "v1"
LOCK_PATH = POLICY_DIR / "SOURCE.lock.json"
CONFIG_PATH = ROOT / ".github" / "engineering-policy.json"


def git_blob_sha1(content: bytes) -> str:
    header = f"blob {len(content)}\0".encode("ascii")
    return hashlib.sha1(header + content).hexdigest()


class EngineeringBaselineInstallationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.lock = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
        self.config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))

    def test_source_revision_and_managed_blobs_are_pinned(self) -> None:
        self.assertEqual(
            self.lock["source_repository"], "mojtaba-arvin/github-repository-bootstrap"
        )
        self.assertEqual(
            self.lock["source_commit"],
            "f98bd1ba56c83ae046c239d3019965420575b523",
        )
        expected = {
            "README.md",
            "STANDARD.md",
            "engineering-policy.json",
            "engineering-policy.schema.json",
        }
        entries = self.lock["managed_files"]
        self.assertEqual({Path(item["path"]).name for item in entries}, expected)
        for item in entries:
            path = ROOT / item["path"]
            self.assertTrue(path.is_file(), item["path"])
            actual = git_blob_sha1(path.read_bytes())
            self.assertEqual(actual, item["source_blob_sha"], item["path"])

    def test_installed_policy_is_valid_json_and_keeps_advisory_boundaries(self) -> None:
        policy = json.loads((POLICY_DIR / "engineering-policy.json").read_text(encoding="utf-8"))
        schema = json.loads(
            (POLICY_DIR / "engineering-policy.schema.json").read_text(encoding="utf-8")
        )
        self.assertEqual(policy["policy_id"], "engineering-baseline")
        self.assertEqual(policy["policy_version"], "1.0.0")
        merge_gate = schema["properties"]["dataset_readiness"]["properties"]["merge_gate"]
        self.assertIs(merge_gate["const"], False)
        self.assertFalse(policy["dataset_readiness"]["merge_gate"])
        self.assertFalse(policy["dataset_readiness"]["enabled"])
        self.assertFalse(policy["inheritance"]["private_tooling_dependency"])

    def test_local_configuration_is_repository_owned_and_non_blocking(self) -> None:
        self.assertEqual(self.config["policy_id"], "engineering-baseline")
        self.assertEqual(self.config["policy_version"], "1.0.0")
        self.assertFalse(self.config["dataset_readiness"]["merge_gate"])
        self.assertFalse(self.config["dataset_readiness"]["enabled"])


if __name__ == "__main__":
    unittest.main()
