# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Verify the original VN2 archive and replay its official simulator policies."""

from __future__ import annotations

import argparse
import copy
import hashlib
import importlib
import importlib.util
import json
import math
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

from urllib.request import Request, urlopen

ZENODO_RECORD_ID = 23265416
ZENODO_DOI = "10.5281/zenodo.23265416"
ZENODO_API_URL = f"https://zenodo.org/api/records/{ZENODO_RECORD_ID}"
ORGANIZER_ARCHIVE_URL = "https://supchains.com/downloads/vn2-inventory-competition.zip"
EXPECTED_ARCHIVE_BYTES = 471_352
EXPECTED_ARCHIVE_SHA256 = "582fb9a3849ae3a9250c2108a65562ef9d45abd653cc3e79d28f8b8f9cfdba81"
MAX_ARCHIVE_BYTES = 500 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 2 * 1024 * 1024 * 1024
MAX_REVIEW_FILE_BYTES = 2 * 1024 * 1024
USER_AGENT = "demand-forecast-kit/1.0 (licensed public dataset provenance)"

EXPECTED_DATA_FILES = {
    "Week 0 - 2024-04-08 - Initial State.csv",
    "Week 0 - 2024-04-08 - Sales.csv",
    "Week 0 - In Stock.csv",
    "Week 0 - Master.csv",
    "Week 0 - Submission Template.csv",
    "Week 1 - 2024-04-15 - Sales.csv",
    "Week 2 - 2024-04-22 - Sales.csv",
    "Week 3 - 2024-04-29 - Sales.csv",
    "Week 4 - 2024-05-06 - Sales.csv",
    "Week 5 - 2024-05-13 - Sales.csv",
    "Week 6 - 2024-05-20 - Sales.csv",
    "Week 7 - 2024-05-27 - Sales.csv",
    "Week 8 - 2024-06-03 - Sales.csv",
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
PUBLISHED_SETUP_COST_EUR = 913.8
PUBLISHED_BENCHMARK_SCORE_EUR = 4334.0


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


def _safe_extract(archive_path: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive_path) as archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            relative = PurePosixPath(info.filename)
            if relative.is_absolute() or ".." in relative.parts:
                raise ValueError(f"Unsafe VN2 archive path: {info.filename}")
            target = destination.joinpath(*relative.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as source, target.open("wb") as output:
                shutil.copyfileobj(source, output)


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
                shutil.copyfileobj(source_file, target_file)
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
            (
                "The two-week replenishment delay is a challenge assumption, "
                "not observed supplier lead time."
            ),
        ],
    }


