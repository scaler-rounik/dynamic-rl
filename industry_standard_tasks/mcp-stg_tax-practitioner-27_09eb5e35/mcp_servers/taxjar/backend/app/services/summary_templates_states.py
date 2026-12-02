"""The 14 bespoke per-state Sales Tax Report recipes.

Each follows the same shape: assemble summary ``row``s, build ``TemplateSection``s
(standard jurisdiction table via ``juris_section``, or a wide/grouped table via
``build_grouped`` from stored ``StateSummarySectionRow``s), and a ``footer`` with
the state's credit lines. Structure mirrors ``scratchpad/state-report-audit.md``.
Registered into the shared ``TEMPLATES`` map via ``register``.
"""

from __future__ import annotations

from typing import Optional

from app.schemas.template import (
    LabeledAmount,
    SectionFooterLine,
    TableCell,
    TableColumn,
    TableGroup,
    TableRow,
    Template,
    TemplateFooter,
    TemplateRow,
    TemplateSection,
)
from app.services.summary_templates import (
    Recipe,
    RecipeCtx,
    amount_header,
    banners,
    build_grouped,
    credit,
    excess_line,
    footer,
    gross_note,
    juris_section,
    row,
    section_rows_for,
)


def _tpl(
    ctx: RecipeCtx,
    family: str,
    rows: list[TemplateRow],
    sections: list[TemplateSection],
    foot: TemplateFooter,
    amount_header_override: str | None = None,
    summary_col_widths: list[str] | None = None,
    cluster_footer: bool = False,
    footer_spacer: bool = False,
) -> Template:
    return Template(
        family=family,
        amount_header=amount_header_override or amount_header(ctx.view),
        gross_note=gross_note(ctx.state),
        banners=banners(ctx),
        rows=rows,
        sections=sections,
        footer=foot,
        summary_col_widths=summary_col_widths,
        cluster_footer=cluster_footer,
        footer_spacer=footer_spacer,
    )


def _emp(ctx: RecipeCtx) -> str:
    return "expected" if ctx.expected else "normal"


# --------------------------------------------------------------------------- #
# California — State / County / Local / District ladder + Schedule A/B
# --------------------------------------------------------------------------- #
def california(ctx: RecipeCtx) -> Template:
    t, e = ctx.table, _emp(ctx)
    rows = [
        row("Gross Sales", amount=t.gross_sales),
        row("Deductions/Exemptions", amount=t.deductions_exemptions, tooltip="deductions", emphasis=e),
        row("Marketplace Sales", amount=t.marketplace_sales, tooltip="__marketplace__"),
        row("Sales Subject to State Tax", amount=t.state_taxable_sales, tax=t.state_tax,
            emphasis=e, tooltip="state_tax"),
        row("Sales Subject to County Tax", amount=t.state_taxable_sales,
            tax=ctx.col("county_tax") or 0.0, emphasis=e),
        row("Sales Subject to Local Tax", amount=t.local_taxable_sales, tax=t.local_tax,
            emphasis=e, section_ref="schedule_b"),
        row("Sales Not Subject to District Tax", amount=0.0, emphasis=e),
        row("Sales Subject to District Tax", amount=ctx.col("district_taxable_sales") or 0.0,
            tax=ctx.col("district_tax") or 0.0, emphasis=e, section_ref="schedule_a"),
    ]
    # Schedule A/B use CA-specific columns, not the generic TX-style jurisdiction
    # table (verified against app.taxjar.com/summary/CA):
    #   Schedule B: County | Gross Sales | Sales Subject to Local Tax | Local Tax
    #   Schedule A: District Tax Area | Sales Subject to District Tax | District Tax
    # The last column label gains an "Expected " prefix on the expected tab.
    local_tax_label = "Expected Local Tax" if ctx.expected else "Local Tax"
    district_tax_label = "Expected District Tax" if ctx.expected else "District Tax"
    maybe = [
        _ca_schedule_b(ctx, local_tax_label),
        _generic_grouped(
            ctx, "schedule_a", "District Tax Breakdown (Schedule A)",
            [("name", "District Tax Area", "left"),
             ("taxed", "Sales Subject to District Tax", "right"),
             ("tax", district_tax_label, "right")], ctx.expected),
    ]
    # CA's Schedule A groups district rows under a plain bold COUNTY heading with
    # the jurisdiction code shown after the district name, each child row indented
    # one level (matches app.taxjar.com/summary/CA).
    sched_b = maybe[0]
    if sched_b is not None:
        # Grey centered "Local Tax Breakdown (Schedule B)" bar, expanded, with a
        # help icon (matches the reference's "?" beside the bar title).
        sched_b.centered_title = True
        sched_b.default_open = True
        sched_b.tooltip = (
            "A breakdown of local (county) tax by jurisdiction for the amounts "
            "reported as subject to local tax."
        )
        sched_b.tooltip_title = "Local Tax Breakdown (Schedule B)"
    sched_a = maybe[1]
    if sched_a is not None:
        sched_a.columns[0].code_after = True
        sched_a.indent_children = True
        sched_a.centered_title = True
        sched_a.default_open = True
        # Widths: wide "District Tax Area", then the two numeric columns pinned
        # toward the right (matching the reference's Schedule A layout).
        widths = ["54%", "30%", "16%"]
        for c, w in zip(sched_a.columns, widths):
            c.width = w
    sections: list[TemplateSection] = [s for s in maybe if s is not None]
    return _tpl(ctx, "california", rows, sections, footer(
        ctx, total_label="Total Tax",
        due_label="Minimum sales tax due" if not ctx.expected else "Expected sales tax due",
        credit_lines=[excess_line(ctx)]))


def _ca_schedule_b(ctx: RecipeCtx, local_tax_label: str) -> Optional[TemplateSection]:
    """California's Local Tax Breakdown (Schedule B).

    Columns: County | Gross Sales | Sales Subject to Local Tax | Local Tax, one
    row per county (code chip on the name), with a "Total Local Tax for All
    Counties Listed" footer line summing the local-tax column. Distinct from the
    generic ``juris_section`` (TX-style Total/Deductions/Taxed/Tax columns).
    """
    juris = ctx.table.jurisdictions
    if not juris:
        return None
    # Explicit widths so the four columns spread like the reference: a wide
    # County column, two mid-width numeric columns, and Local Tax pinned right.
    cols = [
        TableColumn(key="name", label="County", align="left", is_code=True,
                    code_after=True, width="34%"),
        TableColumn(key="gross", label="Gross Sales", width="20%"),
        TableColumn(key="taxed", label="Sales Subject to Local Tax", width="26%"),
        TableColumn(key="tax", label=local_tax_label, width="20%"),
    ]
    rows = [
        TableRow(cells=[
            TableCell(col="name", text=j.name, code=j.code),
            TableCell(col="gross", value=j.total_sales),
            TableCell(col="taxed", value=j.taxable_sales),
            TableCell(col="tax", value=j.tax_amount),
        ])
        for j in juris
    ]
    total_local_tax = round(sum(j.tax_amount for j in juris), 2)
    return TemplateSection(
        id="schedule_b",
        title="Local Tax Breakdown (Schedule B)",
        columns=cols,
        groups=[TableGroup(rows=rows)],
        default_open=False,
        footer_lines=[SectionFooterLine(
            label="Total Local Tax for All Counties Listed",
            amount=total_local_tax, bold=True)],
    )


