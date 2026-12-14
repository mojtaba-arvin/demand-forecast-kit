# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Tests for bounded public Dryad DOI lookup."""

from __future__ import annotations

import unittest
from urllib.parse import quote

import requests

from scripts.inspect_dryad_retail_source import (
    BASE,
    discover_related_datasets,
    identifier_matches,
    resolve_public_dataset,
)


DOI = "10.5061/dryad.dr7sqv9x7"


class FakeResponse:
    def __init__(self, status_code: int, payload: dict):
        self.status_code = status_code
        self.payload = payload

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

    def get(self, url: str, timeout: tuple[int, int]) -> FakeResponse:
        self.urls.append(url)
        return self.responses.pop(0)


class DryadPublicLookupTests(unittest.TestCase):
    def test_direct_metadata_success_does_not_search(self) -> None:
        dataset = {"identifier": f"doi:{DOI}", "title": "Verified dataset"}
        session = FakeSession([FakeResponse(200, dataset)])

        result, lookup = resolve_public_dataset(session, DOI)

        self.assertEqual(result, dataset)
        self.assertEqual(lookup["lookup_method"], "direct")
        self.assertEqual(lookup["direct_api_status"], 200)
        self.assertEqual(len(session.urls), 1)

    def test_direct_404_uses_exact_public_doi_search_match(self) -> None:
        dataset = {"identifier": f"doi:{DOI}", "title": "Search result"}
        search = {"_embedded": {"stash:datasets": [dataset]}}
        session = FakeSession([FakeResponse(404, {}), FakeResponse(200, search)])

        result, lookup = resolve_public_dataset(session, DOI)

        self.assertEqual(result, dataset)
        self.assertEqual(lookup["lookup_method"], "public_doi_search")
        self.assertEqual(lookup["direct_api_status"], 404)
        self.assertEqual(lookup["search_api_status"], 200)
        self.assertEqual(lookup["exact_doi_match_count"], 1)
        self.assertIn(f"doi={quote(DOI, safe='')}", session.urls[1])
        self.assertIn("per_page=10", session.urls[1])
        self.assertEqual(session.urls[0], f"{BASE}/datasets/{quote(f'doi:{DOI}', safe='')}")

    def test_search_does_not_accept_a_similar_but_different_doi(self) -> None:
        other = {"identifier": "doi:10.5061/dryad.dr7sqvbcd", "title": "Different dataset"}
        search = {"_embedded": {"stash:datasets": [other]}}
        session = FakeSession([FakeResponse(404, {}), FakeResponse(200, search)])

        result, lookup = resolve_public_dataset(session, DOI)

        self.assertIsNone(result)
        self.assertEqual(lookup["exact_doi_match_count"], 0)
        self.assertEqual(lookup["stop_reason"], "DOI not found in public search results")

    def test_related_title_author_candidates_are_reported_not_promoted(self) -> None:
        candidate = {
            "identifier": "doi:10.5061/dryad.other123",
            "title": "Related retail dataset",
            "license": "CC0-1.0",
        }
        empty = {"_embedded": {"stash:datasets": []}}
        related = {"_embedded": {"stash:datasets": [candidate]}}
        session = FakeSession(
            [
                FakeResponse(200, empty),
                FakeResponse(200, empty),
                FakeResponse(200, empty),
                FakeResponse(200, related),
            ]
        )

        candidates, lookup = discover_related_datasets(
            session,
            "Measuring the Effects of Automatic Replenishment on Product Availability in Retail Stores",
            "Avlijas",
            "10.3390/su13031391",
        )

        self.assertEqual(candidates[0]["identifier"], candidate["identifier"])
        self.assertEqual(lookup["exact_title_and_author"]["result_count"], 0)
        self.assertEqual(lookup["author_only"]["result_count"], 0)
        self.assertEqual(lookup["related_article_doi"]["result_count"], 0)
        self.assertEqual(lookup["related_work_identifier"]["result_count"], 1)
        self.assertFalse(identifier_matches(candidates[0]["identifier"], DOI))
        self.assertIn("q=", session.urls[0])
        self.assertIn("author=Avlijas", session.urls[0])
        self.assertIn("relatedId=10.3390%2Fsu13031391", session.urls[2])
        self.assertIn("relatedWorkIdentifier=10.3390%2Fsu13031391", session.urls[3])
        self.assertIn("relatedWorkRelationship=article", session.urls[3])


if __name__ == "__main__":
    unittest.main()
