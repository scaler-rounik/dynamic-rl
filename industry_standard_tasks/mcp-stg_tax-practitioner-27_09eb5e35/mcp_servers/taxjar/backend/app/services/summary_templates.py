"""Per-state Sales Tax Report template registry + shared descriptor builders.

The live TaxJar report has 18 structurally distinct layouts. Each is produced by
a *recipe* — a pure function ``(RecipeCtx) -> Template`` built from the numbers we
already store (``StateSummary`` columns + jurisdiction / section rows). One
generic frontend renderer draws whatever descriptor the recipe emits.

This module holds the context type, the shared builders every recipe reuses, the
registry + ``resolve`` (GENERIC default for unknown/new states), and the four
parameterised recipes that cover ~30 states (generic / combined / state-only /
multi-rate). The 14 bespoke recipes live in ``summary_templates_states.py``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Callable, Literal, Optional

from app.schemas.summary import SummaryTableSchema
from app.schemas.template import (
    Banner,
    CreditLine,
    LabeledAmount,
    TableCell,
    TableColumn,
    TableGroup,
    TableRow,
    Template,
    TemplateFooter,
    TemplateRow,
    TemplateSection,
)

View = Literal["actual", "expected"]


@dataclass
class RecipeCtx:
    """Everything a recipe needs, assembled by ``api/summary.py``."""

    state: str
    state_name: str
    view: View
    table: SummaryTableSchema  # already-computed generic table (reuse its numbers)
    # Raw ORM values keyed for template use. ``summary`` is the StateSummary row.
    summary: object | None
    section_rows: list = field(default_factory=list)  # StateSummarySectionRow[]
    due_date: Optional[date] = None
    excess_tax: float = 0.0
    has_nexus_address: bool = True  # False => show nexus-address banner

    @property
    def expected(self) -> bool:
        return self.view == "expected"

    def col(self, name: str) -> Optional[float]:
        """Read a nullable StateSummary column, coerced to float or None."""
        if self.summary is None:
            return None
        val = getattr(self.summary, name, None)
        return float(val) if val is not None else None


Recipe = Callable[[RecipeCtx], Template]

# States that show the "please enter your nexus address" banner when the address
# is missing (origin-sourced return forms that need a home jurisdiction).
NEXUS_BANNER_STATES = {"IL", "OH", "VA", "MS", "UT"}

# Per-state gross-note text (default covers the majority).
_GROSS_NOTE = {
    "IL": "(including sales tax collected)",
    "AZ": "(including tax)",
    "HI": "(incluing sales tax reimbursement collected)",  # [sic] matches source
    "AK": "(not including sales tax collected or intrastate sales)",
    "ID": "(not including sales tax collected)",
}
_DEFAULT_GROSS_NOTE = "(not including sales tax collected)"


# --------------------------------------------------------------------------- #
# Shared builders
# --------------------------------------------------------------------------- #
def amount_header(view: View) -> str:
    # Column header over the amount column — the report uses the short form
    # ("Tax Collected" / "Expected Tax Due"), not the full tab label.
    return "Expected Tax Due" if view == "expected" else "Tax Collected"


def gross_note(state: str) -> str:
    return _GROSS_NOTE.get(state, _DEFAULT_GROSS_NOTE)


def row(
    label: str,
    *,
    amount: Optional[float] = None,
    tax: Optional[float] = None,
    tooltip: Optional[str] = None,
    emphasis: str = "normal",
    indent: int = 0,
    subtotal: bool = False,
    credit: bool = False,
    section_ref: Optional[str] = None,
    integer_format: bool = False,
    breakdown: Optional[list] = None,
) -> TemplateRow:
    return TemplateRow(
        label=label,
        tooltip=tooltip,
        amount=amount,
        tax_amount=tax,
        emphasis=emphasis,  # type: ignore[arg-type]
        indent=indent,
        is_subtotal=subtotal,
        credit=credit,
        section_ref=section_ref,
        integer_format=integer_format,
        breakdown=breakdown or [],
    )


def credit(
    label: str, amount: Optional[float], *,
    negative: bool = True, bold: bool = False, tooltip: Optional[str] = None,
) -> Optional[CreditLine]:
    """A footer credit line, or None when the amount is not applicable."""
    if amount is None:
        return None
    return CreditLine(label=label, amount=amount, negative=negative, bold=bold, tooltip=tooltip)


def excess_line(ctx: RecipeCtx) -> Optional[CreditLine]:
    """The "Excess Tax Collected" expected-tab line, shown only when non-zero.

    The reference omits this line entirely when there is no excess (the common
    $0.00 case), so it appears only alongside a real over-collection.
    """
    if not ctx.expected or not ctx.excess_tax:
        return None
    return CreditLine(label="Excess Tax Collected", amount=ctx.excess_tax, negative=False)


def banners(ctx: RecipeCtx) -> list[Banner]:
    out: list[Banner] = []
    if ctx.state in NEXUS_BANNER_STATES and not ctx.has_nexus_address:
        out.append(
            Banner(
                kind="nexus_address",
                text=(
                    f"We need more information to produce this report correctly. "
                    f"Please enter your {ctx.state_name} nexus address."
                ),
            )
        )
    # Refund/negative alert when any jurisdiction row is negative.
    if any(j.tax_amount < 0 for j in ctx.table.jurisdictions):
        out.append(
            Banner(
                kind="refund_alert",
                text=(
                    "Alert: One or more customer refunds has resulted in negative "
                    "amounts due in one or more taxing jurisdictions."
                ),
            )
        )
    return out


def footer(
    ctx: RecipeCtx,
    *,
    total_label: str,
    due_label: str,
    credit_lines: Optional[list[Optional[CreditLine]]] = None,
    pre_total_lines: Optional[list[Optional[CreditLine]]] = None,
    post_total_lines: Optional[list[Optional[CreditLine]]] = None,
    show_due: bool = True,
    total_amount: Optional[float] = None,
    due_amount: Optional[float] = None,
    credits_first: bool = False,
    highlight_payments: bool = False,
) -> TemplateFooter:
    lines = [c for c in (credit_lines or []) if c is not None]
    pre = [c for c in (pre_total_lines or []) if c is not None]
    post = [c for c in (post_total_lines or []) if c is not None]
    # On the expected tab the total line reads "Expected State + Local Taxes"
    # (the due line already arrives prefixed from the recipes). Skip the prefix
    # when the label already contains "Expected" anywhere (e.g. AZ's
    # "Total Expected State + County + Local Tax Due").
    if ctx.expected and "Expected" not in total_label:
        total_label = f"Expected {total_label}"
    return TemplateFooter(
        total_label=total_label,
        total_amount=ctx.table.total_tax if total_amount is None else total_amount,
        payments_made=ctx.table.payments_made,
        pre_total_lines=pre,
        post_total_lines=post,
        credit_lines=lines,
        credits_first=credits_first,
        highlight_payments=highlight_payments,
        due_label=due_label,
        due_amount=ctx.table.due_amount if due_amount is None else due_amount,
        due_date=ctx.due_date,
        show_due=show_due,
    )


# Standard jurisdiction column sets. ``with_rate`` toggles the Tax Rate column
# (present for TX/GA/WY, absent for most). Expected view relabels the last two.
def juris_columns(ctx: RecipeCtx, *, with_rate: bool) -> list[TableColumn]:
    """Standard jurisdiction columns. Reference order (TX/GA/WY):
    name | Total Sales | Deductions/Exemptions | [Tax Rate] | Taxed Sales | Tax.
    """
    taxed = "Expected Taxable Sales" if ctx.expected else "Taxed Sales"
    tax = "Expected Tax Due" if ctx.expected else "Tax Collected"
    cols = [
        TableColumn(key="name", label="", align="left", is_code=True),
        TableColumn(key="total_sales", label="Total Sales"),
        TableColumn(key="deductions", label="Deductions/Exemptions", is_deduction=True),
    ]
    if with_rate:
        cols.append(TableColumn(key="rate", label="Tax Rate", is_rate=True))
    cols += [
        TableColumn(
            key="taxed",
            label=taxed,
            tooltip=(
                "Total sales of items for which you're charged retailing excise "
                "tax. Items sold without excise tax are not included."
            ),
        ),
        TableColumn(key="tax", label=tax),
    ]
    return cols


def juris_section(
    ctx: RecipeCtx,
    *,
    section_id: str = "local",
    title: Optional[str] = None,
    with_rate: bool = False,
    default_open: bool = True,
) -> TemplateSection:
    """Build a standard jurisdiction table from ``ctx.table.jurisdictions``."""
    cols = juris_columns(ctx, with_rate=with_rate)
    rows: list[TableRow] = []
    for j in ctx.table.jurisdictions:
        cells = [
            TableCell(col="name", text=j.name, code=j.code),
            TableCell(col="total_sales", value=j.total_sales),
            TableCell(col="deductions", value=j.deductions),
        ]
        if with_rate:
            cells.append(TableCell(col="rate", value=j.rate))
        cells += [
            TableCell(col="taxed", value=j.taxable_sales),
            TableCell(col="tax", value=j.tax_amount),
        ]
        rows.append(TableRow(cells=cells))
    return TemplateSection(
        id=section_id,
        title=title,
        columns=cols,
        groups=[TableGroup(rows=rows)],
        default_open=default_open,
    )


# Column keys whose values are NOT amber-highlighted on the expected tab
# (gross/rate/deductions/labels). Centralised here so the frontend renderer
# reads a single explicit ``highlight`` flag instead of matching key strings.
_NON_HIGHLIGHT_KEYS = {
    "name", "label", "code", "rate", "total_sales", "gross", "deductions", "base",
}


def normalize_highlight(template: Template) -> None:
    """Set each column's ``highlight`` flag from its semantic role, in place."""
    for section in template.sections:
        for col in section.columns:
            if section.collapsible:
                # SC's collapsible "Schedule for Local Taxes" matrix shows plain
                # black values on the expected tab (no amber/cream highlight).
                col.highlight = False
                continue
            col.highlight = not (
                col.is_code
                or col.is_rate
                or col.is_deduction
                or col.key in _NON_HIGHLIGHT_KEYS
            )