# --------------------------------------------------------------------------- #
# New York — combined State+Local + Schedule H (Clothing)
# --------------------------------------------------------------------------- #
def new_york(ctx: RecipeCtx) -> Template:
    t, e = ctx.table, _emp(ctx)
    rows = [
        row("Gross Sales", amount=t.gross_sales),
        row("Marketplace Sales", amount=t.marketplace_sales, tooltip="__marketplace__"),
        row("Deductions/Exemptions", amount=t.deductions_exemptions, tooltip="deductions", emphasis=e),
        row("Sales Subject to State + Local Tax", amount=t.state_taxable_sales,
            tax=t.total_tax, emphasis=e, section_ref="local"),
    ]
    # Schedule H (Clothing): an expandable summary row anchoring the clothing
    # jurisdiction table. Aggregate amount/tax are the sum of the stored
    # schedule_h section rows so the row total never contradicts its breakdown.
    h_rows = section_rows_for(ctx, "schedule_h")
    if h_rows:
        h_amount = sum((r.values_json or {}).get("taxed", 0) or 0 for r in h_rows)
        h_tax = sum((r.values_json or {}).get("tax", 0) or 0 for r in h_rows)
        rows.append(
            row("Sales Subject to Schedule H (Clothing)", amount=h_amount, tax=h_tax,
                emphasis=e, section_ref="schedule_h")
        )
    # NY local table column order: Total Sales | Deductions | Taxed | Rate | Tax
    # (Rate sits after Taxed, unlike the generic TX order).
    ny_taxed = "Expected Taxable Sales" if ctx.expected else "Taxed Sales"
    ny_tax = "Expected Tax Due" if ctx.expected else "Tax Collected"
    # The "?" help beside the Taxed Sales header (both tables) — matches the
    # reference's Taxed Sales tooltip copy.
    taxed_tip = (
        "TaxJar sometimes refers to this as Taxed Sales because it is the total "
        "sales when tax was collected."
    )
    local = juris_section(ctx, section_id="local")
    # Explicit widths spread the six columns across the full width like the
    # reference (a wide name column, then evenly-distributed numeric columns),
    # instead of clustering them at the right edge.
    local.columns = [
        TableColumn(key="name", label="", align="left", is_code=True, width="28%"),
        TableColumn(key="total_sales", label="Total Sales", width="15%"),
        TableColumn(key="deductions", label="Deductions/Exemptions", is_deduction=True, width="16%"),
        TableColumn(key="taxed", label=ny_taxed, tooltip=taxed_tip, width="13%"),
        TableColumn(key="rate", label="Tax Rate", is_rate=True, width="13%"),
        TableColumn(key="tax", label=ny_tax, width="15%"),
    ]
    # Populate the rate cell the generic juris_section omitted. The generic
    # section builds exactly one row per jurisdiction, so the two are aligned.
    for grp in local.groups:
        for tr, j in zip(grp.rows, ctx.table.jurisdictions, strict=True):
            tr.cells.append(TableCell(col="rate", value=j.rate))
    # Title is None: the anchor summary row already labels it, and the reference
    # shows the breakdown directly under the row (no repeated heading). The
    # jurisdiction column header is blank to match the reference.
    sched_h = _generic_grouped(
        ctx, "schedule_h", None,
        [("name", "", "left"), ("taxed", ny_taxed, "right"),
         ("rate", "Tax Rate", "right"), ("tax", ny_tax, "right")], ctx.expected)
    # Align Schedule H's three value columns under the main local table's last
    # three (Taxed / Rate / Tax): the wide name column absorbs the leading 56%.
    if sched_h is not None:
        for c, w in zip(sched_h.columns, ["59%", "13%", "13%", "15%"]):
            c.width = w
        for c in sched_h.columns:
            if c.key == "taxed":
                c.tooltip = taxed_tip
    sections = [local] + ([sched_h] if sched_h else [])
    return _tpl(ctx, "new_york", rows, sections, footer(
        ctx, total_label="State + Local Taxes",
        due_label="Minimum sales tax due" if not ctx.expected else "Expected sales tax due",
        credit_lines=[credit("Expected Vendor Collection Credit",
                             ctx.col("vendor_collection_credit")), excess_line(ctx)]))


# --------------------------------------------------------------------------- #
# Hawaii — general-excise regime
# --------------------------------------------------------------------------- #
def hawaii(ctx: RecipeCtx) -> Template:
    t, e = ctx.table, _emp(ctx)
    rows = [
        row("Gross Sales", amount=t.gross_sales),
        row("Deductions/Exemptions", amount=t.deductions_exemptions, tooltip="deductions", emphasis=e),
        row("Sales Subject to Wholesaling Tax", amount=ctx.col("wholesaling_sales") or 0.0,
            tax=ctx.col("wholesaling_tax") or 0.0, emphasis=e),
        row("Sales Subject to Retailing + Surcharge Tax", amount=ctx.col("retailing_sales") or 0.0,
            tax=ctx.col("retailing_tax") or 0.0, emphasis=e),
    ]
    return _tpl(ctx, "hawaii", rows, [], footer(
        ctx, total_label="Total Excise Tax",
        due_label="Minimum excise tax due" if not ctx.expected else "Expected excise tax due",
        credit_lines=[excess_line(ctx)]))


