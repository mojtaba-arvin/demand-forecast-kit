# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Inventory the organizer's VN2 archive and export review-only source material."""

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
ORGANIZER_ARCHIVE_URL = "https://supchains.com/downloads/vn2-inventory-competition.zip"
MAX_ARCHIVE_BYTES = 500 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 2 * 1024 * 1024 * 1024
MAX_REVIEW_FILE_BYTES = 2 * 1024 * 1024
USER_AGENT = "demand-forecast-kit/1.0 (licensed public dataset provenance)"

EXPECTED_DATA_FILES = {
    "Week 0 - Sales.csv",
    "Week 0 - In Stock.csv",
    "Week 0 - Master.csv",
    "Week 0 - Initial State.csv",
    "Week 1 to 8 - Sales.csv",
}
REVIEW_BASENAMES = {
    "vn2_play.py",
    "vn2_simulate.py",
    "vn2_benchmark.py",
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


def _download(url: str, target: Path) -> tuple[str, str, int]:
    request = Request(url, headers={"User-Agent": USER_AGENT})
    sha256 = hashlib.sha256()
    md5 = hashlib.md5(usedforsecurity=False)
    total = 0
    with urlopen(request, timeout=300) as response, target.open("wb") as output:
        while chunk := response.read(1024 * 1024):
            total += len(chunk)
            if total > MAX_ARCHIVE_BYTES:
                raise ValueError("VN2 source archive exceeds the configured download limit")
            sha256.update(chunk)
            md5.update(chunk)
            output.write(chunk)
    return sha256.hexdigest(), md5.hexdigest(), total


def _member_hashes(archive: zipfile.ZipFile, info: zipfile.ZipInfo) -> tuple[str, str]:
    sha256 = hashlib.sha256()
    md5 = hashlib.md5(usedforsecurity=False)
    with archive.open(info) as source:
        while chunk := source.read(1024 * 1024):
            sha256.update(chunk)
            md5.update(chunk)
    return sha256.hexdigest(), md5.hexdigest()


def inspect_archive(
    archive_path: Path,
    output_dir: Path,
    source: dict[str, Any],
    zenodo_file_checksums: dict[str, str],
) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive_path) as archive:
        infos = [info for info in archive.infolist() if not info.is_dir()]
        if sum(info.file_size for info in infos) > MAX_UNCOMPRESSED_BYTES:
            raise ValueError("VN2 archive expands beyond the configured inspection limit")

        by_basename: dict[str, list[zipfile.ZipInfo]] = {}
        for info in infos:
            by_basename.setdefault(PurePosixPath(info.filename).name, []).append(info)

        present_data = sorted(EXPECTED_DATA_FILES & set(by_basename))
        missing_data = sorted(EXPECTED_DATA_FILES - set(by_basename))
        present_review = sorted(REVIEW_BASENAMES & set(by_basename))
        missing_review = sorted(
            {"vn2_play.py", "vn2_simulate.py", "vn2_benchmark.py"} - set(by_basename)
        )

        file_manifest = []
        verified_zenodo_files = []
        for info in sorted(infos, key=lambda item: item.filename):
            basename = PurePosixPath(info.filename).name
            sha256, md5 = _member_hashes(archive, info)
            expected_md5 = zenodo_file_checksums.get(basename)
            if expected_md5 and md5 != expected_md5:
                raise ValueError(f"VN2 archive member {basename} does not match Zenodo MD5")
            if expected_md5:
                verified_zenodo_files.append(basename)
            file_manifest.append(
                {
                    "path": info.filename,
                    "bytes": info.file_size,
                    "sha256": sha256,
                    "computed_md5": md5,
                    "zenodo_md5_verified": bool(expected_md5),
                    "kind": (
                        "data"
                        if PurePosixPath(info.filename).suffix.lower() == ".csv"
                        else "source_or_documentation"
                    ),
                }
            )

        review_files = []
        review_candidates = [
            info
            for info in infos
            if info.file_size <= MAX_REVIEW_FILE_BYTES
            and (
                PurePosixPath(info.filename).suffix.lower() == ".py"
                or PurePosixPath(info.filename).name in REVIEW_BASENAMES
            )
        ]
        for index, info in enumerate(sorted(review_candidates, key=lambda item: item.filename)):
            basename = PurePosixPath(info.filename).name
            target_name = basename if len(by_basename[basename]) == 1 else f"{index}_{basename}"
            target = output_dir / target_name
            with archive.open(info) as source_file, target.open("wb") as target_file:
                while chunk := source_file.read(1024 * 1024):
                    target_file.write(chunk)
            review_files.append(
                {
                    "source_path": info.filename,
                    "artifact_path": target_name,
                    "bytes": info.file_size,
                    "sha256": next(
                        item["sha256"] for item in file_manifest if item["path"] == info.filename
                    ),
                }
            )

    return {
        "schema_version": 1,
        "status": (
            "source_archive_inventory_verified"
            if not missing_data and not missing_review
            else "source_archive_inventory_verified_schema_reconciliation_pending"
        ),
        "source": source,
        "archive_members": file_manifest,
        "expected_data_files": sorted(EXPECTED_DATA_FILES),
        "expected_data_files_present": present_data,
        "missing_expected_data_files": missing_data,
        "review_basenames_present": present_review,
        "missing_expected_simulator_files": missing_review,
        "zenodo_file_md5_matches": sorted(verified_zenodo_files),
        "review_files": review_files,
        "csv_members": sorted(
            info.filename
            for info in infos
            if PurePosixPath(info.filename).suffix.lower() == ".csv"
        ),
        "limits": [
            "Raw CSV/Parquet competition data is not copied to the artifact or repository.",
            "Only small source/documentation files are exported for review.",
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

    zenodo_file_checksums = {}
    for entry in record.get("files", []):
        checksum = str(entry.get("checksum") or "")
        key = PurePosixPath(str(entry.get("key", ""))).name
        if key and checksum.startswith("md5:"):
            zenodo_file_checksums[key] = checksum[4:]

    with tempfile.TemporaryDirectory(prefix="vn2-source-") as directory:
        archive_path = Path(directory) / "vn2-inventory-competition.zip"
        archive_sha256, archive_md5, archive_size = _download(
            ORGANIZER_ARCHIVE_URL,
            archive_path,
        )
        report = inspect_archive(
            archive_path,
            output_dir,
            {
                "record_id": ZENODO_RECORD_ID,
                "doi": ZENODO_DOI,
                "title": metadata.get("title"),
                "version": metadata.get("version"),
                "license": license_id,
                "archive_source": ORGANIZER_ARCHIVE_URL,
                "archive_bytes": archive_size,
                "archive_sha256": archive_sha256,
                "archive_computed_md5": archive_md5,
            },
            zenodo_file_checksums,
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
                "archive_sha256": report["source"]["archive_sha256"],
                "members": len(report["archive_members"]),
                "csv_members": report["csv_members"],
                "review_files": [item["source_path"] for item in report["review_files"]],
                "missing_expected_data_files": report["missing_expected_data_files"],
                "missing_expected_simulator_files": report["missing_expected_simulator_files"],
                "manifest": str(args.output_dir / "vn2-source-manifest.json"),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
