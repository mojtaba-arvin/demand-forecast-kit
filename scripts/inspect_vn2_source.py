# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Inspect the immutable VN2 Zenodo archive without publishing raw competition data."""

from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.request import Request, urlopen

ZENODO_RECORD_ID = 23265416
ZENODO_DOI = "10.5281/zenodo.23265416"
ZENODO_API_URL = f"https://zenodo.org/api/records/{ZENODO_RECORD_ID}"
MAX_ARCHIVE_BYTES = 500 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 2 * 1024 * 1024 * 1024
USER_AGENT = "demand-forecast-kit/1.0 (licensed public dataset provenance)"

EXPECTED_DATA_FILES = {
    "Week 0 - Sales.csv",
    "Week 0 - In Stock.csv",
    "Week 0 - Master.csv",
    "Week 0 - Initial State.csv",
    "Week 1 to 8 - Sales.csv",
}
REQUIRED_REVIEW_FILES = {
    "vn2_play.py",
    "vn2_simulate.py",
    "vn2_benchmark.py",
}
OPTIONAL_REVIEW_FILES = {
    "README",
    "README.md",
    "README.txt",
    "LICENSE",
    "LICENSE.txt",
}


def _get_json(url: str) -> dict[str, Any]:
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urlopen(request, timeout=60) as response:
        return json.load(response)


def _download(url: str, target: Path, expected_size: int) -> tuple[str, str, int]:
    request = Request(url, headers={"User-Agent": USER_AGENT})
    sha256 = hashlib.sha256()
    md5 = hashlib.md5(usedforsecurity=False)
    total = 0
    with urlopen(request, timeout=180) as response, target.open("wb") as output:
        while chunk := response.read(1024 * 1024):
            total += len(chunk)
            if total > MAX_ARCHIVE_BYTES:
                raise ValueError("VN2 source archive exceeds the configured download limit")
            sha256.update(chunk)
            md5.update(chunk)
            output.write(chunk)
    if total != expected_size:
        raise ValueError(f"VN2 archive size mismatch: expected {expected_size}, received {total}")
    return sha256.hexdigest(), md5.hexdigest(), total


def _member_sha256(archive: zipfile.ZipFile, info: zipfile.ZipInfo) -> str:
    digest = hashlib.sha256()
    with archive.open(info) as source:
        while chunk := source.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def inspect_archive(
    archive_path: Path,
    output_dir: Path,
    source: dict[str, Any],
) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive_path) as archive:
        infos = [info for info in archive.infolist() if not info.is_dir()]
        total_uncompressed = sum(info.file_size for info in infos)
        if total_uncompressed > MAX_UNCOMPRESSED_BYTES:
            raise ValueError("VN2 archive expands beyond the configured inspection limit")

        by_basename: dict[str, list[zipfile.ZipInfo]] = {}
        for info in infos:
            basename = PurePosixPath(info.filename).name
            by_basename.setdefault(basename, []).append(info)

        missing_data = sorted(name for name in EXPECTED_DATA_FILES if name not in by_basename)
        if missing_data:
            raise ValueError(f"VN2 archive is missing expected data files: {missing_data}")
        missing_review = sorted(
            name for name in REQUIRED_REVIEW_FILES if name not in by_basename
        )
        if missing_review:
            raise ValueError(f"VN2 archive is missing official simulator files: {missing_review}")

        file_manifest = []
        for info in sorted(infos, key=lambda item: item.filename):
            file_manifest.append(
                {
                    "path": info.filename,
                    "bytes": info.file_size,
                    "sha256": _member_sha256(archive, info),
                    "kind": (
                        "data"
                        if PurePosixPath(info.filename).suffix.lower() == ".csv"
                        else "source_or_documentation"
                    ),
                }
            )

        review_files = []
        review_names = REQUIRED_REVIEW_FILES | (
            OPTIONAL_REVIEW_FILES & set(by_basename)
        )
        for name in sorted(review_names):
            candidates = by_basename.get(name, [])
            if len(candidates) != 1:
                raise ValueError(f"VN2 archive contains ambiguous copies of {name}")
            info = candidates[0]
            target = output_dir / name
            with archive.open(info) as source_file, target.open("wb") as target_file:
                while chunk := source_file.read(1024 * 1024):
                    target_file.write(chunk)
            review_files.append(
                {
                    "path": name,
                    "artifact_path": name,
                    "bytes": info.file_size,
                    "sha256": next(
                        item["sha256"] for item in file_manifest if item["path"] == info.filename
                    ),
                }
            )

    return {
        "schema_version": 1,
        "status": "source_archive_integrity_verified_simulator_review_pending",
        "source": source,
        "archive_members": file_manifest,
        "data_files_present": sorted(EXPECTED_DATA_FILES),
        "review_files": review_files,
        "additional_csv_files": sorted(
            PurePosixPath(info.filename).name
            for info in infos
            if PurePosixPath(info.filename).suffix.lower() == ".csv"
            and PurePosixPath(info.filename).name not in EXPECTED_DATA_FILES
        ),
        "limits": [
            "Raw CSV/Parquet competition data is not copied to the artifact or repository.",
            (
                "The official simulator source is exported for review but is not "
                "executed by this inspection step."
            ),
            "No benchmark replay, policy score, or supplier lead-time evidence is claimed.",
        ],
    }


def run(output_dir: Path) -> dict[str, Any]:
    record = _get_json(ZENODO_API_URL)
    metadata = record.get("metadata", {})
    license_info = metadata.get("license") or {}
    license_id = license_info.get("id")
    if license_id != "cc-by-4.0":
        raise ValueError(f"Unexpected VN2 data licence: {license_id!r}")

    archives = [
        item
        for item in record.get("files", [])
        if str(item.get("key", "")).lower().endswith(".zip")
    ]
    if len(archives) != 1:
        raise ValueError(
            f"Expected exactly one Zenodo ZIP archive for record {ZENODO_RECORD_ID}; "
            f"found {[item.get('key') for item in archives]}"
        )
    entry = archives[0]
    checksum = str(entry.get("checksum") or "")
    if not checksum.startswith("md5:"):
        raise ValueError("Zenodo did not publish the archive MD5 checksum")
    download_url = (entry.get("links") or {}).get("content")
    if not download_url:
        raise ValueError("Zenodo did not provide a public archive URL")

    with tempfile.TemporaryDirectory(prefix="vn2-source-") as directory:
        archive_path = Path(directory) / str(entry["key"])
        sha256, md5, size = _download(download_url, archive_path, int(entry["size"]))
        if md5 != checksum[4:]:
            raise ValueError("Downloaded VN2 archive does not match the Zenodo MD5 checksum")
        report = inspect_archive(
            archive_path,
            output_dir,
            {
                "record_id": ZENODO_RECORD_ID,
                "doi": ZENODO_DOI,
                "title": metadata.get("title"),
                "version": metadata.get("version"),
                "license": license_id,
                "archive": entry["key"],
                "bytes": size,
                "zenodo_md5_verified": True,
                "sha256": sha256,
            },
        )

    manifest_path = output_dir / "vn2-source-manifest.json"
    manifest_path.write_text(json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("artifacts/vn2-source-review"),
    )
    args = parser.parse_args()
    report = run(args.output_dir)
    print(
        json.dumps(
            {
                "record_id": report["source"]["record_id"],
                "archive": report["source"]["archive"],
                "members": len(report["archive_members"]),
                "review_files": [item["path"] for item in report["review_files"]],
                "manifest": str(args.output_dir / "vn2-source-manifest.json"),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