# --------------------------------------------------------------------------- #
# Washington — destination jurisdictions + expected B&O tax block
# --------------------------------------------------------------------------- #
def washington(ctx: RecipeCtx) -> Template:
    t, e = ctx.table, _emp(ctx)
    rows = [
        row("Gross Sales", amount=t.gross_sales),
        row("Marketplace Sales", amount=t.marketplace_sales, tooltip="__marketplace__"),
        row("Deductions/Exemptions", amount=t.deductions_exemptions, tooltip="deductions", emphasis=e),
        row("Sales Subject to State Tax", amount=t.state_taxable_sales, tax=t.state_tax,
            emphasis=e, tooltip="state_tax"),
        row("Sales Subject to Local Tax", amount=t.local_taxable_sales, tax=t.local_tax,
            emphasis=e, section_ref="local"),
    ]
    local = juris_section(ctx, section_id="local", with_rate=True)
    # "Expected State + Local Sales Taxes" subtotal sits under the jurisdiction
    # table on the expected tab; on the actual tab the footer total covers it.
    sl_label = "Expected State + Local Sales Taxes" if ctx.expected else "State + Local Taxes"
    local.footer_lines = [SectionFooterLine(label=sl_label, amount=t.total_tax)]
    sections = [local]
    credits: list = [excess_line(ctx)]
    total_label = "State + Local Taxes"
    total_amount = None
    due_amount = None
    if ctx.expected:
        bo = _bo_section(ctx)
        if bo:
            sections.append(bo)
            # Combined "Expected Total Tax" = state+local + B&O; due adds excess.
            total_label = "Expected Total Tax"
            bo_total = ctx.col("bo_total") or 0.0
            total_amount = round(t.total_tax + bo_total, 2)
            due_amount = round(total_amount + ctx.excess_tax, 2)
    return _tpl(ctx, "washington", rows, sections, footer(
        ctx, total_label=total_label,
        due_label="Minimum total tax due" if not ctx.expected else "Expected total tax due",
        credit_lines=credits, total_amount=total_amount, due_amount=due_amount))


def _bo_section(ctx: RecipeCtx) -> Optional[TemplateSection]:
    lines = [
        ("Sales Subject to Retailing B&O Tax", ctx.col("bo_retailing_sales"), ctx.col("bo_retailing_tax")),
        ("Sales Subject to Wholesaling B&O Tax", ctx.col("bo_wholesaling_sales"), ctx.col("bo_wholesaling_tax")),
        ("Sales Subject to Services B&O Tax", ctx.col("bo_services_sales"), ctx.col("bo_services_tax")),
    ]
    if all(base is None for _l, base, _t in lines):
        return None
    from app.schemas.template import SectionFooterLine as SFL
    from app.schemas.template import TableCell, TableRow

    # Widths match the main summary table (label 50% / amount 25% / tax 25%) so
    # the B&O base+tax columns line up directly under the gross/tax columns. The
    # "Expected B&O Tax Due" header sits right-aligned in the last (tax) column,
    # mirroring the main table's "Expected Tax Due" header.
    cols = [
        TableColumn(key="label", label="", align="right", width="50%"),
        TableColumn(key="base", label="", align="right", width="25%"),
        TableColumn(key="tax", label="Expected B&O Tax Due", align="right", width="25%"),
    ]
    trows = [
        TableRow(cells=[TableCell(col="label", text=label),
                        TableCell(col="base", value=base or 0.0),
                        TableCell(col="tax", value=tax or 0.0)])
        for label, base, tax in lines
    ]
    return TemplateSection(
        id="bo", title=None, columns=cols, groups=[TableGroup(rows=trows)],
        footer_lines=[
            SFL(label="Less Small Business B&O Tax Credit",
                amount=ctx.col("bo_credit") or 0.0, bold=False),
            SFL(label="Expected Total B&O Tax", amount=ctx.col("bo_total") or 0.0, bold=True),
        ])


# --------------------------------------------------------------------------- #
# Colorado — state-administered + self-collecting home-rule sections
# --------------------------------------------------------------------------- #
def colorado(ctx: RecipeCtx) -> Template:
    from app.schemas.template import TableCell, TableRow

    t = ctx.table
    # Colorado shows no top summary block at all (no Gross Sales / Marketplace /
    # Deductions rows). Excluded sales appear only in the "Exclusions" section,
    # followed by the state-admin and home-rule jurisdiction tables.
    rows: list = []
    # "Exclusions" section: a 50% spacer keeps the bold "Exclusions" header and
    # its "Marketplace Sales" line starting just right of center, with the value
    # right-aligned in the last column (aligned with the main value column).
    excl_cols = [
        TableColumn(key="spacer", label="", align="left", width="58%"),
        TableColumn(key="label", label="Exclusions", align="left", width="17%"),
        TableColumn(key="value", label="", align="right", width="25%"),
    ]
    exclusions = TemplateSection(
        id="exclusions", title=None, columns=excl_cols,
        groups=[TableGroup(rows=[TableRow(cells=[
            TableCell(col="label", text="Marketplace Sales", tooltip="__marketplace__"),
            TableCell(col="value", value=t.marketplace_sales),
        ])])])
    loc_cols = [
        TableColumn(key="code", label="Location Code", align="left", is_code=True),
        TableColumn(key="name", label="Location Name", align="left"),
        TableColumn(key="total_sales", label="Gross Sales"),
        TableColumn(key="deductions", label="Deductions", is_deduction=True),
        TableColumn(key="taxed", label="Expected Taxable Sales" if ctx.expected else "Taxed Sales"),
        TableColumn(key="tax", label="Expected Tax Due" if ctx.expected else "Tax Collected"),
    ]
    if ctx.expected:
        loc_cols += [
            TableColumn(key="excess", label="Excess Tax Collected"),
            TableColumn(key="service_fee", label="Service Fee"),
            TableColumn(key="total_due", label="Total Due For Site"),
        ]
    state_admin = TemplateSection(
        id="state_admin", title=None, columns=loc_cols,
        groups=build_grouped(ctx, "state_admin", loc_cols) or [TableGroup(rows=[])])
    hr_cols = [
        TableColumn(key="code", label="Location Code", align="left", is_code=True),
        TableColumn(key="name", label="Jurisdiction", align="left"),
        TableColumn(key="total_sales", label="Gross Sales"),
        TableColumn(key="deductions", label="Exemptions", is_deduction=True),
        TableColumn(key="taxed", label="Expected Taxable Sales" if ctx.expected else "Taxed Sales"),
        TableColumn(key="tax", label="Expected Tax Due" if ctx.expected else "Tax Collected"),
    ]
    home_rule = TemplateSection(
        id="home_rule", title="Local Sales Taxes for Self-Collecting Home Rule Cities",
        columns=hr_cols, groups=build_grouped(ctx, "home_rule", hr_cols) or [TableGroup(rows=[])])
    credits = [excess_line(ctx), credit("Service Fee", ctx.col("service_fee"))]
    return _tpl(ctx, "colorado", rows, [exclusions, state_admin, home_rule], footer(
        ctx, total_label="Total Tax Collected" if not ctx.expected else "Expected Total Tax Collected",
        due_label="Minimum sales tax due" if not ctx.expected else "Expected sales tax due",
        credit_lines=credits))


