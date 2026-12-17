# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Tests for metadata-only Harvard Dataverse qualification."""

from __future__ import annotations

import json
import unittest
from urllib.parse import quote

import requests

import scripts.inspect_fashion_retail_dataverse as dataverse


class FakeResponse:
    def __init__(self, status_code: int, payload: dict, headers: dict[str, str] | None = None):
        self.status_code = status_code
        self.headers = headers or {}
        self.payload = payload
        self.content = json.dumps(payload).encode()
        self.text = self.content.decode()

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
        self.request_headers: list[dict[str, str]] = []

    def get(
        self,
        url: str,
        headers: dict[str, str] | None = None,
        timeout: tuple[int, int] = (15, 60),
        allow_redirects: bool = True,
    ) -> FakeResponse:
        self.urls.append(url)
        self.request_headers.append(headers or {})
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
            "license": {
                "name": "CC0 1.0",
                "uri": "https://creativecommons.org/publicdomain/zero/1.0/",
            },
            "termsOfUseAndAccess": {"termsOfUse": "Example terms", "restrictions": "None"},
            "metadataBlocks": {
                "citation": {
                    "fields": [
                        {"typeName": "title", "value": "Fashion Retail Replication Data"},
                        {"typeName": "author", "value": [{"authorName": "Example Author"}]},
                        {
                            "typeName": "dsDescription",
                            "value": [{"dsDescriptionValue": "Research data"}],
                        },
                        {
                            "typeName": "datasetContact",
                            "value": [{"datasetContactEmail": "private@example.org"}],
                        },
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

    def test_401_uses_exact_anonymous_search_and_datacite_metadata(self) -> None:
        search = {
            "status": "OK",
            "data": {
                "items": [
                    {
                        "global_id": f"doi:{dataverse.DOI}",
                        "name": "Fashion Retail Replication Data",
                        "url": "https://dataverse.harvard.edu/dataset.xhtml",
                    },
                    {"global_id": "doi:10.7910/DVN/OTHER123", "name": "Other record"},
                ]
            },
        }
        datacite = {
            "data": {
                "attributes": {
                    "doi": dataverse.DOI,
                    "titles": [{"title": "Fashion Retail Replication Data"}],
                    "publisher": "Harvard Dataverse",
                    "publicationYear": 2025,
                    "rightsList": [
                        {
                            "rights": "CC0 1.0",
                            "rightsUri": "https://creativecommons.org/publicdomain/zero/1.0/",
                        }
                    ],
                }
            }
        }
        session = FakeSession(
            [
                FakeResponse(401, {"status": "ERROR", "message": "Authentication required"}),
                FakeResponse(200, search),
                FakeResponse(200, {"status": "OK", "data": {"items": []}}),
                FakeResponse(200, {"status": "OK", "data": {"items": []}}),
                FakeResponse(302, {}, {"Location": "https://dataverse.harvard.edu/dataset.xhtml"}),
                FakeResponse(200, datacite),
            ]
        )

        report = dataverse.inspect_dataset(session)

        self.assertFalse(report["metadata_retrieved"])
        self.assertEqual(report["dataset_api_http_status"], 401)
        self.assertEqual(report["public_search"]["doi_literal"]["exact_doi_match_count"], 1)
        self.assertEqual(report["datacite"]["doi"], dataverse.DOI)
        self.assertEqual(report["datacite"]["publicationYear"], 2025)
        self.assertEqual(len(session.urls), 6)
        self.assertIn("/api/search?", session.urls[1])
        self.assertIn("api.datacite.org/dois/", session.urls[5])
        self.assertEqual(
            report["doi_resolution"]["location"],
            "https://dataverse.harvard.edu/dataset.xhtml",
        )

    def test_404_still_checks_public_search_and_doi_registries(self) -> None:
        empty = {"status": "OK", "data": {"items": []}}
        session = FakeSession(
            [
                FakeResponse(404, {"status": "ERROR", "message": "Dataset not found"}),
                FakeResponse(200, empty),
                FakeResponse(200, empty),
                FakeResponse(200, empty),
                FakeResponse(404, {"message": "DOI not found"}),
                FakeResponse(404, {"errors": [{"status": "404", "title": "Not found"}]}),
            ]
        )

        report = dataverse.inspect_dataset(session)

        self.assertFalse(report["metadata_retrieved"])
        self.assertEqual(report["dataset_api_http_status"], 404)
        self.assertEqual(report["public_search"]["doi_literal"]["exact_doi_match_count"], 0)
        self.assertEqual(report["datacite"]["http_status"], 404)
        self.assertEqual(report["doi_resolution"]["http_status"], 404)
        self.assertIn("returned HTTP 404", report["stop_reason"])

    def test_401_does_not_promote_a_different_search_result(self) -> None:
        other = {
            "status": "OK",
            "data": {"items": [{"global_id": "doi:10.7910/DVN/OTHER123", "name": "Other record"}]},
        }
        empty = {"status": "OK", "data": {"items": []}}
        datacite = {"data": {"attributes": {"doi": dataverse.DOI}}}
        session = FakeSession(
            [
                FakeResponse(401, {"message": "Authentication required"}),
                FakeResponse(200, other),
                FakeResponse(200, empty),
                FakeResponse(200, empty),
                FakeResponse(302, {}, {"Location": "https://dataverse.harvard.edu/"}),
                FakeResponse(200, datacite),
            ]
        )

        report = dataverse.inspect_dataset(session)

        self.assertEqual(report["public_search"]["doi_literal"]["exact_doi_match_count"], 0)
        self.assertEqual(
            report["public_search"]["doi_literal"]["results"][0]["global_id"],
            "doi:10.7910/DVN/OTHER123",
        )

    def test_api_token_is_sent_only_to_the_dataverse_dataset_endpoint(self) -> None:
        empty = {"status": "OK", "data": {"items": []}}
        datacite = {"data": {"attributes": {"doi": dataverse.DOI}}}
        session = FakeSession(
            [
                FakeResponse(401, {"message": "Authentication required"}),
                FakeResponse(200, empty),
                FakeResponse(200, empty),
                FakeResponse(200, empty),
                FakeResponse(302, {}, {"Location": "https://dataverse.harvard.edu/"}),
                FakeResponse(200, datacite),
            ]
        )

        report = dataverse.inspect_dataset(session, api_token="secret-test-token")

        self.assertTrue(report["api_token_configured"])
        for headers in session.request_headers[:4]:
            self.assertEqual(headers["X-Dataverse-key"], "secret-test-token")
        self.assertNotIn("X-Dataverse-key", session.request_headers[4])
        self.assertNotIn("X-Dataverse-key", session.request_headers[5])

    def test_rejects_non_ok_dataverse_api_status(self) -> None:
        session = FakeSession([FakeResponse(200, {"status": "ERROR", "data": {}})])
        with self.assertRaises(ValueError):
            dataverse.inspect_dataset(session)


if __name__ == "__main__":
    unittest.main()