def section_rows_for(ctx: RecipeCtx, section_id: str) -> list:
    """StateSummarySectionRow rows for one section, ordered, grouped later."""
    rows = [r for r in ctx.section_rows if r.section_id == section_id]
    rows.sort(key=lambda r: r.sort_order)
    return rows


def build_grouped(
    ctx: RecipeCtx,
    section_id: str,
    columns: list[TableColumn],
) -> list[TableGroup]:
    """Group ``StateSummarySectionRow``s by ``group_title`` into TableGroups.

    Each row's ``values_json`` maps column key -> number|null; ``label``/``code``/
    ``rate`` fill the fixed columns. Preserves insertion (sort_order) order.
    """
    groups: list[TableGroup] = []
    by_title: dict[Optional[str], TableGroup] = {}
    for r in section_rows_for(ctx, section_id):
        cells: list[TableCell] = []
        for c in columns:
            if c.key == "code":
                # Standalone code column (CO/AZ show Location/Business Code apart).
                cells.append(TableCell(col="code", code=r.code or "", text=""))
            elif c.key in ("name", "label"):
                # First text column carries the code chip when it is itself the
                # code column (single merged jurisdiction column).
                cells.append(
                    TableCell(col=c.key, text=r.label, code=r.code if c.is_code else None)
                )
            elif c.key == "rate":
                cells.append(TableCell(col="rate", value=float(r.rate) if r.rate is not None else None))
            else:
                v = r.values_json.get(c.key) if r.values_json else None
                cells.append(TableCell(col=c.key, value=v))
        tr = TableRow(cells=cells, is_total=r.is_total)
        grp = by_title.get(r.group_title)
        if grp is None:
            grp = TableGroup(title=r.group_title, rows=[])
            by_title[r.group_title] = grp
            groups.append(grp)
        grp.rows.append(tr)
    return groups