# --------------------------------------------------------------------------- #
# Florida — discretionary surtax, counties grouped by surtax rate
# --------------------------------------------------------------------------- #
def florida(ctx: RecipeCtx) -> Template:
    t, e = ctx.table, _emp(ctx)
    rows = [
        row("Gross Sales", amount=t.gross_sales),
        row("Deductions/Exemptions", amount=t.deductions_exemptions, tooltip="deductions", emphasis=e),
        row("Sales Subject to State Tax", amount=t.state_taxable_sales, tax=t.state_tax,
            emphasis=e, tooltip="state_tax"),
        row("Sales Subject to Discretionary Surtax", amount=t.local_taxable_sales,
            tax=t.local_tax, emphasis=e, section_ref="surtax", tooltip="surtax"),
    ]
    # Discretionary-surtax detail lines are aggregated from the per-county surtax
    # rows (the same jurisdiction data the expandable table shows), never
    # synthesized from fixed percentages: sales into no-surtax counties are "not
    # subject"; sales into counties whose rate differs from the home county's are
    # summed with the surtax they collected. When there are no jurisdiction rows,
    # the detail lines are omitted rather than shown as fabricated figures.
    surtax_rows = section_rows_for(ctx, "surtax")
    if surtax_rows:
        def _no_surtax(r: object) -> bool:
            return "no surtax" in (getattr(r, "group_title", "") or "").lower()

        def _sum(rows_: list, key: str) -> float:
            return round(sum((r.values_json or {}).get(key, 0) or 0 for r in rows_), 2)

        no_surtax_rows = [r for r in surtax_rows if _no_surtax(r)]
        diff_rows = [r for r in surtax_rows if not _no_surtax(r)]
        rows.append(
            row("Taxable Sales Not Subject to Discretionary Surtax",
                amount=_sum(no_surtax_rows, "taxed"), tax=0.0, emphasis=e,
                tooltip="surtax_not_subject")
        )
        rows.append(
            row("Sales Subject to Discretionary Surtax at a Rate Different Than Your County's 0.00%",
                amount=_sum(diff_rows, "taxed"), tax=_sum(diff_rows, "surtax"),
                emphasis=e, tooltip="surtax_diff_rate")
        )
    cols = [
        TableColumn(key="name", label="", align="left"),
        TableColumn(key="total_sales", label="Total Sales"),
        TableColumn(key="taxed", label="Taxed Sales"),
        TableColumn(key="surtax", label="Expected Surtax Collected" if ctx.expected else "Surtax Collected"),
    ]
    surtax = TemplateSection(id="surtax", title=None, columns=cols,
                             groups=build_grouped(ctx, "surtax", cols) or [TableGroup(rows=[])])
    credits = [credit("Less Lawful Deductions", 0.0)]
    if ctx.expected:
        credits.append(credit("Less Collection Allowance", ctx.col("collection_allowance")))
    return _tpl(ctx, "florida", rows, [surtax], footer(
        ctx, total_label="Total Sales Tax" if not ctx.expected else "Expected Total Sales Tax",
        due_label="Minimum sales tax due" if not ctx.expected else "Expected sales tax due",
        credit_lines=credits))


# --------------------------------------------------------------------------- #
# Louisiana — parish-based wide schedule
# --------------------------------------------------------------------------- #
def louisiana(ctx: RecipeCtx) -> Template:
    t, e = ctx.table, _emp(ctx)
    rows = [
        row("Gross Sales of Tangible Personal Property", amount=t.gross_sales,
            tooltip="la_gross_tpp"),
        row("Deductions/Exemptions", amount=t.deductions_exemptions, tooltip="la_deductions", emphasis=e),
        row("Taxable Sales of Tangible Personal Property", amount=t.state_taxable_sales,
            tax=t.state_tax, tooltip="la_taxed", emphasis=e),
        row("Non-Taxable Services", amount=0.0),
        row("Taxable Services", amount=0.0, tax=0.0, tooltip="la_taxable_services", emphasis=e),
        row("Sales Subject to Local Tax", amount=t.local_taxable_sales, tax=t.local_tax,
            emphasis=e, section_ref="parish"),
    ]
    la_tax_col = "Expected Tax Due" if ctx.expected else "Tax Collected"
    # (key, label, align, tooltip) — the reference shows ? popovers on the three
    # derived-sales columns.
    keys = [
        ("name", "", "left", None),
        ("gross", "Gross Sales", "right", None),
        ("deductions", "Deductions/Exemptions", "right", None),
        ("prescription", "Prescription Drug Sales", "right",
         "Prescription Drug Sales: Report on line 16a in Remote Seller Return."),
        ("all_other", "All Other Gross Sales", "right",
         "All Other Gross Sales: Report on line 16b in Remote Seller Return."),
        ("adjusted", "Adjusted Gross Sales", "right",
         "Total sales of locally taxable items."),
        ("gross_tax", "Gross Tax Due", "right", None),
        ("tax", la_tax_col, "right", None),
    ]
    cols = [
        TableColumn(key=k, label=lbl, align=a, tooltip=tip)  # type: ignore[arg-type]
        for k, lbl, a, tip in keys
    ]
    parish = TemplateSection(id="parish", title=None, columns=cols,
                             groups=build_grouped(ctx, "parish", cols) or [TableGroup(rows=[])])
    # Expected-tab credit ladder mirrors the reference (state + local, split).
    # Amounts are 0 — we don't model over-collection or vendor's compensation —
    # matching the reference's $0.00 lines; the structure is what's furnished.
    credits = (
        [
            credit("State Excess Tax Collected", 0.0),
            credit("Local Excess Tax Collected", 0.0),
            credit("Expected State Vendor's Compensation", 0.0),
            credit("Expected Local Vendor's Compensation", 0.0),
        ]
        if ctx.expected
        else []
    )
    return _tpl(ctx, "louisiana", rows, [parish], footer(
        ctx, total_label="Total Sales Tax" if not ctx.expected else "Expected Gross Total Sales Tax",
        due_label="Minimum sales tax due" if not ctx.expected else "Expected sales tax due",
        credit_lines=credits),
        amount_header_override="Expected Gross Tax Due" if ctx.expected else None)


