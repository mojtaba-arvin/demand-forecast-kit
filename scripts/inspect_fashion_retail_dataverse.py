# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Retrieve public Harvard Dataverse metadata for the Fashion Retail candidate.

This is metadata-only: it never downloads dataset files or accepts a dataset
licence on the user's behalf. File access remains gated on explicit rights review.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any
from urllib.parse import quote

import requests

DOI = "10.7910/DVN/PZC0N9"
ARTICLE_DOI = "10.1177/10591478251317485"
BASE = "https://dataverse.harvard.edu/api"
USER_AGENT = "demand-forecast-kit/1.0 (metadata-only public Dataverse qualification)"
MAX_RESPONSE_BYTES = 25 * 1024 * 1024


def persistent_id_url(doi: str) -> str:
    """Build the documented Dataverse persistent-ID API endpoint."""
    return f"{BASE}/datasets/:persistentId/?persistentId={quote(f'doi:{doi}', safe='')}"


def normalize_persistent_id(dataset: dict[str, Any]) -> str | None:
    """Reconstruct Dataverse's canonical persistent ID from response fields."""
    direct = dataset.get("persistentId") or dataset.get("persistent_id")
    if isinstance(direct, str) and direct.strip():
        value = direct.strip()
        return value if value.casefold().startswith("doi:") else f"doi:{value}"

    protocol = dataset.get("protocol")
    authority = dataset.get("authority")
    identifier = dataset.get("identifier")
    if all(isinstance(value, str) and value.strip() for value in (protocol, authority, identifier)):
        return f"{protocol.strip()}:{authority.strip()}/{identifier.strip()}"
    if isinstance(identifier, str) and identifier.strip().casefold().startswith("doi:"):
        return identifier.strip()
    return None


def get_json(
    session: requests.Session,
    url: str,
    headers: dict[str, str] | None = None,
) -> tuple[dict[str, Any], int]:
    response = session.get(url, headers=headers, timeout=(10, 20))
    status = response.status_code
    response.raise_for_status()
    if len(response.content) > MAX_RESPONSE_BYTES:
        raise ValueError(f"Metadata response exceeded {MAX_RESPONSE_BYTES} bytes")
    payload = response.json()
    if not isinstance(payload, dict):
        raise ValueError(f"Expected a JSON object from {url}")
    if payload.get("status") not in (None, "OK"):
        raise ValueError(f"Dataverse API returned status {payload.get('status')!r}")
    return payload, status


def field_values(metadata_blocks: Any, block_name: str) -> dict[str, Any]:
    """Return citation fields without exposing contact details or arbitrary metadata."""
    if not isinstance(metadata_blocks, dict):
        return {}
    block = metadata_blocks.get(block_name)
    if not isinstance(block, dict):
        return {}
    fields = block.get("fields")
    if not isinstance(fields, list):
        return {}
    result: dict[str, Any] = {}
    allowed = {
        "title",
        "author",
        "dsDescription",
        "subject",
        "keyword",
        "dateOfDeposit",
        "dateOfCollection",
        "kindOfData",
        "producer",
        "productionDate",
        "timePeriodCovered",
        "geographicCoverage",
        "dataSources",
        "originOfSources",
        "characteristicOfSources",
        "accessToSources",
        "otherReferences",
    }
    for item in fields:
        if not isinstance(item, dict) or item.get("typeName") not in allowed:
            continue
        name = str(item["typeName"])
        value = item.get("value")
        if isinstance(value, list):
            cleaned = []
            for entry in value:
                if isinstance(entry, dict):
                    cleaned.append(
                        {
                            key: entry.get(key)
                            for key in (
                                "authorName",
                                "dsDescriptionValue",
                                "subject",
                                "keywordValue",
                                "date",
                            )
                            if entry.get(key) is not None
                        }
                    )
                elif isinstance(entry, (str, int, float, bool)):
                    cleaned.append(entry)
            result[name] = cleaned
        elif isinstance(value, (str, int, float, bool)):
            result[name] = value
        elif isinstance(value, dict):
            result[name] = {
                key: value.get(key)
                for key in ("dsDescriptionValue", "date")
                if value.get(key) is not None
            }
    return result


def license_summary(value: Any) -> dict[str, Any] | str | None:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return {key: value.get(key) for key in ("name", "uri", "url") if value.get(key) is not None}
    return None