def _load_module(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ValueError(f"Cannot load VN2 source module: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _policy_metrics(
    simulator: Any, player: Any, policy: Any, data: dict[str, Any]
) -> dict[str, Any]:
    orders, states = player.play(policy, data)
    weekly = simulator.summarize(states)
    scored = weekly.loc[list(simulator.SCORED)]
    setup_cost = simulator.setup(weekly)
    score_cost = simulator.score(weekly)
    return {
        "setup_cost_eur": setup_cost,
        "score_cost_eur": score_cost,
        "total_cost_eur": round(setup_cost + score_cost, 1),
        "lost_sales_units_weeks_3_to_8": int(scored["Lost Sales"].sum()),
        "holding_cost_eur_weeks_3_to_8": round(float(scored["Holding Cost"].sum()), 1),
        "shortage_cost_eur_weeks_3_to_8": round(float(scored["Shortage Cost"].sum()), 1),
        "orders_placed_units_weeks_1_to_6": int(sum(int(order.sum()) for order in orders)),
        "ending_inventory_units_week_8": int(states[-1]["End Inventory"].sum()),
        "ending_in_transit_units_week_8": int(
            states[-1][["In Transit W+1", "In Transit W+2"]].sum().sum()
        ),
        "weekly_results": [
            {
                "week": int(week),
                "date": str(row["Date"]),
                "sales_units": int(row["Sales"]),
                "lost_sales_units": int(row["Lost Sales"]),
                "end_inventory_units": int(row["End Inventory"]),
                "holding_cost_eur": round(float(row["Holding Cost"]), 1),
                "shortage_cost_eur": round(float(row["Shortage Cost"]), 1),
                "total_cost_eur": round(float(row["Cost"]), 1),
            }
            for week, row in weekly.iterrows()
        ],
    }


def run_official_replay(archive_path: Path) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="vn2-official-replay-") as directory:
        extraction_root = Path(directory) / "source"
        _safe_extract(archive_path, extraction_root)
        simulator_paths = list(extraction_root.rglob("vn2_simulate.py"))
        if len(simulator_paths) != 1:
            raise ValueError(
                f"Expected exactly one official vn2_simulate.py, found {len(simulator_paths)}"
            )
        source_root = simulator_paths[0].parent
        data_dir = source_root / "Data"
        play_path = source_root / "vn2_play.py"
        benchmark_path = source_root / "vn2_benchmark.py"
        history_path = data_dir / "Week 0 - 2024-04-08 - Sales.csv"
        if not data_dir.is_dir() or not all(
            path.is_file() for path in (play_path, benchmark_path, history_path)
        ):
            raise ValueError("VN2 archive is missing a required simulator, policy, or data file")

        sys.path.insert(0, str(source_root))
        simulator = _load_module("vn2_simulate", source_root / "vn2_simulate.py")
        player = _load_module("vn2_play", play_path)
        data = simulator.load(data_dir)
        pd = importlib.import_module("pandas")
        history = pd.read_csv(history_path, index_col=["Store", "Product"])
        master = data["master"]
        source_shape = {
            "store_product_series": len(master),
            "stores": int(master.index.get_level_values("Store").nunique()),
            "products": int(master.index.get_level_values("Product").nunique()),
            "historical_weeks_before_challenge": history.shape[1],
        }

        official_policy = player.load_policy(benchmark_path)
        naive_policy_path = Path(__file__).with_name("vn2_naive_policy.py")
        naive_policy = player.load_policy(naive_policy_path)
        official = _policy_metrics(simulator, player, official_policy, copy.deepcopy(data))
        naive = _policy_metrics(simulator, player, naive_policy, copy.deepcopy(data))

        matches_published = (
            math.isclose(
                official["setup_cost_eur"], PUBLISHED_SETUP_COST_EUR, abs_tol=0.05
            )
            and math.isclose(
                official["score_cost_eur"], PUBLISHED_BENCHMARK_SCORE_EUR, abs_tol=0.05
            )
        )
        if not matches_published:
            raise ValueError(
                "Official VN2 simulator replay did not reproduce the published benchmark: "
                f"setup={official['setup_cost_eur']}, score={official['score_cost_eur']}"
            )

        return {
            "status": "official_reference_reproduced",
            "source_shape": source_shape,
            "evaluation_protocol": {
                "orders_placed_before_weeks": [1, 2, 3, 4, 5, 6],
                "weeks_simulated": 8,
                "scored_weeks": list(simulator.SCORED),
                "information_cutoff": (
                    "each policy receives sales/in-stock data only through week k-1"
                ),
                "assumed_replenishment_delay_weeks": 2,
                "holding_cost_eur_per_unit_per_week": simulator.HOLDING_COST,
                "shortage_cost_eur_per_lost_unit": simulator.SHORTAGE_COST,
                "lost_sales_are_backordered": False,
            },
            "published_reference": {
                "setup_cost_eur": PUBLISHED_SETUP_COST_EUR,
                "score_cost_eur": PUBLISHED_BENCHMARK_SCORE_EUR,
                "official_replay_matches": matches_published,
            },
            "policies": {
                "official_seasonal_13_week_moving_average": official,
                "unseasonalized_13_week_moving_average": naive,
            },
            "comparison": {
                "unseasonalized_score_delta_vs_official_eur": round(
                    naive["score_cost_eur"] - official["score_cost_eur"], 1
                ),
                "interpretation": (
                    "Same realized weekly sales, stock availability, initial state, simulator, "
                    "two-week assumed delay, and cost weights; only seasonal adjustment differs."
                ),
            },
            "interpretation_limits": [
                (
                    "The two-week delay is a competition assumption, "
                    "not observed supplier performance."
                ),
                "The simulator treats unmet demand as lost sales and has no backorders.",
                (
                    "Holding and shortage weights are challenge scoring rules, "
                    "not general retailer economics."
                ),
                (
                    "No purchase-order events, receipt quantities, or realized supplier "
                    "lead times are inferred."
                ),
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
        if archive_size != EXPECTED_ARCHIVE_BYTES:
            raise ValueError(
                f"VN2 archive size changed: expected {EXPECTED_ARCHIVE_BYTES}, got {archive_size}"
            )
        if archive_sha256 != EXPECTED_ARCHIVE_SHA256:
            raise ValueError(
                "VN2 organizer archive SHA-256 changed: "
                f"expected {EXPECTED_ARCHIVE_SHA256}, got {archive_sha256}"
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
                "attribution": (
                    "Nicolas Vandeput, VN2 Inventory Planning Challenge, SupChains (2025)"
                ),
                "organizer_archive_source": ORGANIZER_ARCHIVE_URL,
                "archive_bytes": archive_size,
                "archive_sha256": archive_sha256,
                "archive_computed_md5": archive_md5,
                "archive_sha256_matches_pinned_source": True,
            },
            zenodo_file_checksums,
        )
        report["benchmark_replay"] = run_official_replay(archive_path)
        report["status"] = "official_simulator_replay_verified"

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
    official = report["benchmark_replay"]["policies"]["official_seasonal_13_week_moving_average"]
    naive = report["benchmark_replay"]["policies"]["unseasonalized_13_week_moving_average"]
    print(
        json.dumps(
            {
                "record_id": report["source"]["record_id"],
                "archive_sha256": report["source"]["archive_sha256"],
                "store_product_series": report["benchmark_replay"]["source_shape"][
                    "store_product_series"
                ],
                "historical_weeks": report["benchmark_replay"]["source_shape"][
                    "historical_weeks_before_challenge"
                ],
                "official_score_eur": official["score_cost_eur"],
                "official_matches_published": report["benchmark_replay"]["published_reference"][
                    "official_replay_matches"
                ],
                "naive_score_eur": naive["score_cost_eur"],
                "manifest": str(args.output_dir / "vn2-source-manifest.json"),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