# --------------------------------------------------------------------------- #
# Arizona — Counties + Cities tables with Business Codes
# --------------------------------------------------------------------------- #
def arizona(ctx: RecipeCtx) -> Template:
    # Arizona shows only the summary lines (no per-county / per-city breakdown
    # tables): Gross Sales, Deductions/Exemptions, State + County Tax, City Tax.
    t, e = ctx.table, _emp(ctx)
    rows = [
        row("Gross Sales", amount=t.gross_sales),
        row("Deductions/Exemptions", amount=t.deductions_exemptions, tooltip="deductions", emphasis=e),
        row("Sales Subject to State + County Tax", amount=t.state_taxable_sales,
            tax=t.state_tax, emphasis=e, tooltip="taxed"),
        row("Sales Subject to City Tax", amount=t.local_taxable_sales, tax=t.local_tax,
            emphasis=e, tooltip="taxed"),
    ]
    if not ctx.expected:
        return _tpl(ctx, "arizona", rows, [], footer(
            ctx, total_label="Total State + County + Local Tax Collected",
            due_label="Minimum sales tax due", credit_lines=[excess_line(ctx)]))

    # Expected tab: two excess lines above the total, then the state accounting
    # credit lines (bold, with tooltips) between the total and payments — the
    # reference's Arizona layout. Excess is split across state+county vs city in
    # proportion to the tax each actually collected (not a fixed guess).
    excess = ctx.excess_tax or 0.0
    denom = (t.state_tax or 0.0) + (t.local_tax or 0.0)
    sc_excess = round(excess * (t.state_tax / denom), 2) if denom else 0.0
    city_excess = round(excess - sc_excess, 2)
    pre_total = [
        credit("State + County Excess Tax Collected", sc_excess, negative=False),
        credit("City Excess Tax Collected", city_excess, negative=False),
    ]
    post_total = [
        credit("State Accounting Credit", ctx.col("accounting_credit"), bold=True,
               tooltip="Arizona's accounting credit for filing and paying transaction "
                       "privilege tax electronically and on time."),
        credit("State Excess Accounting Credit", ctx.col("excess_accounting_credit"), bold=True,
               tooltip="The portion of the accounting credit that exceeds the state's cap."),
    ]
    return _tpl(ctx, "arizona", rows, [], footer(
        ctx, total_label="Total Expected State + County + Local Tax Due",
        due_label="Expected sales tax due",
        pre_total_lines=pre_total, post_total_lines=post_total, credit_lines=[]))


# --------------------------------------------------------------------------- #
# Virginia — State + Regional + Local subtotals
# --------------------------------------------------------------------------- #
def virginia(ctx: RecipeCtx) -> Template:
    t, e = ctx.table, _emp(ctx)
    rows = [
        row("Gross Sales", amount=t.gross_sales),
        row("Deductions/Exemptions", amount=t.deductions_exemptions, tooltip="deductions", emphasis=e),
        row("Sales Subject to State Tax", amount=t.state_taxable_sales, tax=t.state_tax,
            emphasis=e, tooltip="state_tax"),
    ]
    # Expected tab inserts the Dealer Discount (italic credit) and the Net State
    # Taxes subtotal between State Tax and the State+Regional subtotal.
    total_regional = t.state_tax
    if ctx.expected:
        dealer = ctx.col("dealer_discount") or 0.0
        net_state = round(t.state_tax - dealer, 2)
        rows.append(row("Dealer Discount", tax=dealer, subtotal=True, credit=True,
                        tooltip="dealer_discount", emphasis=e))
        rows.append(row("Net State Taxes", tax=net_state, subtotal=True, emphasis=e))
        total_regional = net_state
    rows.append(row("Total State + Regional Tax", tax=total_regional, subtotal=True, emphasis=e))
    rows.append(row("Sales Subject to Local Tax", amount=t.local_taxable_sales, tax=t.local_tax,
                    emphasis=e, section_ref="local"))
    cols = [
        TableColumn(key="code", label="", align="left", is_code=True),
        TableColumn(key="name", label="", align="left"),
        TableColumn(key="total_sales", label="Total Sales"),
        TableColumn(key="deductions", label="Exempt Sales & Deductions", is_deduction=True),
        TableColumn(key="taxed", label="Expected Taxable Sales" if ctx.expected else "Taxed Sales"),
    ]
    local = juris_section(ctx, section_id="local")
    local.columns = cols  # narrower VA column set
    return _tpl(ctx, "virginia", rows, [local], footer(
        ctx, total_label="Total State + Regional + Local Tax",
        due_label="Minimum sales tax due" if not ctx.expected else "Expected sales tax due",
        credit_lines=[]))


# --------------------------------------------------------------------------- #
# Wisconsin — County / City / Baseball Stadium sections
# --------------------------------------------------------------------------- #
def wisconsin(ctx: RecipeCtx) -> Template:
    t, e = ctx.table, _emp(ctx)
    rows = [
        row("Gross Sales", amount=t.gross_sales),
        row("Deductions/Exemptions", amount=t.deductions_exemptions, tooltip="deductions", emphasis=e),
        row("Marketplace Sales", amount=t.marketplace_sales, tooltip="__marketplace__"),
        row("Sales Subject to State Tax", amount=t.state_taxable_sales, tax=t.state_tax,
            emphasis=e, tooltip="state_tax"),
        row("Sales Subject to County Tax", tax=None, emphasis=e, section_ref="county", tooltip="taxed"),
        row("Sales Subject to City Tax", tax=None, emphasis=e, section_ref="city"),
        row("Sales Subject to Baseball Stadium Tax", amount=0.0, tax=0.0, emphasis=e,
            section_ref="stadium", tooltip="taxed"),
    ]

    def wi_cols(first: str, last: str) -> list[TableColumn]:
        return [
            TableColumn(key="name", label=first, align="left"),
            TableColumn(key="total_sales", label="Total Sales"),
            TableColumn(key="taxed", label="Taxable Sales" if ctx.expected else "Taxed Sales"),
            TableColumn(key="tax", label=last),
        ]
    county = TemplateSection(id="county", title=None,
                             columns=wi_cols("County", "County Tax Due" if ctx.expected else "County Tax Collected"),
                             groups=build_grouped(ctx, "county", wi_cols("County", "x")) or [TableGroup(rows=[])])
    city = TemplateSection(id="city", title=None,
                           columns=wi_cols("City", "City Tax Due" if ctx.expected else "City Tax Collected"),
                           groups=build_grouped(ctx, "city", wi_cols("City", "x")) or [TableGroup(rows=[])])
    stadium = TemplateSection(id="stadium", title=None,
                              columns=wi_cols("County", "Local Tax Due" if ctx.expected else "Local Tax Collected"),
                              groups=[TableGroup(rows=[])])
    return _tpl(ctx, "wisconsin", rows, [county, city, stadium], footer(
        ctx, total_label="Total Sales Tax" if not ctx.expected else "Expected Total Sales Tax",
        due_label="Minimum sales tax due" if not ctx.expected else "Expected sales tax due",
        credit_lines=[credit("Expected Discount", ctx.col("seller_discount")), excess_line(ctx)]),
        footer_spacer=True)


