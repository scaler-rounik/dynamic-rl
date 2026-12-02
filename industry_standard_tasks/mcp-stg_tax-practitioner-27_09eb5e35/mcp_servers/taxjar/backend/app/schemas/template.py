"""Descriptor schema for the per-state Sales Tax Report template system.

TaxJar renders the Sales Tax Report differently per state (18 distinct layouts).
Rather than one React branch per state, the backend emits a *structural*
descriptor — ordered summary rows + N collapsible sections (each with its own
columns and optionally grouped rows) + a footer — and one generic frontend
renderer draws any of them. Kept 1:1 with frontend ``TemplateTypes.ts``.
"""

from __future__ import annotations

from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel

Emphasis = Literal["normal", "expected", "subtotal"]
Align = Literal["left", "right"]
BannerKind = Literal["nexus_address", "refund_alert"]


class CreditLine(BaseModel):
    """A footer credit/discount line (e.g. "Expected Vendor's Compensation")."""

    label: str
    amount: float
    negative: bool = True  # shown as a subtraction; False = informational
    bold: bool = False  # render bold (e.g. AZ accounting-credit lines)
    tooltip: Optional[str] = None  # help-icon body shown after the label


class LabeledAmount(BaseModel):
    """A category → amount line for a tooltip breakdown (e.g. deductions)."""

    label: str
    amount: float


class TemplateRow(BaseModel):
    """A summary (top-block) row: label + amount + optional right-hand tax cell."""

    label: str
    tooltip: Optional[str] = None
    amount: Optional[float] = None  # None => no amount cell (section-anchor rows)
    tax_amount: Optional[float] = None  # right-hand tax column; None => blank
    emphasis: Emphasis = "normal"
    indent: int = 0
    is_subtotal: bool = False
    credit: bool = False  # right-aligned discount line rendered italic (e.g. VA Dealer Discount)
    section_ref: Optional[str] = None  # collapsible toggle for section with this id
    integer_format: bool = False  # AK expected-tab $0 (no decimals)
    # Optional category breakdown shown inside this row's tooltip (Deductions).
    breakdown: list[LabeledAmount] = []


class TableColumn(BaseModel):
    key: str
    label: str
    tooltip: Optional[str] = None
    # Optional fixed width (CSS length, e.g. "50%"). When any column in a
    # section sets it, the table uses a fixed layout with a <colgroup> so its
    # columns line up with the main summary table (e.g. WA's B&O block).
    width: Optional[str] = None
    align: Align = "right"
    is_deduction: bool = False  # render with DeductionCell popover
    is_rate: bool = False  # formatRate instead of formatCurrency
    is_code: bool = False  # gray code chip
    # Render the code chip AFTER the name text ("NAME [chip]") instead of before.
    # California's Schedule A/B list the county code after the county name.
    code_after: bool = False
    # Whether this column's cells get the expected-tab amber/cream highlight.
    # Explicit so a backend key rename can't silently change highlighting.
    highlight: bool = True


class TableCell(BaseModel):
    col: str  # matches TableColumn.key
    value: Optional[float] = None  # None => render "—"
    text: Optional[str] = None  # non-numeric override (name)
    code: Optional[str] = None  # gray code chip shown before text (jurisdiction code)
    tooltip: Optional[str] = None  # help-icon key on the cell text (e.g. "__marketplace__")


class TableRow(BaseModel):
    cells: list[TableCell]
    is_total: bool = False


class TableGroup(BaseModel):
    title: Optional[str] = None  # FL bracket / LA parish; None => ungrouped
    rows: list[TableRow]
    subtotal: Optional[TableRow] = None


class SectionFooterLine(BaseModel):
    """A line shown directly under a section's table (e.g. WA "Expected State +
    Local Sales Taxes", B&O credit/total lines). Default layout pins the amount
    to the far-right (Tax Collected) column; ``centered`` lays the label +
    amount out centred instead — NC's rate subtotals use this."""

    label: str
    amount: float
    bold: bool = True
    centered: bool = False


class TemplateSection(BaseModel):
    id: str  # matches TemplateRow.section_ref
    title: Optional[str] = None
    tooltip: Optional[str] = None
    tooltip_title: Optional[str] = None  # tooltip header when it differs from title
    columns: list[TableColumn]
    groups: list[TableGroup]
    default_open: bool = True
    # When True the section renders its title as a blue, centered clickable toggle
    # (grey band) that collapses/expands the matrix, with the footer staying
    # visible below — matches SC's "Schedule for Local Taxes".
    collapsible: bool = False
    # Render the title as a centered grey full-width bar (blue text + caret) that
    # toggles this section's matrix, placed directly under its anchor row and
    # always visible even when collapsed — matches CA's "Local Tax Breakdown
    # (Schedule B)" / "District Tax Breakdown (Schedule A)" bars. Unlike
    # ``collapsible`` it keeps inline (non-scrolling) layout and normal highlight.
    centered_title: bool = False
    # Indent grouped child rows one level under their county/group header — CA's
    # Schedule A indents each district row beneath its county heading.
    indent_children: bool = False
    footer_lines: list[SectionFooterLine] = []  # subtotals under this section


class TemplateFooter(BaseModel):
    total_label: str  # "Total Sales Tax" | "Total Excise Tax" | "State + Local Taxes"
    total_amount: float
    payments_label: str = "Sales tax payments made"
    payments_made: float
    payments_tooltip: Optional[str] = (
        "How much sales tax has been paid to the state for the given time period."
    )
    # Extra credit/informational lines placed before the total and between the
    # total and the payments line (Arizona's expected-tab layout). Left empty by
    # every other state, so their footer order is unchanged.
    pre_total_lines: list[CreditLine] = []
    post_total_lines: list[CreditLine] = []
    credit_lines: list[CreditLine] = []
    # Render credit lines above the payments row (SC's "Collection Allowance"),
    # and highlight the payments row on the expected tab (SC highlights it).
    credits_first: bool = False
    highlight_payments: bool = False
    due_label: str  # "Minimum total tax due" | "Expected total tax due"
    due_amount: float
    due_tooltip: Optional[str] = (
        "Minimum amount owed on the next due date to pay sales tax to your state."
    )
    due_date: Optional[date] = None
    show_due: bool = True  # RI / NV have no total-due footer line


class Banner(BaseModel):
    kind: BannerKind
    text: str


class Template(BaseModel):
    family: str  # diagnostic only; the renderer is generic
    amount_header: str  # header over the amount column
    gross_note: str  # "(not including sales tax collected)", "(including tax)", ...
    banners: list[Banner] = []
    rows: list[TemplateRow]
    sections: list[TemplateSection] = []
    footer: TemplateFooter
    # Optional per-state override of the summary table's 50/25/25 colgroup.
    # None => the renderer's default. Used by states with no section tables
    # (e.g. AK) to cluster the value columns like the reference.
    summary_col_widths: list[str] | None = None
    # When True, footer rows render "label: value" clustered on the right
    # (single right-aligned cell) instead of following the value column — matches
    # the reference for sectionless states (e.g. AK) with wide value columns.
    cluster_footer: bool = False
    # Render a blank line between the last row and the totals footer (WI).
    footer_spacer: bool = False
