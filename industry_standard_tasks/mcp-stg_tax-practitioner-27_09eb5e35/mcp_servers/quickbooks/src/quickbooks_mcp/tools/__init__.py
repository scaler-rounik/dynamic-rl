"""Tool registration: one module per area of the app, each with ``register(mcp)``."""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from quickbooks_mcp.tools import (
    account_tools,
    banking_tools,
    customer_tools,
    item_tools,
    mileage_time_tools,
    note_tools,
    payment_tools,
    people_tools,
    reconciliation_tools,
    recurring_tools,
    reference_tools,
    report_tools,
    sales_tools,
    settings_tools,
    transaction_tools,
    vendor_tools,
)

_MODULES = (
    reference_tools,
    customer_tools,
    vendor_tools,
    note_tools,
    people_tools,
    sales_tools,
    payment_tools,
    transaction_tools,
    banking_tools,
    account_tools,
    reconciliation_tools,
    item_tools,
    mileage_time_tools,
    recurring_tools,
    settings_tools,
    report_tools,
)


def register_all_tools(mcp: FastMCP) -> None:
    for module in _MODULES:
        module.register(mcp)