# --------------------------------------------------------------------------- #
# Utah — General + Grocery sections, each with its own jurisdiction table
# --------------------------------------------------------------------------- #
def utah(ctx: RecipeCtx) -> Template:
    t, e = ctx.table, _emp(ctx)
    rows = [
        row("Gross Sales", amount=t.gross_sales),
        row("Marketplace Sales", amount=t.marketplace_sales, tooltip="__marketplace__"),
        row("Deductions/Exemptions", amount=t.deductions_exemptions, tooltip="deductions", emphasis=e),
        row("General Sales Subject to State + Local Tax", amount=t.state_taxable_sales,
            tax=t.state_tax, emphasis=e, section_ref="general", tooltip="taxed"),
        row("Grocery Food Sales Subject to State + Local Tax",
            amount=ctx.col("grocery_taxable_sales") or 0.0, tax=ctx.col("grocery_tax") or 0.0,
            emphasis=e, section_ref="grocery", tooltip="taxed"),
    ]
    cols = [
        TableColumn(key="code", label="", align="left", is_code=True),
        TableColumn(key="name", label="", align="left"),
        TableColumn(key="total_sales", label="Total Sales"),
        TableColumn(key="deductions", label="Deductions/Exemptions", is_deduction=True),
        TableColumn(key="taxed", label="Expected Taxable Sales" if ctx.expected else "Taxed Sales"),
        TableColumn(key="tax", label="Expected Tax Due" if ctx.expected else "Tax Collected"),
    ]
    general = TemplateSection(id="general", title=None, columns=cols,
                              groups=build_grouped(ctx, "general", cols) or [TableGroup(rows=[])])
    grocery = TemplateSection(id="grocery", title=None, columns=cols,
                              groups=build_grouped(ctx, "grocery", cols) or [TableGroup(rows=[])])
    # Expected tab: an Excess Tax Collected line above the total, the seller /
    # grocery discounts and a second Excess Tax Collected below payments.
    if ctx.expected:
        excess = ctx.excess_tax or 0.0
        pre_total = [credit("Excess Tax Collected", excess, negative=False)]
        credits = [
            credit("Expected Seller Discount", ctx.col("seller_discount")),
            credit("Expected Grocery Discount", ctx.col("grocery_discount")),
            credit("Excess Tax Collected", excess, negative=False),
        ]
    else:
        pre_total = []
        credits = [excess_line(ctx)]
    return _tpl(ctx, "utah", rows, [general, grocery], footer(
        ctx, total_label="State + Local Taxes",
        due_label="Minimum sales tax due" if not ctx.expected else "Expected sales tax due",
        pre_total_lines=pre_total, credit_lines=credits))


# --------------------------------------------------------------------------- #
# Alabama — General/Grocery state rates + State-admin/Self-admin jurisdictions
# --------------------------------------------------------------------------- #
def _admin_totals(ctx: RecipeCtx, section_id: str) -> tuple[float, float]:
    """Sum a section's Taxed Sales and Tax columns for its anchor-row amounts."""
    taxed = tax = 0.0
    for r in section_rows_for(ctx, section_id):
        vals = r.values_json or {}
        taxed += float(vals.get("taxed") or 0.0)
        tax += float(vals.get("tax") or 0.0)
    return round(taxed, 2), round(tax, 2)


def alabama(ctx: RecipeCtx) -> Template:
    t, e = ctx.table, _emp(ctx)
    # Section anchor-row amounts are the sum of each section's jurisdiction rows
    # (Taxed Sales / Tax), matching the reference's collapsed-row totals.
    sa_taxed, sa_tax = _admin_totals(ctx, "state_admin")
    self_taxed, self_tax = _admin_totals(ctx, "self_admin")
    ded_breakdown = [
        LabeledAmount(label=b.label, amount=b.amount)
        for b in (t.deductions_breakdown or [])
    ]
    rows = [
        row("Gross Sales - General", amount=t.gross_sales),
        row("Marketplace Sales", amount=t.marketplace_sales, tooltip="__marketplace_line2__"),
        row("Deductions/Exemptions", amount=t.deductions_exemptions, tooltip="deductions",
            emphasis=e, breakdown=ded_breakdown),
        row("Total Deductions/Exemptions", amount=t.deductions_exemptions, emphasis=e,
            subtotal=True, tooltip="al_total_deductions"),
        row("Sales Subject to General State Tax", amount=t.state_taxable_sales,
            tax=t.state_tax, emphasis=e),
        row("Sales Subject to Grocery State Tax", amount=ctx.col("grocery_taxable_sales") or 0.0,
            tax=ctx.col("grocery_tax") or 0.0, emphasis=e),
        row("State-Administered Cities and Counties", amount=sa_taxed, tax=sa_tax, emphasis=e,
            tooltip="al_state_admin", section_ref="state_admin"),
        row("Self-Administered Cities and Counties", amount=self_taxed, tax=self_tax, emphasis=e,
            tooltip="al_self_admin", section_ref="self_admin"),
    ]
    # Single merged identity column ("[9137] BIRMINGHAM") on the left, matching
    # the reference — NOT a separate code + name pair (that floats the name into
    # the middle). ``is_code`` puts the chip inline with the label.
    # Widths sum to 100%. The leading three (name+total+deductions = 37+15+15 =
    # 67%) match the summary table's label column, so "Taxed Sales" (17%) lands
    # under the summary's amount column and "Tax Collected" (16%) under its tax
    # column — the reference aligns these right edges. Deductions gets 15% so its
    # long header wraps cleanly instead of colliding with the next column.
    cols = [
        TableColumn(key="name", label="", align="left", is_code=True, width="37%"),
        TableColumn(key="total_sales", label="Total Sales", width="15%"),
        TableColumn(key="deductions", label="Deductions/Exemptions", is_deduction=True, width="15%"),
        TableColumn(key="taxed", label="Expected Taxable Sales" if ctx.expected else "Taxed Sales",
                    tooltip="taxed_excise", width="17%"),
        TableColumn(key="tax", label="Expected Tax Due" if ctx.expected else "Tax Collected",
                    width="16%"),
    ]
    state_admin = TemplateSection(id="state_admin", title=None, columns=cols,
                                  groups=build_grouped(ctx, "state_admin", cols) or [TableGroup(rows=[])])
    self_admin = TemplateSection(id="self_admin", title=None, columns=cols,
                                 groups=build_grouped(ctx, "self_admin", cols) or [TableGroup(rows=[])])
    # "Total Local Taxes" subtotal under the last (self-admin) section — the sum
    # of both sections' local tax, matching the reference footer line.
    self_admin.footer_lines = [
        SectionFooterLine(label="Total Local Taxes", amount=round(sa_tax + self_tax, 2), bold=True)
    ]
    return _tpl(ctx, "alabama", rows, [state_admin, self_admin], footer(
        ctx, total_label="State + Local Taxes",
        due_label="Minimum sales tax due" if not ctx.expected else "Expected sales tax due",
        credit_lines=[excess_line(ctx)]))