def summarize_files(files: Any) -> list[dict[str, Any]]:
    if not isinstance(files, list):
        return []
    result: list[dict[str, Any]] = []
    for entry in files:
        if not isinstance(entry, dict):
            continue
        data_file = entry.get("dataFile")
        if not isinstance(data_file, dict):
            data_file = entry
        item = {
            "id": data_file.get("id"),
            "filename": data_file.get("filename") or data_file.get("name"),
            "filesize": data_file.get("filesize") or data_file.get("size"),
            "content_type": data_file.get("contentType") or data_file.get("content_type"),
            "checksum": data_file.get("checksum"),
            "restricted": data_file.get("restricted"),
            "directory_label": entry.get("directoryLabel"),
            "description": entry.get("description") or data_file.get("description"),
            "tabular_data": data_file.get("tabularData") is not None,
        }
        result.append({key: value for key, value in item.items() if value is not None})
    return result


def inspect_dataset(
    session: requests.Session,
    doi: str = DOI,
    api_token: str | None = None,
) -> dict[str, Any]:
    url = persistent_id_url(doi)
    report: dict[str, Any] = {
        "requested_doi": doi,
        "article_doi": ARTICLE_DOI,
        "api_url": url,
        "status": "unqualified",
        "metadata_retrieved": False,
        "dataset_files_downloaded": False,
        "raw_data_committed": False,
        "api_token_configured": bool(api_token),
    }
    try:
        payload, status = get_json(
            session,
            url,
            headers={"X-Dataverse-key": api_token} if api_token else None,
        )
    except requests.HTTPError as error:
        response = error.response
        http_status = response.status_code if response is not None else None
        report["dataset_api_http_status"] = http_status
        if response is not None:
            report["dataset_api_error"] = response.text[:1500]
        if http_status not in (401, 403, 404):
            raise

        # A native endpoint 401/403 can require an API token; 404 can mean
        # that no public dataset is registered under this PID. Try independent
        # public discovery routes and retain results without guessing identity.
        expected = f"doi:{doi}".casefold()
        search_queries = {
            "doi_literal": doi,
            "article_doi": ARTICLE_DOI,
            "title_phrase": "The Resilience of Fashion Retail Stores",
        }
        search_results: dict[str, Any] = {}
        for search_name, query in search_queries.items():
            search_url = f"{BASE}/search?q={quote(query, safe='')}&type=dataset&per_page=1000"
            try:
                search_payload, search_status = get_json(
                    session,
                    search_url,
                    headers={"X-Dataverse-key": api_token} if api_token else None,
                )
                search_data = search_payload.get("data")
                search_items = search_data.get("items", []) if isinstance(search_data, dict) else []
                if not isinstance(search_items, list):
                    search_items = []
                exact_matches = [
                    item
                    for item in search_items
                    if isinstance(item, dict)
                    and str(item.get("global_id") or item.get("identifier") or "").casefold()
                    == expected
                ]
                search_results[search_name] = {
                    "http_status": search_status,
                    "result_count": len(search_items),
                    "exact_doi_match_count": len(exact_matches),
                    "exact_matches": [
                        {
                            key: item.get(key)
                            for key in ("global_id", "name", "url", "description", "published_at")
                            if item.get(key) is not None
                        }
                        for item in exact_matches
                    ],
                    "results": [
                        {
                            key: item.get(key)
                            for key in ("global_id", "name", "url", "description", "published_at")
                            if item.get(key) is not None
                        }
                        for item in search_items[:20]
                    ],
                }
            except requests.RequestException as search_error:
                search_response = search_error.response
                search_results[search_name] = {
                    "http_status": (
                        search_response.status_code if search_response is not None else None
                    ),
                    "error_type": type(search_error).__name__,
                    "error_body": (
                        search_response.text[:1000] if search_response is not None else None
                    ),
                }
        report["public_search"] = search_results

        try:
            doi_response = session.get(
                f"https://doi.org/{quote(doi, safe='/')}",
                headers={"Accept": "application/vnd.citationstyles.csl+json"},
                timeout=(15, 60),
                allow_redirects=False,
            )
            report["doi_resolution"] = {
                "http_status": doi_response.status_code,
                "location": doi_response.headers.get("Location"),
                "content_type": doi_response.headers.get("Content-Type"),
            }
        except requests.RequestException as doi_error:
            doi_response = doi_error.response
            report["doi_resolution"] = {
                "http_status": doi_response.status_code if doi_response is not None else None,
                "error_type": type(doi_error).__name__,
            }

        datacite_url = f"https://api.datacite.org/dois/{quote(doi, safe='')}"
        try:
            datacite_payload, datacite_status = get_json(session, datacite_url)
            attributes = datacite_payload.get("data", {}).get("attributes", {})
            datacite_fields = {
                key: attributes.get(key)
                for key in (
                    "doi",
                    "titles",
                    "creators",
                    "publisher",
                    "publicationYear",
                    "version",
                    "dates",
                    "rightsList",
                    "url",
                    "relatedIdentifiers",
                )
                if attributes.get(key) is not None
            }
            report["datacite"] = {"http_status": datacite_status, **datacite_fields}
        except requests.RequestException as datacite_error:
            datacite_response = datacite_error.response
            report["datacite"] = {
                "http_status": (
                    datacite_response.status_code if datacite_response is not None else None
                ),
                "error_type": type(datacite_error).__name__,
                "error_body": (
                    datacite_response.text[:1000] if datacite_response is not None else None
                ),
            }

        report["stop_reason"] = (
            f"Harvard Dataverse native dataset metadata endpoint returned HTTP {http_status}. "
            "Public Dataverse searches (DOI, article DOI, title), DOI resolution, and DataCite "
            "metadata were attempted independently. Exact public record, version, file manifest, "
            "file restrictions, and dataset terms remain unverified; "
            "no API token was supplied or inferred."
        )
        return report

    dataset = payload.get("data")
    if not isinstance(dataset, dict):
        report["stop_reason"] = "API response did not contain a dataset object"
        report["http_status"] = status
        return report

    returned_id = normalize_persistent_id(dataset)
    expected_id = f"doi:{doi}".casefold()
    if returned_id is None or returned_id.casefold() != expected_id:
        report.update(
            {
                "http_status": status,
                "returned_persistent_id": returned_id,
                "stop_reason": "API response did not prove an exact persistent-ID match",
            }
        )
        return report

    latest = dataset.get("latestVersion")
    if not isinstance(latest, dict):
        latest = {}
    metadata_blocks = latest.get("metadataBlocks")
    citation = field_values(metadata_blocks, "citation")
    files = summarize_files(latest.get("files"))
    terms = latest.get("termsOfUseAndAccess")
    if not isinstance(terms, dict):
        terms = {}

    license_value = latest.get("license") or dataset.get("license")
    report.update(
        {
            "http_status": status,
            "metadata_retrieved": True,
            "returned_persistent_id": returned_id,
            "dataset_id": dataset.get("id"),
            "version": {
                key: latest.get(key)
                for key in (
                    "versionNumber",
                    "versionMinorNumber",
                    "versionState",
                    "releaseTime",
                    "lastUpdateTime",
                )
                if latest.get(key) is not None
            },
            "citation": citation,
            "license": license_summary(license_value),
            "terms_of_use_and_access": {
                key: terms.get(key)
                for key in (
                    "termsOfUse",
                    "confidentialityDeclaration",
                    "specialPermissions",
                    "restrictions",
                    "citationRequirements",
                    "depositorRequirements",
                    "conditions",
                    "disclaimer",
                )
                if terms.get(key) is not None
            },
            "file_count": len(files),
            "files": files,
            "restricted_file_count": sum(
                1 for item in files if item.get("restricted") is True
            ),
            "tabular_file_count": sum(
                1 for item in files if item.get("tabular_data") is True
            ),
            "limits": {
                "metadata_only": True,
                "no_file_downloads": True,
                "no_credentials_used": True,
                "no_dataset_license_assumed": True,
            },
            "stop_reason": (
                "Metadata and file inventory retrieved. Dataset-specific rights and file-level "
                "access must be reviewed before any file download or reuse."
            ),
        }
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("artifacts/fashion-retail-dataverse-metadata.json"),
    )
    args = parser.parse_args()

    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        report = inspect_dataset(session, api_token=os.environ.get("DATAVERSE_API_TOKEN"))
    except requests.RequestException as error:
        status = error.response.status_code if error.response is not None else None
        report = {
            "requested_doi": DOI,
            "article_doi": ARTICLE_DOI,
            "api_url": persistent_id_url(DOI),
            "status": "unqualified",
            "metadata_retrieved": False,
            "dataset_files_downloaded": False,
            "raw_data_committed": False,
            "http_status": status,
            "stop_reason": f"Public metadata request failed: {type(error).__name__}",
        }
    except (ValueError, KeyError, TypeError) as error:
        report = {
            "requested_doi": DOI,
            "article_doi": ARTICLE_DOI,
            "api_url": persistent_id_url(DOI),
            "status": "unqualified",
            "metadata_retrieved": False,
            "dataset_files_downloaded": False,
            "raw_data_committed": False,
            "stop_reason": f"Metadata response validation failed: {type(error).__name__}",
        }

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "doi": DOI,
                "metadata_retrieved": report.get("metadata_retrieved"),
                "version": report.get("version"),
                "license": report.get("license"),
                "file_count": report.get("file_count"),
                "restricted_file_count": report.get("restricted_file_count"),
                "stop_reason": report.get("stop_reason"),
                "report": str(args.output),
            },
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
