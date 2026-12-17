# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Tests for metadata-only Harvard Dataverse qualification."""

from __future__ import annotations

import unittest
from urllib.parse import quote

import requests

import scripts.inspect_fashion_retail_dataverse as dataverse


class FakeResponse:
    def __init__(self, status_code: int, payload: dict):
        self.status_code = status_code
        self.payload = payload
        self.content = b"{}"

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            error = requests.HTTPError(f"HTTP {self.status_code}")
            error.response = self
            raise error

    def json(self) -> dict:
        return self.payload


class FakeSession:
    def __init__(self, responses: list[FakeResponse]):
        self.responses = responses
        self.urls: list[str] = []
        self.headers: dict[str, str] = {}

    def get(self, url: str, timeout: tuple[int, int]) -> FakeResponse:
        self.urls.append(url)
        return self.responses.pop(0)


def valid_dataset() -> dict:
    return {
        "protocol": "doi",
        "authority": "10.7910",
        "identifier": "DVN/PZC0N9",
        "id": 12345,
        "latestVersion": {
            "versionNumber": 1,
            "versionState": "RELEASED",
            "releaseTime": "2025-06-01T00:00:00Z",
            "license": {"name": "CC0 1.0", "uri": "https://creativecommons.org/publicdomain/zero/1.0/"},
            "termsOfUseAndAccess": {"termsOfUse": "Example terms", "restrictions": "None"},
            "metadataBlocks": {
                "citation": {
                    "fields": [
                        {"typeName": "title", "value": "Fashion Retail Replication Data"},
                        {"typeName": "author", "value": [{"authorName": "Example Author"}]},
                        {"typeName": "dsDescription", "value": [{"dsDescriptionValue": "Research data"}]},
                        {"typeName": "datasetContact", "value": [{"datasetContactEmail": "private@example.org"}]},
                    ]
                }
            },
            "files": [
                {
                    "directoryLabel": "data",
                    "dataFile": {
                        "id": 987,
                        "filename": "inventory.csv",
                        "filesize": 4096,
                        "contentType": "text/csv",
                        "checksum": {"type": "MD5", "value": "abc"},
                        "restricted": False,
                        "tabularData": {"id": 1},
                    },
                },
                {
                    "dataFile": {
                        "id": 988,
                        "filename": "restricted.csv",
                        "filesize": 2048,
                        "contentType": "text/csv",
                        "restricted": True,
                    }
                },
            ],
        },
    }


class DataverseMetadataTests(unittest.TestCase):
    def test_api_url_uses_exact_persistent_id(self) -> None:
        url = dataverse.persistent_id_url(dataverse.DOI)
        self.assertIn("/api/datasets/:persistentId/", url)
        self.assertIn(quote(f"doi:{dataverse.DOI}", safe=""), url)

    def test_reconstructs_and_verifies_exact_doi(self) -> None:
        self.assertEqual(
            dataverse.normalize_persistent_id(valid_dataset()),
            f"doi:{dataverse.DOI}",
        )

    def test_extracts_metadata_and_file_inventory_without_contact_details(self) -> None:
        session = FakeSession([FakeResponse(200, {"status": "OK", "data": valid_dataset()})])
        report = dataverse.inspect_dataset(session)

        self.assertTrue(report["metadata_retrieved"])
        self.assertEqual(report["returned_persistent_id"], f"doi:{dataverse.DOI}")
        self.assertEqual(report["version"]["versionNumber"], 1)
        self.assertEqual(report["license"]["name"], "CC0 1.0")
        self.assertEqual(report["file_count"], 2)
        self.assertEqual(report["restricted_file_count"], 1)
        self.assertEqual(report["tabular_file_count"], 1)
        self.assertNotIn("datasetContact", report["citation"])
        self.assertTrue(report["limits"]["metadata_only"])
        self.assertFalse(report["dataset_files_downloaded"])
        self.assertIn("persistentId=", session.urls[0])

    def test_refuses_a_dataset_with_a_different_persistent_id(self) -> None:
        dataset = valid_dataset()
        dataset["identifier"] = "DVN/OTHER123"
        session = FakeSession([FakeResponse(200, {"status": "OK", "data": dataset})])

        report = dataverse.inspect_dataset(session)

        self.assertFalse(report["metadata_retrieved"])
        self.assertEqual(
            report["stop_reason"],
            "API response did not prove an exact persistent-ID match",
        )

    def test_rejects_non_ok_dataverse_api_status(self) -> None:
        session = FakeSession([FakeResponse(200, {"status": "ERROR", "data": {}})])
        with self.assertRaises(ValueError):
            dataverse.inspect_dataset(session)


if __name__ == "__main__":
    unittest.main()
