from __future__ import annotations

import polars as pl

from scripts.inspect_mendeley_retail_source import _candidate_join_keys, _join_coverage


def test_candidate_join_keys_reports_store_product_and_exact_date_candidates() -> None:
    sales = pl.DataFrame(
        {
            "TXN_DT": ["2026-01-01", "2026-01-01"],
            "STORE": ["S1", "S1"],
            "PRODUCT_NO": ["P1", "P2"],
            "QTY_SOLD": [1, 2],
        }
    )
    inventory = pl.DataFrame(
        {
            "TXN_DT": ["2026-01-01", "2026-01-02"],
            "STORE": ["S1", "S1"],
            "PRODUCT_NO": ["P1", "P2"],
            "ON_HAND": [5, 6],
        }
    )

    assert _candidate_join_keys(sales, inventory) == [
        ["STORE", "PRODUCT_NO"],
        ["TXN_DT", "STORE", "PRODUCT_NO"],
    ]


def test_join_coverage_reports_exact_row_and_unique_key_match_rates() -> None:
    sales = pl.DataFrame(
        {
            "TXN_DT": ["2026-01-01", "2026-01-01", "2026-01-02"],
            "STORE": ["S1", "S1", "S1"],
            "PRODUCT_NO": ["P1", "P1", "P2"],
        }
    )
    inventory = pl.DataFrame(
        {
            "TXN_DT": ["2026-01-01", "2026-01-02"],
            "STORE": ["S1", "S1"],
            "PRODUCT_NO": ["P1", "P3"],
        }
    )

    result = _join_coverage(sales, inventory, ["TXN_DT", "STORE", "PRODUCT_NO"])

    assert result["sales_unique_non_null_keys"] == 2
    assert result["inventory_unique_non_null_keys"] == 2
    assert result["matched_unique_keys"] == 1
    assert result["sales_rows_with_inventory_match"] == 2
    assert result["inventory_rows_with_sales_match"] == 1
    assert result["sales_row_match_ratio"] == 2 / 3
    assert result["inventory_row_match_ratio"] == 1 / 2
