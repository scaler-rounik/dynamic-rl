"""Transactions + Spreadsheet Imports: browse imported transactions and mark them exempt."""

from __future__ import annotations

from typing import Any, Literal, Optional
from urllib.parse import quote

from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, Field

from taxjar_mcp import client
from taxjar_mcp.client import BackendError
from taxjar_mcp.tools._common import fail, iso, parse_date, read_only, write
from taxjar_mcp.tools._constants import CODE_BY_NAME, MARK_EXEMPT_OPTIONS

TRANSACTIONS_PATH = "/api/transactions"
CSV_IMPORTS_PATH = "/api/csv_imports"

# Exemption values that render as an empty Exemption cell.
_NO_VISIBLE_EXEMPTION = {"", "non_exempt"}


class TransactionRef(BaseModel):
    """One transaction row: ids repeat across spreadsheets, so the import id is part of the key."""

    csv_import_id: int = Field(description="Spreadsheet import the transaction came from.")
    transaction_id: str = Field(description="Transaction id as shown in the table, e.g. INV-10701.")


def exemption_editable(exemption_type: str, tax_collected: float) -> bool:
    """Row-checkbox eligibility (frontend ``isExemptionEditable``)."""
    if exemption_type == "marketplace":
        return False
    if exemption_type in _NO_VISIBLE_EXEMPTION:
        return tax_collected == 0
    return True


def _date_param(value: Optional[str], arg: str) -> Optional[str]:
    return iso(parse_date(value, arg)) if value else None


def _ship_to_state(value: Optional[str]) -> Optional[str]:
    """The Location filter's value for a state given as a code or, like the sibling tools
    accept, as its full name ("North Carolina" -> "NC"). Anything else is sent upper-cased."""
    text = (value or "").strip()
    if not text:
        return None
    return CODE_BY_NAME.get(text.lower()) or text.upper()