# --------------------------------------------------------------------------- #
# South Carolina — "Schedule for Local Taxes" wide matrix
# --------------------------------------------------------------------------- #
def south_carolina(ctx: RecipeCtx) -> Template:
    t, e = ctx.table, _emp(ctx)
    rows = [
        row("Gross Sales", amount=t.gross_sales),
        row("Marketplace Sales", amount=t.marketplace_sales, tooltip="sc_marketplace"),
        row("Deductions/Exemptions", amount=t.deductions_exemptions, tooltip="sc_deductions",
            emphasis=e),
        row("Sales Subject to State Tax", amount=t.state_taxable_sales, tax=t.state_tax,
            tooltip="sc_state_tax", emphasis=e),
        row("All Sales / Deliveries onto Catawba Reservation", amount=0.0, emphasis=e),
        # No caret here: the reference puts the collapse toggle on the blue
        # "Schedule for Local Taxes" header below, not on this row.
        row("Sales Subject to Local Tax", amount=t.local_taxable_sales, tax=t.local_tax,
            emphasis=e),
    ]
    pfx = "Expected " if ctx.expected else ""
    matrix_keys = [
        ("name", "County:Municipality", "left"),
        ("state_only", f"{pfx}State Tax Only", "right"),
        ("capital", f"{pfx}Capital Project", "right"),
        ("catawba", f"{pfx}Catawba Tribal", "right"),
        ("local_option", f"{pfx}Local Option", "right"),
        ("school", f"{pfx}School District", "right"),
        ("tourism", f"{pfx}Tourism", "right"),
        ("transport", f"{pfx}Transportation", "right"),
        ("green_space", f"{pfx}County Green Space", "right"),
    ]
    # Fixed widths so all 9 columns fit and the long "Expected …" headers wrap
    # to 2-3 lines (matching the reference) instead of overflowing.
    cols = [
        TableColumn(
            key=k, label=lbl, align=a,  # type: ignore[arg-type]
            width="16%" if k == "name" else "10.5%",
        )
        for k, lbl, a in matrix_keys
    ]
    groups = build_grouped(ctx, "schedule", cols) or [TableGroup(rows=[])]
    _append_matrix_subtotal(groups, cols)
    schedule = TemplateSection(
        id="schedule", title="Schedule for Local Taxes", columns=cols, groups=groups,
        collapsible=True, tooltip_title="Local Tax Schedule",
        tooltip="Local tax breakdown of taxable amounts for filing, see state form ST-389.",
    )
    credits = [credit("Collection Allowance for Timely Filing", ctx.col("collection_allowance"))]
    return _tpl(
        ctx, "south_carolina", rows, [schedule],
        footer(
            ctx, total_label="State + Local Taxes",
            due_label="Minimum sales tax due" if not ctx.expected else "Expected sales tax due",
            credit_lines=credits, credits_first=True, highlight_payments=True),
        summary_col_widths=["50%", "32%", "18%"],
        cluster_footer=True,
    )


def _append_matrix_subtotal(groups: list[TableGroup], cols: list[TableColumn]) -> None:
    """Append a bold subtotal row summing each numeric column of the schedule
    matrix (empty columns sum to 0.0 -> render "$0.00", matching the reference)."""
    all_rows = [r for g in groups for r in g.rows]
    if not all_rows:
        return
    totals: dict[str, float] = {c.key: 0.0 for c in cols if c.align == "right"}
    for r in all_rows:
        for cell in r.cells:
            if cell.col in totals and cell.value is not None:
                totals[cell.col] += cell.value
    cells = [
        TableCell(col=c.key, text="") if c.key == "name"
        else TableCell(col=c.key, value=round(totals.get(c.key, 0.0), 2))
        for c in cols
    ]
    groups[-1].rows.append(TableRow(cells=cells, is_total=True))


# --------------------------------------------------------------------------- #
# Alaska — Remote Seller's Tax, local-only, use-tax language, integer $0
# --------------------------------------------------------------------------- #
def alaska(ctx: RecipeCtx) -> Template:
    t, e = ctx.table, _emp(ctx)
    intfmt = ctx.expected  # expected tab uses integer formatting on zeros
    rows = [
        row("Exclusions", amount=ctx.col("exclusions") or 0.0, tooltip="ak_exclusions",
            integer_format=intfmt),
        row("Gross Sales", amount=t.gross_sales, integer_format=intfmt),
        row("Deductions/Exemptions", amount=t.deductions_exemptions, tooltip="deductions",
            emphasis=e, integer_format=intfmt),
        row("Sales Subject to State Tax", amount=t.state_taxable_sales, tax=t.state_tax,
            tooltip="ak_state_tax", emphasis=e, integer_format=intfmt),
        row("Sales Subject to Remote Seller’s Tax", amount=t.local_taxable_sales,
            tax=t.local_tax, tooltip="ak_remote_seller", emphasis=e, integer_format=intfmt),
    ]
    foot = footer(
        ctx, total_label="Local Taxes",
        due_label="Minimum sales and use tax due" if not ctx.expected else "Expected sales and use tax due",
        credit_lines=[excess_line(ctx)])
    foot.payments_label = "Sales and use tax payments made"
    # AK has no section tables, so it doesn't need the section-aligning 50/25/25.
    # Narrower value columns cluster the amount/tax values on the right, and the
    # clustered footer keeps "label: value" together at the right edge — both
    # match the reference (amount value ends ~82% across, tax at the edge).
    return _tpl(
        ctx, "alaska", rows, [], foot,
        summary_col_widths=["50%", "32%", "18%"],
        cluster_footer=True,
    )


