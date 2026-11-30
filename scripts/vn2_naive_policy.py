# SPDX-FileCopyrightText: 2026 Mojtaba Arvin
# SPDX-License-Identifier: MIT
"""Unseasonalized 13-week moving-average policy for the official VN2 simulator."""

from __future__ import annotations

import importlib
from typing import Any


def policy(sales: Any, in_stock: Any, master: Any, state: Any) -> Any:
    """Order up to four weeks of the last 13 weeks' in-stock observed average.

    The official simulator supplies only data through week k-1. Unlike the organizer's
    reference policy, this baseline does not estimate or apply weekly seasonality.
    """
    del master
    np = importlib.import_module("numpy")
    pd = importlib.import_module("pandas")

    observed_sales = sales.copy()
    observed_sales.columns = pd.to_datetime(observed_sales.columns)
    availability = in_stock.copy()
    availability.columns = pd.to_datetime(availability.columns)
    observed_sales[~availability] = np.nan

    average_weekly_sales = observed_sales.iloc[:, -13:].mean(axis=1).fillna(0)
    order_up_to = average_weekly_sales * 4
    net_inventory = state[
        ["End Inventory", "In Transit W+1", "In Transit W+2"]
    ].sum(axis=1)
    return (order_up_to - net_inventory).clip(lower=0).round(0).astype(int).rename("Orders")