# --------------------------------------------------------------------------- #
# Parameterised recipes (cover ~30 states)
# --------------------------------------------------------------------------- #
def _base_rows(
    ctx: RecipeCtx, *, marketplace: bool = True, marketplace_key: str = "__marketplace__"
) -> list[TemplateRow]:
    t = ctx.table
    emp = "expected" if ctx.expected else "normal"
    rows = [row("Gross Sales", amount=t.gross_sales)]
    if marketplace:
        rows.append(
            row("Marketplace Sales", amount=t.marketplace_sales, tooltip=marketplace_key)
        )
    # Per-category breakdown (Shipping / exempt types) rendered inside the
    # Deductions/Exemptions tooltip. Empty on states/periods with no deductions.
    ded_breakdown = [
        LabeledAmount(label=b.label, amount=b.amount)
        for b in (t.deductions_breakdown or [])
    ]
    rows.append(
        row(
            "Deductions/Exemptions",
            amount=t.deductions_exemptions,
            tooltip="deductions",
            emphasis=emp,
            breakdown=ded_breakdown,
        )
    )
    return rows


def generic_recipe(ctx: RecipeCtx, *, with_rate: bool = False) -> Template:
    """State + Local rows + one collapsible jurisdiction table (most states)."""
    t = ctx.table
    emp = "expected" if ctx.expected else "normal"
    rows = _base_rows(ctx)
    rows.append(
        row("Sales Subject to State Tax", amount=t.state_taxable_sales, tax=t.state_tax,
            tooltip="taxed", emphasis=emp)
    )
    rows.append(
        row("Sales Subject to Local Tax", amount=t.local_taxable_sales, tax=t.local_tax,
            emphasis=emp, section_ref="local")
    )
    sections = [juris_section(ctx, with_rate=with_rate)] if t.jurisdictions else []
    return Template(
        family="generic",
        amount_header=amount_header(ctx.view),
        gross_note=gross_note(ctx.state),
        banners=banners(ctx),
        rows=rows,
        sections=sections,
        footer=footer(
            ctx,
            total_label="State + Local Taxes",
            due_label="Minimum sales tax due" if not ctx.expected else "Expected sales tax due",
            credit_lines=[_state_credit(ctx), excess_line(ctx)],
        ),
    )