# --------------------------------------------------------------------------- #
# Illinois — combined + Net Tax Due + Exclusions
# --------------------------------------------------------------------------- #
def illinois(ctx: RecipeCtx) -> Template:
    t, e = ctx.table, _emp(ctx)
    rows = [
        row("Exclusions", amount=ctx.col("exclusions") or 0.0),
        row("Gross Sales", amount=t.gross_sales),
        row("Deductions/Exemptions", amount=t.deductions_exemptions, tooltip="deductions", emphasis=e),
        row("Sales Subject to State + Local Tax", amount=t.state_taxable_sales,
            tax=t.total_tax, emphasis=e, section_ref="local" if t.jurisdictions else None),
    ]
    sections = [juris_section(ctx)] if t.jurisdictions else []
    credits = [credit("Expected Retailer's Discount", ctx.col("credit_amount")), excess_line(ctx)]
    return _tpl(ctx, "illinois", rows, sections, footer(
        ctx, total_label="Net Tax Due",
        due_label="Minimum sales tax due" if not ctx.expected else "Expected sales tax due",
        credit_lines=credits))


# --------------------------------------------------------------------------- #
# North Carolina — state + 2% food rate + wide per-county rate schedule
# --------------------------------------------------------------------------- #
def north_carolina(ctx: RecipeCtx) -> Template:
    t, e = ctx.table, _emp(ctx)
    food_taxable = ctx.col("grocery_taxable_sales") or 0.0
    food_tax = ctx.col("grocery_tax") or 0.0
    rows = [
        row("Gross Sales", amount=t.gross_sales),
        row("Marketplace Sales", amount=t.marketplace_sales, tooltip="__marketplace_nc__"),
        row("Deductions/Exemptions", amount=t.deductions_exemptions, tooltip="deductions", emphasis=e),
        row("Sales Subject to State Tax", amount=t.state_taxable_sales, tax=t.state_tax,
            tooltip="taxed", emphasis=e),
        row("Sales Subject to 2% Food Rate", amount=food_taxable, tax=food_tax,
            tooltip="nc_food_rate", emphasis=e),
        row("Sales Subject to Local Tax", amount=t.local_taxable_sales, tax=t.local_tax,
            emphasis=e, section_ref="local"),
    ]
    taxed_general = "Expected Taxable Sales (General)" if ctx.expected else "Taxed Sales (General)"
    taxed_food = "Expected Taxable Sales (Food)" if ctx.expected else "Taxed Sales (Food)"
    cols = [
        TableColumn(key="name", label="", align="left", is_code=True),
        TableColumn(key="total_sales", label="Total Sales"),
        TableColumn(key="taxed_general", label=taxed_general),
        TableColumn(key="taxed_food", label=taxed_food),
        TableColumn(key="food_tax", label="Food 2% Tax"),
        TableColumn(key="county_2_tax", label="County 2% Tax"),
        TableColumn(key="county_225_tax", label="County 2.25% Tax"),
        TableColumn(key="transit_tax", label="Transit 0.5% Tax"),
    ]
    groups = build_grouped(ctx, "local", cols) or [TableGroup(rows=[])]

    def _sum(key: str) -> float:
        return round(
            sum((r.values_json or {}).get(key, 0) or 0 for r in section_rows_for(ctx, "local")),
            2,
        )
    # Column-aligned totals row: the first three columns carry a "Label: $amount"
    # caption; the tax columns show a bare per-column sum. Matches the reference's
    # bold totals row spanning the schedule.
    money = lambda v: f"${v:,.2f}"  # noqa: E731
    total_row = TableRow(
        is_total=True,
        cells=[
            TableCell(col="name", text=f"Total Sales: {money(_sum('total_sales'))}"),
            TableCell(col="total_sales", text=""),
            TableCell(col="taxed_general", text=f"{taxed_general}: {money(_sum('taxed_general'))}"),
            TableCell(col="taxed_food", text=f"{taxed_food}: {money(_sum('taxed_food'))}"),
            TableCell(col="food_tax", value=_sum("food_tax")),
            TableCell(col="county_2_tax", value=_sum("county_2_tax")),
            TableCell(col="county_225_tax", value=_sum("county_225_tax")),
            TableCell(col="transit_tax", value=_sum("transit_tax")),
        ],
    )
    if groups and groups[0].rows:
        groups[0].rows.append(total_row)
    local = TemplateSection(id="local", title=None, columns=cols, groups=groups)

    # Section subtotal lines. NC lays these out centred (label + amount grouped
    # in the middle), unlike the default right-pinned subtotal used elsewhere.
    # On the expected tab the reference prefixes each with "Expected".
    pfx = "Expected " if ctx.expected else ""
    local.footer_lines = [
        SectionFooterLine(label=f"{pfx}Sales Subject to 2% Food Rate", amount=food_taxable, centered=True),
        SectionFooterLine(label=f"{pfx}Sales Subject to 2.25% County Rate", amount=_sum("taxed_225"), centered=True),
        SectionFooterLine(label=f"{pfx}Sales Subject to 2% County Rate", amount=_sum("taxed_county_2"), centered=True),
        SectionFooterLine(label=f"{pfx}Sales Subject to 0.5% Transit Rate", amount=t.local_taxable_sales, centered=True),
    ]
    return _tpl(ctx, "north_carolina", rows, [local], footer(
        ctx, total_label="State + Local Taxes",
        due_label="Minimum sales tax due" if not ctx.expected else "Expected sales tax due",
        credit_lines=[excess_line(ctx)]))


# --------------------------------------------------------------------------- #
# Registration
# --------------------------------------------------------------------------- #
def register(registry: dict[str, Recipe]) -> None:
    registry.update({
        "CA": california, "NY": new_york, "HI": hawaii, "WA": washington,
        "CO": colorado, "FL": florida, "LA": louisiana, "AZ": arizona,
        "VA": virginia, "WI": wisconsin, "UT": utah, "AL": alabama,
        "SC": south_carolina, "AK": alaska, "IL": illinois,
        "NC": north_carolina,
    })


def _generic_grouped(
    ctx: RecipeCtx, section_id: str, title: Optional[str],
    keys: list[tuple], expected: bool,
) -> Optional[TemplateSection]:
    """A titled section anchored to a summary row, drawn from stored section rows.

    The first (name) column shows the jurisdiction code chip; rate columns and
    deduction columns are flagged by key so they format correctly.
    """
    cols = [
        TableColumn(
            key=k, label=(lbl or ""), align=a,
            is_code=(k in ("name", "label")),
            is_rate=(k == "rate"),
            is_deduction=(k == "deductions"),
        )
        for k, lbl, a in keys
    ]
    groups = build_grouped(ctx, section_id, cols)
    if not groups:
        return None
    return TemplateSection(id=section_id, title=title, columns=cols, groups=groups)
