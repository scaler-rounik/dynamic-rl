"""The Sales Tax Report as the /summary/<STATE> page prints it.

``GET /api/summary/{state}`` returns, for the Actual and the Expected tab, a *template*: the
per-state layout the page draws (summary lines, jurisdiction / schedule tables, totals). The
template carries every label and amount on screen, mixed with layout attributes (widths,
alignment, highlight flags). This module keeps the content and drops the layout, following
the page's own renderer (``frontend/components/summary/TemplateReport``) for reading order,
for which amount a line shows, and for the sign of credits.

Only what a tab prints is returned. The response's other numeric fields are not repeated:
where a state's layout adds its own items (Washington's B&O tax, for instance) they are not
the totals on screen, and some of them (a jurisdiction row the layout does not draw) are not
on screen at all.
"""

from __future__ import annotations

from typing import Any, Optional

TAB_TITLES = {
    "actual": "Actual Sales Tax Collected",
    "expected": "Expected Sales Tax Due",
    "insights": "Transaction insights",
}


def _number(value: Any) -> Optional[float]:
    return None if value is None else float(value)


def _summary_line(
    row: dict[str, Any], deductions_breakdown: list[dict[str, Any]]
) -> dict[str, Any]:
    """One line of the summary block: label, amount column, tax column."""
    line: dict[str, Any] = {"label": row.get("label")}
    if row.get("is_subtotal"):
        # A subtotal prints one figure beside its label: the tax if it has one, else the amount.
        value = row.get("tax_amount")
        if value is None:
            value = row.get("amount")
        line["amount"] = float(value or 0)
        line["subtotal"] = True
    else:
        if row.get("amount") is not None:
            line["amount"] = float(row["amount"])
        if row.get("tax_amount") is not None:
            line["tax"] = float(row["tax_amount"])
    if row.get("integer_format"):
        line["printed_in_whole_dollars"] = True
    # The Deductions/Exemptions "?" popover lists what the deductions are made of.
    if row.get("tooltip") == "deductions" and deductions_breakdown:
        line["breakdown"] = [
            {"label": item.get("label"), "amount": _number(item.get("amount"))}
            for item in deductions_breakdown
        ]
    if row.get("section_ref"):
        line["table"] = row["section_ref"]
    return line


def _column_name(column: dict[str, Any], index: int = 1) -> str:
    """The printed column header; an unheaded column is named by its key ("name" if first)."""
    label = str(column.get("label") or "").strip()
    if label:
        return label
    return "name" if index == 0 else str(column.get("key"))


def _column_names(columns: list[dict[str, Any]]) -> list[str]:
    """One distinct name per column, in order (a repeated header gets its position added)."""
    names: list[str] = []
    for index, column in enumerate(columns):
        name = _column_name(column, index)
        if name in names or (index > 0 and name == "code"):
            name = f"{name} ({index + 1})"
        names.append(name)
    return names


def _table_row(
    row: dict[str, Any], columns: list[dict[str, Any]], *, header_only_cells: bool = False
) -> dict[str, Any]:
    """One table row keyed by column header; the first column names the row (+ its code)."""
    cells = {cell.get("col"): cell for cell in row.get("cells") or []}
    names = _column_names(columns)
    out: dict[str, Any] = {}
    for index, column in enumerate(columns):
        cell = cells.get(column.get("key")) or {}
        if index == 0:
            if cell.get("code"):
                out["code"] = cell["code"]
            out[names[0]] = cell.get("text")
            continue
        if header_only_cells and (cell.get("value") is None or column.get("is_rate")):
            continue  # a group header shows money subtotals only
        if column.get("is_code") or cell.get("code"):
            value: Any = " ".join(str(part) for part in (cell.get("code"), cell.get("text")) if part)
        elif cell.get("text") is not None:
            value = cell["text"]
        else:
            value = _number(cell.get("value"))  # None prints as a dash
        out[names[index]] = value
    if row.get("is_total"):
        out["total_row"] = True
    return out


def _group_subtotal(group: dict[str, Any], columns: list[dict[str, Any]]) -> dict[str, Any]:
    """The figures beside a collapsible group heading (given, else summed by the page)."""
    subtotal = group.get("subtotal")
    if subtotal is None:
        cells: list[dict[str, Any]] = []
        for column in columns:
            key = column.get("key")
            if column.get("is_code") or column.get("is_rate") or key in ("name", "label"):
                continue
            values = [
                cell.get("value")
                for row in group.get("rows") or []
                for cell in row.get("cells") or []
                if cell.get("col") == key and cell.get("value") is not None
            ]
            if values:
                cells.append({"col": key, "value": round(sum(float(v) for v in values), 2)})
        subtotal = {"cells": cells}
    shown = _table_row(subtotal, columns, header_only_cells=True)
    if columns:
        shown.pop(_column_names(columns)[0], None)
    shown.pop("code", None)
    return shown