def combined_recipe(ctx: RecipeCtx) -> Template:
    """Single "Sales Subject to State + Local Tax" row (KS, MO, NM, MI, IL-ish)."""
    t = ctx.table
    emp = "expected" if ctx.expected else "normal"
    # KS/MO/IL use the short "informational only" marketplace tooltip; other
    # combined-recipe states (NM/MI) keep the default long wording.
    ks_family = ctx.state in ("KS", "MO", "IL")
    mkey = "__marketplace_combined__" if ks_family else "__marketplace__"
    rows = _base_rows(ctx, marketplace_key=mkey)
    # KS/MO/IL show this row with no help tooltip (reference: caret only). Other
    # combined-recipe states (NM/MI) keep the "taxed" tooltip.
    combined_tip = None if ks_family else "taxed"
    rows.append(
        row("Sales Subject to State + Local Tax", amount=t.state_taxable_sales,
            tax=t.total_tax, tooltip=combined_tip, emphasis=emp,
            section_ref="local" if t.jurisdictions else None)
    )
    sections = [juris_section(ctx)] if t.jurisdictions else []
    return Template(
        family="combined",
        amount_header=amount_header(ctx.view),
        gross_note=gross_note(ctx.state),
        banners=banners(ctx),
        rows=rows,
        sections=sections,
        footer=footer(
            ctx,
            total_label="State + Local Taxes",
            due_label="Minimum sales tax due" if not ctx.expected else "Expected sales tax due",
            credit_lines=[_state_credit(ctx), excess_line(ctx)],
        ),
    )


def state_only_recipe(ctx: RecipeCtx) -> Template:
    """No local tax, no jurisdiction table (MA, PR, DC, KY, IN, CT, NJ, MI, RI)."""
    t = ctx.table
    emp = "expected" if ctx.expected else "normal"
    # State-only returns use the line-1/line-2 marketplace wording (not the
    # generic "Total {state} Sales" phrasing).
    rows = _base_rows(ctx, marketplace_key="__marketplace_line2__")
    # The reference adds a "Total Deductions/Exemptions" line = the full amount
    # subtracted from Gross (marketplace + deductions) before the taxable base.
    total_deductions = round((t.marketplace_sales or 0.0) + (t.deductions_exemptions or 0.0), 2)
    rows.append(
        row("Total Deductions/Exemptions", amount=total_deductions,
            tooltip="total_deductions", emphasis=emp)
    )
    rows.append(
        row("Sales Subject to State Tax", amount=t.state_taxable_sales, tax=t.total_tax,
            tooltip="taxed", emphasis=emp)
    )
    show_due = ctx.state not in {"RI", "NV"}
    return Template(
        family="state_only",
        amount_header=amount_header(ctx.view),
        gross_note=gross_note(ctx.state),
        banners=banners(ctx),
        rows=rows,
        sections=[],
        footer=footer(
            ctx,
            total_label="Total Sales Tax",
            due_label="Minimum sales tax due" if not ctx.expected else "Expected sales tax due",
            credit_lines=[_state_credit(ctx), excess_line(ctx)],
            show_due=show_due,
        ),
    )


