from __future__ import annotations

from datetime import date

import polars as pl

from scripts.inspect_mendeley_retail_source import (
    _add_semantic_diagnostics,
    _candidate_join_keys,
    _candidate_row_grain,
    _compare_source_keys,
    _interval_join_coverage,
)


class TestMendeleyRetailDiagnostics:
    def test_candidate_join_uses_normalized_published_column_names(self) -> None:
        sales = pl.DataFrame(
            {
                "Store": ["S1", "S1"],
                "Product No": ["P1", "P2"],
                "Transaction Date": [date(2026, 1, 1), date(2026, 1, 2)],
            }
        )
        inventory = pl.DataFrame(
            {
                "Store": ["S1"],
                "Product No": ["P1"],
                "Start Date": [date(2026, 1, 1)],
                "End Date": [date(2026, 1, 31)],
            }
        )

        assert _candidate_join_keys(sales, inventory) == [["Store", "Product No"]]

    def test_interval_join_matches_sales_inside_inventory_date_window(self) -> None:
        sales = pl.DataFrame(
            {
                "Store": ["S1", "S1", "S2"],
                "Product No": ["P1", "P1", "P2"],
                "Transaction Date": [
                    date(2026, 1, 5),
                    date(2026, 2, 5),
                    date(2026, 1, 5),
                ],
            }
        )
        inventory = pl.DataFrame(
            {
                "Store": ["S1", "S2"],
                "Product No": ["P1", "P2"],
                "Start Date": [date(2026, 1, 1), date(2026, 1, 1)],
                "End Date": [date(2026, 1, 31), date(2026, 1, 31)],
            }
        )

        report = _interval_join_coverage(sales, inventory)

        assert report is not None
        assert report["matched_sales_rows"] == 2
        assert report["sales_rows_without_inventory_window_match"] == 1
        assert report["sales_row_match_ratio"] == 2 / 3

    def test_candidate_row_grain_is_diagnostic_not_verified(self) -> None:
        sales = pl.DataFrame(
            {
                "Store": ["S1", "S1"],
                "Product No": ["P1", "P1"],
                "Transaction Date": [
                    date(2026, 1, 5),
                    date(2026, 1, 5),
                ],
            }
        )

        report = _candidate_row_grain(sales, "retail_sales_ml_apl.csv")

        assert report["verified"] is False
        assert report["duplicate_rows"] == 1

    def test_semantic_diagnostics_include_sales_and_return_fields(self) -> None:
        frame = pl.DataFrame(
            {
                "Sales Amount": [10.0, -2.0],
                "Qty Sold": [1.0, -1.0],
                "Cogs": [5.0, -1.0],
                "Is Return": [0, 1],
                "Store": ["S1", "S1"],
                "Product No": ["P1", "P1"],
                "Supplier": ["A", "A"],
            }
        )
        report: dict = {"numeric_diagnostics": {}, "flag_distributions": {}}

        _add_semantic_diagnostics(frame, report)

        assert report["numeric_diagnostics"]["Sales Amount"]["negative_rows"] == 1
        assert report["numeric_diagnostics"]["Qty Sold"]["negative_rows"] == 1
        assert report["flag_distributions"]["Is Return"]
        assert report["distinct_identifier_counts"]["Store"] == 1

    def test_cross_source_key_overlap_does_not_claim_independence(self) -> None:
        mendeley = pl.DataFrame(
            {
                "Store": ["S1", "S1", "S2"],
                "Product No": ["P1", "P2", "P3"],
                "Transaction Date": [
                    date(2026, 1, 1),
                    date(2026, 1, 2),
                    date(2026, 1, 3),
                ],
                "Qty Sold": [1.0, 2.0, 3.0],
                "Sales Amount": [10.0, 20.0, 30.0],
                "Cogs": [5.0, 10.0, 15.0],
            }
        )
        zenodo = pl.DataFrame(
            {
                "store": ["S1", "S9"],
                "product_no": ["P1", "P9"],
                "txn_dt": [date(2026, 1, 1), date(2026, 1, 9)],
                "qty_sold": [1.0, 9.0],
                "sales_amt": [10.0, 90.0],
                "cogs": [5.0, 45.0],
            }
        )

        report = _compare_source_keys(mendeley, zenodo)

        assert report["status"] == "compared"
        assert report["shared_unique_keys"] == 1
        assert report["mendeley_rows_with_zenodo_key_match"] == 1
        assert report["zenodo_rows_with_mendeley_key_match"] == 1
        assert "do not prove" in report["interpretation"]
        exact_qty_matches = report["aggregate_measure_comparisons"]["qty_sold"][
            "exact_equal_aggregate_keys"
        ]
        assert exact_qty_matches == 1
