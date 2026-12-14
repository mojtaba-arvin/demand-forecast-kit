# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Bounded, ephemeral qualification of the public Avlijas/Dryad dataset."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any
from urllib.parse import quote, urljoin

import requests

DOI = "10.5061/dryad.dr7sqv9x7"
DATASET_TITLE = (
    "Measuring the Effects of Automatic Replenishment on Product Availability in Retail "
    "Stores"
)
DATASET_AUTHOR = "Avlijas"
ARTICLE_DOI = "10.3390/su13031391"
BASE = "https://datadryad.org/api/v2"
USER_AGENT = "demand-forecast-kit/1.0 (bounded public Dryad qualification)"


def get_json(session: requests.Session, url: str) -> tuple[dict[str, Any], int]:
    response = session.get(url, timeout=(15, 45))
    status = response.status_code
    response.raise_for_status()
    value = response.json()
    if not isinstance(value, dict):
        raise ValueError(f"Expected JSON object from {url}")
    return value, status


def identifier_matches(value: Any, doi: str) -> bool:
    """Match a Dryad search result only when its canonical identifier is exact."""
    identifier = str(value or "").strip()
    if identifier.casefold().startswith("doi:"):
        identifier = identifier[4:]
    return identifier.casefold() == doi.casefold()


def resolve_public_dataset(
    session: requests.Session, doi: str
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    """Try the canonical DOI endpoint, then Dryad's anonymous DOI search filter."""
    encoded = quote(f"doi:{doi}", safe="")
    dataset_url = f"{BASE}/datasets/{encoded}"
    lookup: dict[str, Any] = {
        "direct_api_url": dataset_url,
        "lookup_method": "direct",
    }

    try:
        dataset, status = get_json(session, dataset_url)
        lookup["direct_api_status"] = status
        return dataset, lookup
    except requests.HTTPError as error:
        status = error.response.status_code if error.response is not None else None
        lookup["direct_api_status"] = status
        if status != 404:
            lookup["stop_reason"] = "direct DOI metadata request failed"
            return None, lookup

    # Dryad's public Search API accepts the doi filter. Keep the query exact:
    # never promote a title/author-only or fuzzy match to the requested DOI.
    search_url = f"{BASE}/search?doi={quote(doi, safe='')}&per_page=10"
    lookup["search_api_url"] = search_url
    lookup["lookup_method"] = "public_doi_search"

    try:
        search, status = get_json(session, search_url)
    except requests.HTTPError as error:
        status = error.response.status_code if error.response is not None else None
        lookup["search_api_status"] = status
        lookup["stop_reason"] = "public DOI search request failed"
        return None, lookup

    lookup["search_api_status"] = status
    embedded = search.get("_embedded")
    candidates = embedded.get("stash:datasets", []) if isinstance(embedded, dict) else []
    if not isinstance(candidates, list):
        candidates = []

    exact = [
        item
        for item in candidates
        if isinstance(item, dict) and identifier_matches(item.get("identifier"), doi)
    ]
    lookup["search_result_count"] = len(candidates)
    lookup["exact_doi_match_count"] = len(exact)

    if len(exact) == 1:
        return exact[0], lookup
    if len(exact) > 1:
        lookup["stop_reason"] = "public DOI search returned multiple exact matches"
    else:
        lookup["stop_reason"] = "DOI not found in public search results"
    return None, lookup



def discover_related_datasets(
    session: requests.Session, title: str, author: str, article_doi: str
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Find possible alternate records without treating them as the requested DOI."""
    searches = {
        "exact_title_and_author": (
            f"{BASE}/search?q={quote(chr(34) + title + chr(34), safe='')}"
            f"&author={quote(author, safe='')}&per_page=10"
        ),
        "author_only": f"{BASE}/search?author={quote(author, safe='')}&per_page=10",
        "related_article_doi": (
            f"{BASE}/search?relatedId={quote(article_doi, safe='')}&per_page=10"
        ),
        "related_work_identifier": (
            f"{BASE}/search?relatedWorkIdentifier={quote(article_doi, safe='')}"
            "&relatedWorkRelationship=article&per_page=10"
        ),
    }
    by_identifier: dict[str, dict[str, Any]] = {}
    evidence: dict[str, Any] = {}

    for search_name, url in searches.items():
        try:
            search, status = get_json(session, url)
        except requests.HTTPError as error:
            status = error.response.status_code if error.response is not None else None
            evidence[search_name] = {
                "url": url,
                "status": status,
                "error": "related search request failed",
            }
            continue

        embedded = search.get("_embedded")
        results = embedded.get("stash:datasets", []) if isinstance(embedded, dict) else []
        if not isinstance(results, list):
            results = []
        evidence[search_name] = {
            "url": url,
            "status": status,
            "result_count": len(results),
        }
        for item in results:
            if not isinstance(item, dict):
                continue
            candidate = {
                key: item.get(key)
                for key in (
                    "identifier",
                    "title",
                    "publicationDate",
                    "license",
                    "curationStatus",
                    "versionNumber",
                )
                if item.get(key) is not None
            }
            identity = str(candidate.get("identifier") or candidate.get("title") or "")
            if identity:
                by_identifier[identity] = candidate

    return list(by_identifier.values()), evidence


def nested_items(value: Any) -> list[dict[str, Any]]:
    """Extract file-like records from HAL and list-style Dryad responses."""
    found: list[dict[str, Any]] = []
    if isinstance(value, dict):
        if any(key in value for key in ("fileName", "filename", "path")) and any(
            key in value for key in ("size", "id", "mimeType")
        ):
            found.append(value)
        for child in value.values():
            found.extend(nested_items(child))
    elif isinstance(value, list):
        for child in value:
            found.extend(nested_items(child))
    unique: dict[str, dict[str, Any]] = {}
    for item in found:
        identity = str(item.get("id") or item.get("path") or item.get("fileName"))
        unique[identity] = item
    return list(unique.values())


def write_report(path: Path, report: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("artifacts/dryad-qualification.json"))
    args = parser.parse_args()

    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})
    encoded = quote(f"doi:{DOI}", safe="")
    dataset_url = f"{BASE}/datasets/{encoded}"
    report: dict[str, Any] = {
        "doi": DOI,
        "dataset_url": f"https://datadryad.org/dataset/doi:{DOI}",
        "api_url": dataset_url,
        "status": "unqualified",
        "lookup": {},
        "files": [],
        "tables": [],
        "limits": {
            "raw_files_committed": False,
            "raw_files_uploaded": False,
        },
    }

    dataset, lookup = resolve_public_dataset(session, DOI)
    report["lookup"] = lookup
    report["api_status"] = lookup.get("direct_api_status")
    if dataset is None:
        candidates, related_search = discover_related_datasets(
            session, DATASET_TITLE, DATASET_AUTHOR, ARTICLE_DOI
        )
        report["related_title_author_search"] = related_search
        report["related_candidates"] = candidates
        if candidates:
            report["stop_reason"] = (
                "exact DOI unavailable; related title/author candidates require "
                "independent identity verification"
            )
        else:
            report["stop_reason"] = (
                "DOI not found by direct lookup or exact DOI search; "
                "no related title/author record was found"
            )
        write_report(args.output, report)
        print(json.dumps(report, indent=2))
        return

    report["api_status"] = 200
    report["dataset"] = {
        key: dataset.get(key)
        for key in (
            "identifier",
            "title",
            "publicationDate",
            "lastModificationDate",
            "versionNumber",
            "versionStatus",
            "curationStatus",
            "visibility",
            "license",
            "storageSize",
            "abstract",
            "methods",
            "usageNotes",
        )
        if dataset.get(key) is not None
    }
    version_href = next(
        (
            child.get("href")
            for key, child in (dataset.get("_links") or {}).items()
            if key in {"stash:version", "version"}
            and isinstance(child, dict)
            and isinstance(child.get("href"), str)
        ),
        None,
    )
    if not version_href:
        versions_url = f"{BASE}/datasets/{encoded}/versions"
        try:
            versions, _ = get_json(session, versions_url)
            candidates = nested_items(versions)
            version_id = next(
                (item.get("id") for item in candidates if item.get("id") is not None),
                None,
            )
            if version_id is not None:
                version_href = f"/api/v2/versions/{version_id}"
        except requests.RequestException as error:
            report["versions_error"] = str(error)

    if not version_href:
        report["stop_reason"] = "public version metadata link not available"
    else:
        version_url = urljoin("https://datadryad.org", version_href)
        try:
            version, _ = get_json(session, version_url)
            files_url = next(
                (
                    child.get("href")
                    for key, child in (version.get("_links") or {}).items()
                    if key in {"stash:files", "files"}
                    and isinstance(child, dict)
                    and isinstance(child.get("href"), str)
                ),
                None,
            )
            if not files_url:
                version_id = version.get("id")
                if version_id is not None:
                    files_url = f"/api/v2/versions/{version_id}/files"
            if files_url:
                file_listing, _ = get_json(
                    session, urljoin("https://datadryad.org", files_url)
                )
                for item in nested_items(file_listing):
                    report["files"].append(
                        {
                            "id": item.get("id"),
                            "name": item.get("path")
                            or item.get("fileName")
                            or item.get("filename"),
                            "size_bytes": item.get("size"),
                            "mime_type": item.get("mimeType"),
                            "digest": item.get("digest"),
                            "digest_type": item.get("digestType"),
                        }
                    )
            else:
                report["stop_reason"] = "public file inventory link not available"
        except requests.RequestException as error:
            report["files_error"] = str(error)
            report["stop_reason"] = "public version or file inventory unavailable"

    license_value = str(dataset.get("license") or "").casefold()
    cc0 = "cc0" in license_value or "creativecommons.org/publicdomain/zero" in license_value
    report["rights"] = {
        "dataset_license": dataset.get("license"),
        "cc0_confirmed_in_dataset_metadata": cc0,
        "article_license_not_substituted_for_dataset_license": True,
    }

    # Dryad's file-download endpoints may require API credentials. Never use
    # credentials or reviewer-share URLs in this owner-authorized public-only run.
    if report["files"] and not cc0:
        report["stop_reason"] = "dataset metadata does not explicitly identify CC0"
    elif report["files"] and cc0:
        report["stop_reason"] = (
            "metadata and file inventory retrieved; no credential-free public file "
            "download URL was established by the metadata response"
        )

    write_report(args.output, report)
    print(
        json.dumps(
            {
                "doi": DOI,
                "title": (report.get("dataset") or {}).get("title"),
                "license": (report.get("dataset") or {}).get("license"),
                "version": (report.get("dataset") or {}).get("versionNumber"),
                "lookup": report["lookup"],
                "file_count": len(report["files"]),
                "files": report["files"],
                "stop_reason": report.get("stop_reason"),
                "report": str(args.output),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