def multirate_recipe(ctx: RecipeCtx) -> Template:
    """Generic + an extra reduced-rate state row (NC 2% food, MS 7%/5%, etc.).

    Uses ``grocery_taxable_sales``/``grocery_tax`` for the reduced-rate line and
    a per-state label supplied via seed ``credit_label`` convention is avoided;
    the label is chosen from a small map keyed by state.
    """
    t = ctx.table
    emp = "expected" if ctx.expected else "normal"
    label = _MULTIRATE_LABEL.get(ctx.state, "Reduced Rate Sales")
    rows = _base_rows(ctx)
    rows.append(
        row("Sales Subject to State Tax", amount=t.state_taxable_sales, tax=t.state_tax,
            tooltip="taxed", emphasis=emp)
    )
    rows.append(
        row(label, amount=ctx.col("grocery_taxable_sales") or 0.0,
            tax=ctx.col("grocery_tax") or 0.0, emphasis=emp)
    )
    rows.append(
        row("Sales Subject to Local Tax", amount=t.local_taxable_sales, tax=t.local_tax,
            emphasis=emp, section_ref="local" if t.jurisdictions else None)
    )
    sections = [juris_section(ctx)] if t.jurisdictions else []
    return Template(
        family="multirate",
        amount_header=amount_header(ctx.view),
        gross_note=gross_note(ctx.state),
        banners=banners(ctx),
        rows=rows,
        sections=sections,
        footer=footer(
            ctx,
            total_label="State + Local Taxes",
            due_label="Minimum sales tax due" if not ctx.expected else "Expected sales tax due",
            credit_lines=[_state_credit(ctx), excess_line(ctx)],
        ),
    )


_MULTIRATE_LABEL = {
    "NC": "Sales Subject to 2% Food Rate",
    "MS": "Grocery Sales Subject to State Tax at 5%",
    "ME": "Sales of Prepared Food Subject to 0.0% Tax",
    "MD": "Sales Subject to 0.0% rate",
}


def _state_credit(ctx: RecipeCtx) -> Optional[CreditLine]:
    """The single per-state expected credit line (label+amount from the seed)."""
    if not ctx.expected or ctx.summary is None:
        return None
    label = getattr(ctx.summary, "credit_label", None)
    amount = ctx.col("credit_amount")
    if label is None or amount is None:
        return None
    return CreditLine(label=label, amount=amount, negative=True)


# --------------------------------------------------------------------------- #
# Registry
# --------------------------------------------------------------------------- #
# Bespoke recipes are registered from summary_templates_states.py to avoid a
# circular import; see ``register_state_recipes`` called at import time below.
TEMPLATES: dict[str, Recipe] = {}

# IL intentionally excluded: it has a bespoke `illinois` recipe registered from
# summary_templates_states.py (which runs after this), so a _COMBINED entry here
# would be dead — the bespoke recipe always wins.
_COMBINED = ["KS", "MO", "NM", "MI"]
_STATE_ONLY = ["MA", "PR", "DC", "KY", "IN", "CT", "NJ", "RI", "NV"]
_MULTIRATE = ["MS", "ME", "MD"]
_GENERIC_WITH_RATE = ["TX", "GA", "OH", "WY"]


def _register_param_recipes() -> None:
    for s in _COMBINED:
        TEMPLATES[s] = combined_recipe
    for s in _STATE_ONLY:
        TEMPLATES[s] = state_only_recipe
    for s in _MULTIRATE:
        TEMPLATES[s] = multirate_recipe
    for s in _GENERIC_WITH_RATE:
        TEMPLATES[s] = lambda ctx: generic_recipe(ctx, with_rate=True)


def resolve(state: str) -> Recipe:
    """Recipe for a state; GENERIC fallback for unknown/new states."""
    return TEMPLATES.get(state.upper(), generic_recipe)


_register_param_recipes()

# Import bespoke recipes last so they can use the builders above and register
# themselves into TEMPLATES. (Deferred to avoid a circular import at module top.)
from app.services import summary_templates_states as _states  # noqa: E402

_states.register(TEMPLATES)
