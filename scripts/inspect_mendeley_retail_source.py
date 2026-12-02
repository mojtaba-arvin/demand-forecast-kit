# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Acquire and inspect the canonical public Mendeley V1 archive without retaining raw data."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import re
import shutil
import tempfile
import time
import zipfile
from pathlib import Path
from typing import Any

import polars as pl
from playwright.async_api import async_playwright

try:
    from scripts.inspect_zenodo_retail_source import _read_frame, inspect_frame
except ModuleNotFoundError:
    from inspect_zenodo_retail_source import _read_frame, inspect_frame

DATASET_ID = "27x8mjm8k4"
DATASET_VERSION = 1
DATASET_URL = "https://data.mendeley.com/datasets/27x8mjm8k4/1"
EXPECTED_FILES = {
    "retail_inventory_ml_apl.csv": {
        "publisher_listed_size": "95.4 MB",
        "min_bytes": 90_000_000,
        "max_bytes": 101_000_000,
    },
    "retail_sales_ml_apl.csv": {
        "publisher_listed_size": "37.3 MB",
        "min_bytes": 35_000_000,
        "max_bytes": 40_000_000,
    },
}
MAX_ARCHIVE_BYTES = 200_000_000
MAX_MEMBER_BYTES = 110_000_000

DATE_ALIASES = ("date", "txn_dt", "transaction_date", "business_date", "snapshot_date")
STORE_ALIASES = ("store", "store_id", "store_no", "store_number", "store_code")
PRODUCT_ALIASES = (
    "product_no",
    "sku",
    "product_id",
    "item_id",
    "article_id",
    "product_code",
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _md5(path: Path) -> str:
    digest = hashlib.md5(usedforsecurity=False)
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


async def _download_all(target: Path) -> dict[str, Any]:
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        try:
            context = await browser.new_context(accept_downloads=True)
            page = await context.new_page()
            response = await page.goto(DATASET_URL, wait_until="domcontentloaded", timeout=120_000)
            if response is None or response.status >= 400:
                status = response.status if response is not None else "no response"
                raise RuntimeError(f"Mendeley landing page failed: {status}")

            await page.get_by_text("Retail Transactions and Stocks Data", exact=True).wait_for(
                timeout=60_000
            )
            body_text = await page.locator("body").inner_text()
            required_page_evidence = (
                "Retail Transactions and Stocks Data",
                "Jimmy Smith",
                "10.17632/27x8mjm8k4.1",
                "CC BY 4.0",
            )
            missing = [item for item in required_page_evidence if item not in body_text]
            if missing:
                raise RuntimeError(f"Canonical publisher page evidence missing: {missing}")

            button = page.get_by_role("button", name=re.compile(r"Download All", re.IGNORECASE))
            if await button.count() == 0:
                button = page.get_by_text("Download All", exact=True)
            if await button.count() == 0:
                raise RuntimeError("Canonical Mendeley Download All control was not found")

            try:
                await page.wait_for_function(
                    """() => {
                        const control = document.querySelector("#download-all");
                        return Boolean(control && !control.disabled);
                    }""",
                    timeout=120_000,
                )
            except Exception as error:
                disabled = await button.first.get_attribute("disabled")
                raise RuntimeError(
                    "Mendeley Download All remained disabled after waiting for the "
                    f"public file listing (disabled={disabled!r})"
                ) from error

            download_control = page.locator("#download-all")
            if await download_control.count() == 0:
                download_control = button.first
            control_state = await download_control.evaluate(
                """element => ({
                    tag: element.tagName,
                    disabled: Boolean(element.disabled),
                    ariaDisabled: element.getAttribute("aria-disabled"),
                    visible: Boolean(element.getClientRects().length),
                    text: element.innerText || element.textContent || "",
                    href: element.getAttribute("href"),
                })"""
            )
            if control_state["disabled"] or control_state["ariaDisabled"] == "true":
                raise RuntimeError(f"Mendeley Download All control is disabled: {control_state}")
            async with page.expect_download(timeout=300_000) as download_event:
                await download_control.evaluate("(element) => element.click()")
            download = await download_event.value
            await download.save_as(str(target))
            return {
                "page_url": page.url,
                "page_title": await page.title(),
                "download_suggested_filename": download.suggested_filename,
            }
        finally:
            await browser.close()


def _normalized_columns(frame: pl.DataFrame) -> dict[str, str]:
    return {
        re.sub(r"[^a-z0-9]+", "_", column.casefold()).strip("_"): column for column in frame.columns
    }


def _candidate_join_keys(sales: pl.DataFrame, inventory: pl.DataFrame) -> list[list[str]]:
    sales_lookup = _normalized_columns(sales)
    inventory_lookup = _normalized_columns(inventory)
    shared = sales_lookup.keys() & inventory_lookup.keys()
    candidates: list[list[str]] = []
    if {"store", "product_no"}.issubset(shared):
        candidates.append([sales_lookup["store"], sales_lookup["product_no"]])
    for date_name in DATE_ALIASES:
        for store_name in STORE_ALIASES:
            for product_name in PRODUCT_ALIASES:
                canonical = (date_name, store_name, product_name)
                if all(name in shared for name in canonical):
                    candidates.append([sales_lookup[name] for name in canonical])
    return candidates


def _candidate_row_grain(frame: pl.DataFrame, filename: str) -> dict[str, Any]:
    columns = _normalized_columns(frame)
    if filename == "retail_sales_ml_apl.csv":
        candidate = ["transaction_date", "store", "product_no"]
    else:
        candidate = ["start_date", "end_date", "store", "product_no"]
    if not set(candidate).issubset(columns):
        return {"verified": False, "candidate_key": None, "reason": "candidate columns unavailable"}
    keys = [columns[name] for name in candidate]
    unique_rows = int(frame.select(pl.struct(keys).n_unique()).item())
    return {
        "verified": False,
        "candidate_key": keys,
        "rows": frame.height,
        "unique_keys": unique_rows,
        "duplicate_rows": frame.height - unique_rows,
        "note": "Candidate uniqueness is diagnostic evidence, not a semantic row-grain definition.",
    }


def _add_semantic_diagnostics(frame: pl.DataFrame, report: dict[str, Any]) -> None:
    columns = _normalized_columns(frame)
    date_ranges = report.setdefault("date_ranges", {})
    for canonical in ("transaction_date", "start_date", "end_date"):
        column = columns.get(canonical)
        if column is None:
            continue
        values = frame[column].cast(pl.String, strict=False)
        date_ranges[column] = {"min": values.min(), "max": values.max()}

    distinct_counts = report.setdefault("distinct_identifier_counts", {})
    for canonical in ("store", "product_no", "supplier"):
        column = columns.get(canonical)
        if column is not None:
            distinct_counts[column] = int(frame[column].n_unique())

    numeric = report.setdefault("numeric_diagnostics", {})
    for canonical in ("sales_amount", "qty_sold", "cogs", "number_of_transactions", "qty_on_hand"):
        column = columns.get(canonical)
        if column is None:
            continue
        values = frame[column].cast(pl.Float64, strict=False)
        numeric[column] = {
            "min": values.min(),
            "max": values.max(),
            "negative_rows": int((values < 0).sum()),
            "zero_rows": int((values == 0).sum()),
            "positive_rows": int((values > 0).sum()),
        }

    flags = report.setdefault("flag_distributions", {})
    for canonical in ("is_return", "sales_type", "stock_status"):
        column = columns.get(canonical)
        if column is None:
            continue
        flags[column] = [
            {key: value for key, value in row.items()}
            for row in frame.group_by(column).len().sort("len", descending=True).head(20).to_dicts()
        ]


def _person_key(value: str) -> str:
    return " ".join(sorted(re.findall(r"[a-z]+", value.casefold())))


def _license_key(value: str) -> str:
    return re.sub(r"\\s+", "-", value.casefold())


def _comparison_keys(frame: pl.DataFrame) -> pl.DataFrame | None:
    columns = _normalized_columns(frame)
    date_name = next(
        (name for name in DATE_ALIASES if name in columns),
        None,
    )
    store_name = next((name for name in STORE_ALIASES if name in columns), None)
    product_name = next((name for name in PRODUCT_ALIASES if name in columns), None)
    if date_name is None or store_name is None or product_name is None:
        return None
    return frame.select(
        pl.col(columns[store_name]).cast(pl.String).str.strip_chars().alias("__store"),
        pl.col(columns[product_name]).cast(pl.String).str.strip_chars().alias("__product"),
        pl.col(columns[date_name]).cast(pl.Date, strict=False).alias("__date"),
    )


def _aggregate_measure(
    frame: pl.DataFrame, measure_aliases: tuple[str, ...]
) -> pl.DataFrame | None:
    columns = _normalized_columns(frame)
    measure_name = next((name for name in measure_aliases if name in columns), None)
    keys = _comparison_keys(frame)
    if measure_name is None or keys is None:
        return None
    values = frame[columns[measure_name]].cast(pl.Float64, strict=False)
    keyed = keys.with_columns(values.alias("__value")).drop_nulls("__value")
    return keyed.group_by("__store", "__product", "__date").agg(
        pl.col("__value").sum().alias("__value")
    )


def _compare_aggregate_measure(
    mendeley_sales: pl.DataFrame,
    zenodo_sales: pl.DataFrame,
    mendeley_aliases: tuple[str, ...],
    zenodo_aliases: tuple[str, ...],
) -> dict[str, Any]:
    mendeley_values = _aggregate_measure(mendeley_sales, mendeley_aliases)
    zenodo_values = _aggregate_measure(zenodo_sales, zenodo_aliases)
    if mendeley_values is None or zenodo_values is None:
        return {"status": "not-comparable"}
    joined = mendeley_values.join(
        zenodo_values,
        on=["__store", "__product", "__date"],
        how="inner",
        suffix="_zenodo",
    )
    differences = (pl.col("__value") - pl.col("__value_zenodo")).abs()
    exact_count = joined.filter(differences <= 1e-9).height
    mean_difference = joined.select(differences.mean()).item() if joined.height else None
    return {
        "status": "compared",
        "shared_keys_with_values": joined.height,
        "exact_equal_aggregate_keys": exact_count,
        "exact_equal_ratio": exact_count / joined.height if joined.height else None,
        "mean_absolute_difference": mean_difference,
        "interpretation": (
            "Mechanical equality of per-key sums only; unit, currency, aggregation and "
            "business semantics have not been established."
        ),
    }


def _compare_source_keys(
    mendeley_sales: pl.DataFrame, zenodo_sales: pl.DataFrame
) -> dict[str, Any]:
    mendeley_keys = _comparison_keys(mendeley_sales)
    zenodo_keys = _comparison_keys(zenodo_sales)
    if mendeley_keys is None or zenodo_keys is None:
        return {
            "status": "not-comparable",
            "reason": "one source is missing a normalized store/product/date key",
        }

    mendeley_unique = mendeley_keys.unique()
    zenodo_unique = zenodo_keys.unique()
    matched = mendeley_unique.join(
        zenodo_unique, on=["__store", "__product", "__date"], how="inner"
    )
    mendeley_rows_matched = mendeley_keys.join(
        zenodo_unique, on=["__store", "__product", "__date"], how="semi"
    ).height
    zenodo_rows_matched = zenodo_keys.join(
        mendeley_unique, on=["__store", "__product", "__date"], how="semi"
    ).height
    return {
        "status": "compared",
        "candidate_key": ["Store", "Product No", "Transaction Date / txn_dt"],
        "mendeley_sales_rows": mendeley_sales.height,
        "zenodo_sales_rows": zenodo_sales.height,
        "mendeley_unique_keys": mendeley_unique.height,
        "zenodo_unique_keys": zenodo_unique.height,
        "shared_unique_keys": matched.height,
        "mendeley_rows_with_zenodo_key_match": mendeley_rows_matched,
        "zenodo_rows_with_mendeley_key_match": zenodo_rows_matched,
        "mendeley_row_match_ratio": (
            mendeley_rows_matched / mendeley_sales.height if mendeley_sales.height else None
        ),
        "zenodo_row_match_ratio": (
            zenodo_rows_matched / zenodo_sales.height if zenodo_sales.height else None
        ),
        "aggregate_measure_comparisons": {
            "qty_sold": _compare_aggregate_measure(
                mendeley_sales, zenodo_sales, ("qty_sold",), ("qty_sold",)
            ),
            "sales_amount": _compare_aggregate_measure(
                mendeley_sales,
                zenodo_sales,
                ("sales_amount",),
                ("sales_amt", "sales_amount"),
            ),
            "cogs": _compare_aggregate_measure(mendeley_sales, zenodo_sales, ("cogs",), ("cogs",)),
        },
        "interpretation": (
            "Exact normalized store/product/date key overlap and mechanical per-key sum "
            "comparisons only. They do not prove semantic equivalence or source independence."
        ),
    }


def _download_zenodo_reference(root: Path) -> tuple[pl.DataFrame, dict[str, Any]]:
    from urllib.error import URLError
    from urllib.request import Request, urlopen

    record_id = 19784493
    expected_sha256 = "bed632b98325d8c5f9c16a489cc2d5841d1e3e31a6977401662133b778f9e22e"
    expected_md5 = "dcf18a0112798694be9263c78cad6cdd"
    expected_size = 8_040_154
    metadata: dict[str, Any] | None = None
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            request = Request(
                f"https://zenodo.org/api/records/{record_id}",
                headers={"Accept": "application/json"},
            )
            with urlopen(request, timeout=90) as response:
                metadata = json.load(response)
            break
        except (URLError, TimeoutError, OSError, json.JSONDecodeError) as error:
            last_error = error
            if attempt < 2:
                time.sleep(2 * (attempt + 1))
    if metadata is None:
        raise RuntimeError(f"Zenodo record metadata could not be retrieved: {last_error}")

    files = metadata.get("files", [])
    entry = next((item for item in files if item.get("key") == "sales_txn.parquet"), None)
    if entry is None:
        raise RuntimeError("Zenodo record no longer exposes the pinned sales_txn.parquet file")
    if int(entry.get("size", 0)) != expected_size:
        raise RuntimeError("Zenodo Parquet file size changed from the pinned source")

    links = entry.get("links", {})
    download_url = links.get("content") or links.get("download") or links.get("self")
    if not download_url:
        raise RuntimeError("Zenodo Parquet file has no public download URL")

    path = root / "zenodo-sales-txn.parquet"
    sha = hashlib.sha256()
    md5 = hashlib.md5(usedforsecurity=False)
    downloaded = 0
    last_error = None
    for attempt in range(3):
        try:
            with (
                urlopen(download_url, timeout=180) as file_response,
                path.open("wb") as stream,
            ):
                while chunk := file_response.read(1024 * 1024):
                        downloaded += len(chunk)
                        if downloaded > expected_size:
                            raise ValueError("Zenodo Parquet exceeded the pinned file size")
                        sha.update(chunk)
                        md5.update(chunk)
                        stream.write(chunk)
            break
        except (URLError, TimeoutError, OSError, ValueError) as error:
            last_error = error
            path.unlink(missing_ok=True)
            if attempt < 2:
                time.sleep(2 * (attempt + 1))
                sha = hashlib.sha256()
                md5 = hashlib.md5(usedforsecurity=False)
                downloaded = 0
    if not path.exists():
        raise RuntimeError(f"Zenodo Parquet download failed: {last_error}")
    actual_sha = sha.hexdigest()
    actual_md5 = md5.hexdigest()
    if downloaded != expected_size or actual_md5 != expected_md5 or actual_sha != expected_sha256:
        raise ValueError("Zenodo Parquet size or pinned source checksum mismatch")

    zenodo_metadata = metadata.get("metadata", {})
    creators = zenodo_metadata.get("creators", [])
    license_value = zenodo_metadata.get("license")
    license_id = license_value.get("id") if isinstance(license_value, dict) else license_value
    return _read_frame(path), {
        "record_id": record_id,
        "doi": metadata.get("doi"),
        "title": zenodo_metadata.get("title"),
        "creators": [item.get("name") for item in creators],
        "license": license_id,
        "publication_date": zenodo_metadata.get("publication_date"),
        "file": {
            "name": "sales_txn.parquet",
            "size_bytes": downloaded,
            "md5": actual_md5,
            "sha256": actual_sha,
            "md5_verified": True,
            "sha256_matches_pinned_source": True,
        },
    }


def _interval_join_coverage(sales: pl.DataFrame, inventory: pl.DataFrame) -> dict[str, Any] | None:
    sales_columns = _normalized_columns(sales)
    inventory_columns = _normalized_columns(inventory)
    required_sales = ("store", "product_no", "transaction_date")
    required_inventory = ("store", "product_no", "start_date", "end_date")
    if not set(required_sales).issubset(sales_columns):
        return None
    if not set(required_inventory).issubset(inventory_columns):
        return None

    sales_view = sales.select(
        pl.col(sales_columns["store"]).alias("__store"),
        pl.col(sales_columns["product_no"]).alias("__product"),
        pl.col(sales_columns["transaction_date"]).alias("__sales_date"),
    ).with_row_index("__sales_row")
    inventory_view = inventory.select(
        pl.col(inventory_columns["store"]).alias("__store"),
        pl.col(inventory_columns["product_no"]).alias("__product"),
        pl.col(inventory_columns["start_date"]).alias("__inventory_start"),
        pl.col(inventory_columns["end_date"]).alias("__inventory_end"),
    ).with_row_index("__inventory_row")

    joined = sales_view.join(inventory_view, on=["__store", "__product"], how="inner")
    matched = joined.filter(
        (pl.col("__sales_date") >= pl.col("__inventory_start"))
        & (pl.col("__sales_date") <= pl.col("__inventory_end"))
    )
    matched_sales_rows = matched.select("__sales_row").n_unique()
    matched_inventory_rows = matched.select("__inventory_row").n_unique()
    sales_pairs = sales_view.select("__store", "__product").unique().height
    inventory_pairs = inventory_view.select("__store", "__product").unique().height
    matched_pairs = matched.select("__store", "__product").unique().height
    return {
        "join_columns": ["Store", "Product No"],
        "date_condition": "inventory Start Date <= sales Transaction Date <= inventory End Date",
        "sales_rows": sales.height,
        "inventory_rows": inventory.height,
        "sales_store_product_pairs": sales_pairs,
        "inventory_store_product_pairs": inventory_pairs,
        "matched_store_product_pairs": matched_pairs,
        "matched_sales_rows": matched_sales_rows,
        "sales_rows_without_inventory_window_match": sales.height - matched_sales_rows,
        "sales_row_match_ratio": matched_sales_rows / sales.height if sales.height else None,
        "inventory_rows_with_sales_in_window": matched_inventory_rows,
        "inventory_row_match_ratio": (
            matched_inventory_rows / inventory.height if inventory.height else None
        ),
        "matched_sales_inventory_interval_pairs": matched.height,
        "interpretation": (
            "Mechanical interval join using the published date and identifier columns; "
            "column semantics, stock snapshot meaning, and causal availability remain unverified."
        ),
    }


def _join_coverage(sales: pl.DataFrame, inventory: pl.DataFrame, keys: list[str]) -> dict[str, Any]:
    sales_keys = sales.select(keys).drop_nulls().unique()
    inventory_keys = inventory.select(keys).drop_nulls().unique()
    matched_keys = sales_keys.join(inventory_keys, on=keys, how="inner")
    sales_matched = sales.join(inventory_keys, on=keys, how="semi")
    inventory_matched = inventory.join(sales_keys, on=keys, how="semi")
    return {
        "candidate_key_columns": keys,
        "sales_rows": sales.height,
        "inventory_rows": inventory.height,
        "sales_unique_non_null_keys": sales_keys.height,
        "inventory_unique_non_null_keys": inventory_keys.height,
        "matched_unique_keys": matched_keys.height,
        "sales_rows_with_inventory_match": sales_matched.height,
        "inventory_rows_with_sales_match": inventory_matched.height,
        "sales_row_match_ratio": sales_matched.height / sales.height if sales.height else None,
        "inventory_row_match_ratio": (
            inventory_matched.height / inventory.height if inventory.height else None
        ),
        "sales_duplicate_key_rows": sales.height - sales_keys.height,
        "inventory_duplicate_key_rows": inventory.height - inventory_keys.height,
        "interpretation": (
            "Mechanical exact-column candidate join only; column semantics and snapshot timing "
            "remain unverified."
        ),
    }


def inspect_archive(
    archive_path: Path, output: Path, page_evidence: dict[str, Any]
) -> dict[str, Any]:
    archive_size = archive_path.stat().st_size
    if archive_size <= 0 or archive_size > MAX_ARCHIVE_BYTES:
        raise ValueError(f"archive size outside safety limit: {archive_size}")

    with zipfile.ZipFile(archive_path) as bundle:
        corrupt_member = bundle.testzip()
        if corrupt_member is not None:
            raise ValueError(f"ZIP CRC check failed for {corrupt_member}")
        members_by_name: dict[str, zipfile.ZipInfo] = {}
        for info in bundle.infolist():
            if info.is_dir():
                continue
            basename = Path(info.filename).name
            if basename in EXPECTED_FILES:
                if basename in members_by_name:
                    raise ValueError(f"duplicate archive member for expected file: {basename}")
                members_by_name[basename] = info

        missing = sorted(set(EXPECTED_FILES) - set(members_by_name))
        if missing:
            raise ValueError(f"canonical archive is missing original files: {missing}")

        report: dict[str, Any] = {
            "dataset": {
                "id": DATASET_ID,
                "version": DATASET_VERSION,
                "doi": "10.17632/27x8mjm8k4.1",
                "title": "Retail Transactions and Stocks Data",
                "contributor": "Jimmy Smith",
                "license": "CC BY 4.0",
                "publisher_url": DATASET_URL,
                "download_method": "anonymous publisher-page Download All browser flow",
                "page_evidence": page_evidence,
            },
            "archive": {
                "size_bytes": archive_size,
                "sha256": _sha256(archive_path),
                "member_count": len(bundle.infolist()),
                "raw_files_committed": False,
                "raw_files_uploaded": False,
                "raw_files_cached": False,
            },
            "files": [],
            "tables": [],
            "candidate_join_coverage": [],
            "limits": {
                "max_archive_bytes": MAX_ARCHIVE_BYTES,
                "max_member_bytes": MAX_MEMBER_BYTES,
                "column_semantics_verified": False,
                "inventory_snapshot_cutoff_verified": False,
                "purchase_order_or_receipt_events_verified": False,
                "supplier_lead_times_verified": False,
            },
        }

        with tempfile.TemporaryDirectory(prefix="mendeley-retail-v1-") as directory:
            root = Path(directory)
            frames: dict[str, pl.DataFrame] = {}
            for filename, metadata in EXPECTED_FILES.items():
                info = members_by_name[filename]
                if info.file_size < metadata["min_bytes"] or info.file_size > metadata["max_bytes"]:
                    raise ValueError(
                        f"{filename} size {info.file_size} is outside the publisher-size envelope"
                    )
                if info.file_size > MAX_MEMBER_BYTES:
                    raise ValueError(f"{filename} exceeds the member size limit")
                local_path = root / filename
                with bundle.open(info) as source, local_path.open("wb") as target:
                    shutil.copyfileobj(source, target, length=1024 * 1024)
                actual_size = local_path.stat().st_size
                if actual_size != info.file_size:
                    raise ValueError(f"{filename} extracted size does not match ZIP metadata")

                frame = _read_frame(local_path)
                frames[filename] = frame
                report["files"].append(
                    {
                        "filename": filename,
                        "publisher_listed_size": metadata["publisher_listed_size"],
                        "archive_member_size_bytes": info.file_size,
                        "downloaded_size_bytes": actual_size,
                        "sha256": _sha256(local_path),
                        "md5": _md5(local_path),
                        "status": "downloaded-and-inspected",
                    }
                )
                table_report = inspect_frame(filename, frame)
                null_counts = frame.null_count().row(0, named=True)
                table_report["missingness"] = {
                    column: {
                        "null_count": int(count),
                        "null_ratio": int(count) / frame.height if frame.height else None,
                    }
                    for column, count in null_counts.items()
                }
                _add_semantic_diagnostics(frame, table_report)
                table_report["row_grain"] = _candidate_row_grain(frame, filename)
                report["tables"].append(table_report)

            sales = frames["retail_sales_ml_apl.csv"]
            inventory = frames["retail_inventory_ml_apl.csv"]
            for keys in _candidate_join_keys(sales, inventory):
                report["candidate_join_coverage"].append(_join_coverage(sales, inventory, keys))
            interval_coverage = _interval_join_coverage(sales, inventory)
            if interval_coverage is not None:
                report["interval_join_coverage"] = interval_coverage

            zenodo_frame, zenodo_metadata = _download_zenodo_reference(root)
            mendeley_contributor = report["dataset"]["contributor"]
            zenodo_creator_keys = [
                _person_key(name) for name in zenodo_metadata.get("creators", [])
            ]
            report["zenodo_cross_source"] = {
                "source": zenodo_metadata,
                "mendeley_contributor": mendeley_contributor,
                "same_title_as_mendeley": (
                    zenodo_metadata.get("title") == report["dataset"]["title"]
                ),
                "same_creator_identity": (
                    _person_key(mendeley_contributor) in zenodo_creator_keys
                ),
                "mendeley_license": report["dataset"]["license"],
                "same_license": (
                    _license_key(report["dataset"]["license"])
                    == _license_key(str(zenodo_metadata.get("license") or ""))
                ),
                "sales_key_overlap": _compare_source_keys(sales, zenodo_frame),
                "independence_verified": False,
                "note": (
                    "The records share the same title, creator attribution and license. "
                    "Treat them as potentially related until direct key overlap and source "
                    "lineage are assessed; neither record is counted as independent evidence."
                ),
            }

    output.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(report, indent=2, sort_keys=True, default=str)
    output.write_text(serialized + "\n", encoding="utf-8")
    return report


async def run(output: Path) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="mendeley-retail-download-") as directory:
        archive_path = Path(directory) / "mendeley-v1.zip"
        page_evidence = await _download_all(archive_path)
        return inspect_archive(archive_path, output, page_evidence)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("artifacts/mendeley-retail-source-inspection.json"),
    )
    args = parser.parse_args()
    report = asyncio.run(run(args.output))
    print(
        json.dumps(
            {
                "doi": report["dataset"]["doi"],
                "files": [
                    {
                        "filename": item["filename"],
                        "size_bytes": item["downloaded_size_bytes"],
                        "sha256": item["sha256"],
                    }
                    for item in report["files"]
                ],
                "tables": [
                    {"name": table["name"], "rows": table["rows"], "columns": table["columns"]}
                    for table in report["tables"]
                ],
                "candidate_join_count": len(report["candidate_join_coverage"]),
                "report": str(args.output),
                "raw_files_persisted": False,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
