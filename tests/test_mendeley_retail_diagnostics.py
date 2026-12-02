from __future__ import annotations

import polars as pl

from scripts.inspect_mendeley_retail_source import (
    _add_semantic_diagnostics,
    _candidate_join_keys,
    _candidate_row_grain,
    _interval_join_coverage,
)


class MendeleyRetailDiagnosticsTests:
    def test_candidate_join_uses_normalized_published_column_names(self) -> None:
        sales = pl.DataFrame(
            {
                "Store": ["S1", "S1"],
                "Product No": ["P1", "P2"],
                "Transaction Date": [pl.date(2026, 1, 1), pl.date(2026, 1, 2)],
            }
        )
        inventory = pl.DataFrame(
            {
                "Store": ["S1"],
                "Product No": ["P1"],
                "Start Date": [pl.date(2026, 1, 1)],
                "End Date": [pl.date(2026, 1, 31)],
            }
        )

        assert _candidate_join_keys(sales, inventory) == [["Store", "Product No"]]

    def test_interval_join_matches_sales_inside_inventory_date_window(self) -> None:
        sales = pl.DataFrame(
            {
                "Store": ["S1", "S1", "S2"],
                "Product No": ["P1", "P1", "P2"],
                "Transaction Date": [
                    pl.date(2026, 1, 5),
                    pl.date(2026, 2, 5),
                    pl.date(2026, 1, 5),
                ],
            }
        )
        inventory = pl.DataFrame(
            {
                "Store": ["S1", "S2"],
                "Product No": ["P1", "P2"],
                "Start Date": [pl.date(2026, 1, 1), pl.date(2026, 1, 1)],
                "End Date": [pl.date(2026, 1, 31), pl.date(2026, 1, 31)],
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
                    pl.date(2026, 1, 5),
                    pl.date(2026, 1, 5),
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