def _table(section: dict[str, Any], anchor_label: Optional[str]) -> dict[str, Any]:
    columns = list(section.get("columns") or [])
    groups = list(section.get("groups") or [])
    table: dict[str, Any] = {"id": section.get("id")}
    if section.get("title"):
        table["title"] = section["title"]
    if section.get("tooltip"):
        table["help"] = section["tooltip"]
    if anchor_label:
        table["under_line"] = anchor_label
    names = _column_names(columns)
    table["columns"] = names
    column_help = {
        name: column["tooltip"]
        for name, column in zip(names, columns, strict=True)
        if column.get("tooltip")
    }
    if column_help:
        table["column_help"] = column_help
    if any(group.get("title") for group in groups):
        rendered = []
        for group in groups:
            entry: dict[str, Any] = {"title": group.get("title")}
            # Indented layouts print a plain heading; the others a heading with subtotals.
            if group.get("title") and not section.get("indent_children"):
                entry["subtotal"] = _group_subtotal(group, columns)
            entry["rows"] = [_table_row(row, columns) for row in group.get("rows") or []]
            rendered.append(entry)
        table["groups"] = rendered
    else:
        table["rows"] = [
            _table_row(row, columns) for group in groups for row in group.get("rows") or []
        ]
    footer_lines = [
        {"label": line.get("label"), "amount": _number(line.get("amount"))}
        for line in section.get("footer_lines") or []
    ]
    if footer_lines:
        table["totals"] = footer_lines
    if not section.get("default_open", True):
        table["collapsed_until_clicked"] = True
    return table


def _credit(line: dict[str, Any]) -> dict[str, Any]:
    amount = float(line.get("amount") or 0)
    # A deduction prints in parentheses, i.e. as a negative amount (a zero one prints as zero).
    signed = -amount if line.get("negative") and amount else amount
    return {"label": line.get("label"), "amount": signed}


def _totals(footer: dict[str, Any]) -> list[dict[str, Any]]:
    """The totals block, top to bottom, in the page's own order."""
    credits = [_credit(line) for line in footer.get("credit_lines") or []]
    lines = [_credit(line) for line in footer.get("pre_total_lines") or []]
    lines.append({"label": footer.get("total_label"), "amount": _number(footer.get("total_amount"))})
    lines.extend(_credit(line) for line in footer.get("post_total_lines") or [])
    if footer.get("credits_first"):
        lines.extend(credits)
    lines.append(
        {"label": footer.get("payments_label"), "amount": _number(footer.get("payments_made"))}
    )
    if not footer.get("credits_first"):
        lines.extend(credits)
    if footer.get("show_due", True):
        lines.append(
            {
                "label": footer.get("due_label"),
                "due_date": footer.get("due_date"),
                "amount": _number(footer.get("due_amount")),
            }
        )
    return lines


def _legacy_tab(table: dict[str, Any], expected: bool) -> dict[str, Any]:
    """The page's built-in generic layout, used only when a response carries no template."""
    taxed = "Expected Taxable Sales" if expected else "Taxed Sales"
    tax = "Expected Tax Due" if expected else "Tax Collected"
    totals: list[dict[str, Any]] = [
        {"label": "Total Tax", "amount": _number(table.get("total_tax"))},
        {"label": "Sales tax payments made", "amount": _number(table.get("payments_made"))},
    ]
    if expected and table.get("excess_tax_collected"):
        totals.append(
            {"label": "Excess Tax Collected", "amount": _number(table["excess_tax_collected"])}
        )
    totals.append(
        {
            "label": "Expected total tax due" if expected else "Minimum total tax due",
            "due_date": table.get("due_date"),
            "amount": _number(table.get("due_amount")),
        }
    )
    return {
        "tax_column": "Expected Sales Tax Due" if expected else "Actual Sales Tax Collected",
        "lines": [
            {"label": "Gross Sales", "amount": _number(table.get("gross_sales"))},
            {"label": "Marketplace Sales", "amount": _number(table.get("marketplace_sales"))},
            {
                "label": "Deductions/Exemptions",
                "amount": _number(table.get("deductions_exemptions")),
            },
            {
                "label": "Sales Subject to State Tax",
                "amount": _number(table.get("state_taxable_sales")),
                "tax": _number(table.get("state_tax")),
            },
            {
                "label": "Sales Subject to Local Tax",
                "amount": _number(table.get("local_taxable_sales")),
                "tax": _number(table.get("local_tax")),
                "table": "local",
            },
        ],
        "tables": [
            {
                "id": "local",
                "under_line": "Sales Subject to Local Tax",
                "columns": ["name", "Rate", "Total Sales", "Deductions", taxed, tax],
                "rows": [
                    {
                        "code": row.get("code"),
                        "name": row.get("name"),
                        "Rate": _number(row.get("rate")),
                        "Total Sales": _number(row.get("total_sales")),
                        "Deductions": _number(row.get("deductions")),
                        taxed: _number(row.get("taxable_sales")),
                        tax: _number(row.get("tax_amount")),
                    }
                    for row in table.get("jurisdictions") or []
                ],
            }
        ],
        "totals": totals,
    }


def render_tab(table: dict[str, Any], *, expected: bool) -> dict[str, Any]:
    """What the Actual / Expected tab prints, top to bottom."""
    template = table.get("template")
    if not isinstance(template, dict):
        return _legacy_tab(table, expected)
    rows = list(template.get("rows") or [])
    sections = list(template.get("sections") or [])
    anchors = {row["section_ref"]: row.get("label") for row in rows if row.get("section_ref")}
    breakdown = list(table.get("deductions_breakdown") or [])
    tab: dict[str, Any] = {}
    banners = [banner.get("text") for banner in template.get("banners") or [] if banner.get("text")]
    if banners:
        tab["banners"] = banners
    tab["gross_sales_note"] = template.get("gross_note")
    tab["tax_column"] = template.get("amount_header")
    tab["lines"] = [_summary_line(row, breakdown) for row in rows]
    tab["tables"] = [_table(section, anchors.get(section.get("id"))) for section in sections]
    tab["totals"] = _totals(template.get("footer") or {})
    return tab
