# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Bounded, ephemeral qualification of the public Avlijas/Dryad dataset."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import tempfile
import zipfile
from pathlib import Path
from typing import Any
from urllib.parse import quote, urljoin

import requests

DOI = "10.5061/dryad.dr7sqv9x7"
BASE = "https://datadryad.org/api/v2"
USER_AGENT = "demand-forecast-kit/1.0 (bounded public Dryad qualification)"
MAX_FILE_BYTES = 25 * 1024 * 1024
MAX_TOTAL_BYTES = 50 * 1024 * 1024
SUPPORTED = {".csv", ".tsv", ".parquet", ".zip"}


def get_json(session: requests.Session, url: str) -> tuple[dict[str, Any], int]:
    response = session.get(url, timeout=(15, 45))
    status = response.status_code
    response.raise_for_status()
    value = response.json()
    if not isinstance(value, dict):
        raise ValueError(f"Expected JSON object from {url}")
    return value, status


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


def hrefs(value: Any) -> list[str]:
    result: list[str] = []
    if isinstance(value, dict):
        for key, child in value.items():
            if key in {"download", "content", "stash:download"} and isinstance(child, dict):
                href = child.get("href")
                if isinstance(href, str):
                    result.append(href)
            result.extend(hrefs(child))
    elif isinstance(value, list):
        for child in value:
            result.extend(hrefs(child))
    return list(dict.fromkeys(result))


def inspect_table(path: Path, name: str) -> dict[str, Any]:
    if path.suffix.lower() == ".parquet":
        import polars as pl

        frame = pl.read_parquet(path)
        return {
            "name": name,
            "rows": frame.height,
            "columns": frame.width,
            "schema": {key: str(value) for key, value in frame.schema.items()},
        }
    with path.open("r", encoding="utf-8-sig", errors="replace", newline="") as stream:
        sample = stream.read(8192)
        stream.seek(0)
        delimiter = "\t" if path.suffix.lower() == ".tsv" else ","
        try:
            delimiter = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
        except csv.Error:
            pass
        reader = csv.reader(stream, delimiter=delimiter)
        header = next(reader, [])
        rows = sum(1 for _ in reader)
    return {"name": name, "rows": rows, "columns": len(header), "schema": header}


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
        "files": [],
        "tables": [],
        "limits": {
            "max_file_bytes": MAX_FILE_BYTES,
            "max_total_download_bytes": MAX_TOTAL_BYTES,
            "raw_files_committed": False,
            "raw_files_uploaded": False,
        },
    }

    try:
        dataset, _ = get_json(session, dataset_url)
    except requests.HTTPError as error:
        status = error.response.status_code if error.response is not None else None
        report.update({"api_status": status, "stop_reason": "dataset metadata unavailable"})
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2))
        return

    report["api_status"] = 200
    report["dataset"] = {
        key: dataset.get(key)
        for key in (
            "identifier", "title", "publicationDate", "lastModificationDate",
            "versionNumber", "versionStatus", "curationStatus", "visibility",
            "license", "storageSize", "abstract", "methods", "usageNotes",
        )
        if dataset.get(key) is not None
    }
    version_href = next(
        (
            child.get("href")
            for key, child in (dataset.get("_links") or {}).items()
            if key in {"stash:version", "version"} and isinstance(child, dict)
            and isinstance(child.get("href"), str)
        ),
        None,
    )
    if not version_href:
        versions_url = f"{dataset_url}/versions"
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
                    if key in {"stash:files", "files"} and isinstance(child, dict)
                    and isinstance(child.get("href"), str)
                ),
                None,
            )
            if not files_url:
                version_id = version.get("id")
                if version_id is not None:
                    files_url = f"/api/v2/versions/{version_id}/files"
            if files_url:
                file_listing, _ = get_json(session, urljoin("https://datadryad.org", files_url))
                for item in nested_items(file_listing):
                    report["files"].append({
                        "id": item.get("id"),
                        "name": item.get("path") or item.get("fileName") or item.get("filename"),
                        "size_bytes": item.get("size"),
                        "mime_type": item.get("mimeType"),
                        "digest": item.get("digest"),
                        "digest_type": item.get("digestType"),
                    })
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

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8")
    print(json.dumps({
        "doi": DOI,
        "title": (report.get("dataset") or {}).get("title"),
        "license": (report.get("dataset") or {}).get("license"),
        "version": (report.get("dataset") or {}).get("versionNumber"),
        "file_count": len(report["files"]),
        "files": report["files"],
        "stop_reason": report.get("stop_reason"),
        "report": str(args.output),
    }, indent=2))


if __name__ == "__main__":
    main()