def _path_segment(transaction_id: str) -> str:
    """A transaction id as ONE URL path segment, or a tool error.

    The id is the only free text any tool puts into a request path. Left as typed, an id
    such as '../state' or 'X?limit=1' would be resolved to a different backend route, so
    anything that is not a plain id is refused and the rest is percent-encoded.
    """
    text = (transaction_id or "").strip()
    if not text:
        fail("transaction_id: a transaction id is required (e.g. 'INV-10701' from list_transactions).")
    if text in (".", "..") or any(ch in text for ch in "/\\?#%") or any(ord(ch) < 32 for ch in text):
        fail(
            f"transaction_id: '{transaction_id}' is not a transaction id. Use the id exactly as "
            "list_transactions shows it (e.g. 'INV-10701'); it cannot contain '/', '\\', '?', "
            "'#' or '%'."
        )
    return quote(text, safe="")


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("List Spreadsheet Imports"))
    def list_csv_imports(
        status: Optional[Literal["pending", "processing", "failed", "cancelled", "completed"]] = None,
        filename: Optional[str] = None,
        start: Optional[str] = None,
        end: Optional[str] = None,
        sort: Literal["created_at", "attached_file", "status"] = "created_at",
        direction: Literal["asc", "desc"] = "desc",
    ) -> dict[str, Any]:
        """List the uploaded spreadsheets (Spreadsheet Imports page): id (the
        `csv_import_id`), filename, imported_transactions, failed_rows, created_at, status.
        Only `completed` imports contribute transactions.

        - status: exact status filter.
        - filename: case-insensitive substring of the file name.
        - start / end: uploaded on/after and on/before these dates (YYYY-MM-DD or MM/DD/YYYY).
        - sort: created_at (default), attached_file (file name) or status; direction asc/desc.
        """
        return client.get(
            CSV_IMPORTS_PATH,
            params={
                "status": status,
                "filename": filename or None,
                "start": _date_param(start, "start"),
                "end": _date_param(end, "end"),
                "sort": sort,
                "direction": direction,
            },
        )

    @mcp.tool(annotations=read_only("Get Import Failed Rows"))
    def get_csv_import_failed_rows(csv_import_id: int) -> dict[str, Any]:
        """Download the rows of a spreadsheet import that failed validation, as CSV text (the
        failed-rows count link on the Spreadsheet Imports page). Only imports whose
        failed_rows is greater than 0 have a file; anything else is reported as an error.
        """
        text = client.get(
            f"{CSV_IMPORTS_PATH}/{csv_import_id}/failures",
            raw=True,
            not_found=(
                f"csv_import_id: import {csv_import_id} does not exist or has no failed rows. "
                "Use list_csv_imports and pick one whose failed_rows is greater than 0."
            ),
        )
        return {"csv_import_id": csv_import_id, "csv": text}

    @mcp.tool(annotations=read_only("List Transactions"))
    def list_transactions(
        csv_import_id: Optional[int] = None,
        transaction_id: Optional[str] = None,
        state: Optional[str] = None,
        provider: Optional[str] = None,
        tax_collection: Literal["all", "taxed", "non-taxed"] = "all",
        start: Optional[str] = None,
        end: Optional[str] = None,
        variance: Optional[Literal["over", "under"]] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        """List imported transactions (Transactions page), newest first. `total` is the
        number matching the filters; page through with limit/offset (`has_more` and
        `next_offset` say when rows remain).

        The page lists the transactions of completed spreadsheet imports (list_csv_imports)
        and nothing else, so `total` 0 for a state means no imported transaction ships
        there — not that the account has no sales in it: the Sales Tax Report, the
        Detailed Analysis report and Economic Nexus Insights print totals the app stores
        separately.

        Each row has id, csv_import_id, type (Order/Refund), date, ship_to_state, provider,
        exemption_type ('' or non_exempt = none; wholesale, government, entity, marketplace,
        other), amount, tax_collected, tax_expected, total, plus `exemption_editable` — whether
        the row can be selected for mark_transactions_exempt (never for `marketplace`; rows
        with no exemption only when no sales tax was collected).

        - csv_import_id: only transactions from this spreadsheet import (list_csv_imports).
        - transaction_id: exact, case-insensitive match on the full transaction id.
        - state: ship-to state, as a two-letter code ('WA') or its full name (the page's
          Location filter).
        - provider: source provider recorded in the CSV, e.g. 'netsuite', 'amazon', 'shopify'.
        - tax_collection: all (default), taxed (tax collected) or non-taxed (no tax collected).
        - start / end: transaction date on/after and on/before (YYYY-MM-DD or MM/DD/YYYY).
        - variance: over (collected more than expected) or under (collected less).
        - limit: 1-2000 (default 50, the page size); offset: rows to skip.
        """
        if not 1 <= limit <= 2000:
            fail("limit: must be between 1 and 2000.")
        if offset < 0:
            fail("offset: must be 0 or greater.")
        data = client.get(
            TRANSACTIONS_PATH,
            params={
                "csv_import_id": csv_import_id,
                "provider_tranx_id": (transaction_id or "").strip() or None,
                "state": _ship_to_state(state),
                "provider": (provider or "").strip() or None,
                "tax_collection": None if tax_collection == "all" else tax_collection,
                "start": _date_param(start, "start"),
                "end": _date_param(end, "end"),
                "variance": variance,
                "limit": limit,
                "offset": offset,
            },
            not_found=f"csv_import_id: no spreadsheet import with id {csv_import_id}.",
        )
        rows = [
            {
                **row,
                "exemption_editable": exemption_editable(
                    str(row.get("exemption_type") or ""), float(row.get("tax_collected") or 0)
                ),
            }
            for row in data.get("transactions", [])
        ]
        total = int(data.get("total", len(rows)))
        result: dict[str, Any] = {
            "transactions": rows,
            "total": total,
            "limit": limit,
            "offset": offset,
            "has_more": offset + len(rows) < total,
        }
        if result["has_more"]:
            result["next_offset"] = offset + len(rows)
        if total == 0:
            result["notes"] = [
                "No imported transaction matches these filters. Only the transactions of "
                "completed spreadsheet imports are listed, as on the page."
            ]
        return result

    @mcp.tool(annotations=read_only("Get Transaction"))
    def get_transaction(transaction_id: str, csv_import_id: int) -> dict[str, Any]:
        """Read one transaction's details (the Transaction Details drawer): type, date,
        provider, shipped-from / shipped-to city and state, line items, shipping, handling,
        discount, order_subtotal, sales_tax and order_total.

        - transaction_id + csv_import_id: both from a list_transactions row. The id is
          matched exactly as shown there (case-sensitive, e.g. 'INV-10701').
        """
        return client.get(
            f"{TRANSACTIONS_PATH}/{_path_segment(transaction_id)}",
            params={"csv_import_id": csv_import_id},
            not_found=(
                f"No transaction '{transaction_id}' in spreadsheet import {csv_import_id}. "
                "Take both ids from the same list_transactions row."
            ),
        )

    @mcp.tool(annotations=write("Mark Transactions Exempt", destructive=True))
    def mark_transactions_exempt(
        transactions: list[TransactionRef],
        exemption_type: Literal["wholesale", "government", "entity", "non_exempt"],
    ) -> dict[str, Any]:
        """Apply an exemption type to one or more transactions (Transactions page → tick rows
        → "Mark exempt" → choose). One exemption override is stored per transaction, replacing
        any earlier override for it.

        - transactions: the rows to change, each {csv_import_id, transaction_id} taken from
          list_transactions (at least one). The transaction id must be written exactly as
          listed, including upper/lower case ('INV-10701', not 'inv-10701').
        - exemption_type: `wholesale` ("Wholesale or Resale Exempt"), `government`
          ("Government Entity Exempt"), `entity` ("Entity Exempt") or `non_exempt`
          ("Not exempt").

        Only editable rows can be changed (`exemption_editable` in list_transactions): never a
        `marketplace` transaction, and a transaction with no exemption only if no sales tax
        was collected on it. If any listed transaction is unknown or not editable the server
        rejects the whole batch and nothing is changed.
        """
        if not transactions:
            fail("transactions: list at least one {csv_import_id, transaction_id} to update.")
        updates = [
            {"csv_import_id": ref.csv_import_id, "transaction_id": ref.transaction_id.strip()}
            for ref in transactions
        ]
        try:
            result = client.patch(
                f"{TRANSACTIONS_PATH}/exemption",
                {"updates": updates, "exemption_type": exemption_type},
            )
        except BackendError as exc:
            if "not found or not editable" in exc.detail:
                fail(
                    f"{exc.detail}. Nothing was changed. Each transaction_id must be written "
                    "exactly as list_transactions shows it (ids are case-sensitive) together "
                    "with the csv_import_id of the same row. A transaction is editable only if "
                    "it is not 'marketplace' and, when it has no exemption, no sales tax was "
                    "collected on it — check exemption_editable in list_transactions."
                )
            raise
        return {
            "updated": result.get("updated", len(updates)),
            "exemption_type": exemption_type,
            "label": MARK_EXEMPT_OPTIONS[exemption_type],
            "transactions": updates,
        }
