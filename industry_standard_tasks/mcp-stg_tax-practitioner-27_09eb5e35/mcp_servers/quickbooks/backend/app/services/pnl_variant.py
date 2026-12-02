"""Multi-column Profit and Loss variants.

Comparison, "% of total income" and the year-to-date comparison are the ordinary
Profit and Loss over more than one column. Each column is a full run of the
canonical `services/profit_and_loss.compute_sections`, so every variant agrees
with the Profit and Loss report line for line; the account tree is taken from a
single run over the union of the windows so a row present in only one column
still appears.
"""

from datetime import datetime

from sqlalchemy.orm import Session

from app.schemas.report import PnlAccountNode, PnlSection
from app.services.pnl_columns import TOTAL_KEY
from app.services.profit_and_loss import compute_sections

ColumnMap = dict[str, float]

#: A column key paired with the (from, to) window it covers.
Window = tuple[str, str]

PERIOD_KEY = "period"
PRIOR_KEY = "prior"
CHANGE_KEY = "change"
PCT_CHANGE_KEY = "pct_change"
YTD_KEY = "ytd"
PCT_INCOME_KEY = "pct_income"

#: Sections in the order the report renders them.
SECTION_NAMES = (
    "Income",
    "Cost of Goods Sold",
    "Expenses",
    "Other Income",
    "Other Expenses",
)


def shift_year(iso_date: str, years: int) -> str:
    """`iso_date` moved by whole years; Feb 29 falls back to Feb 28."""
    try:
        parsed = datetime.strptime(iso_date, "%Y-%m-%d")
    except ValueError:
        return iso_date
    try:
        return parsed.replace(year=parsed.year + years).strftime("%Y-%m-%d")
    except ValueError:
        return parsed.replace(year=parsed.year + years, day=28).strftime("%Y-%m-%d")


def year_start(iso_date: str) -> str:
    try:
        return datetime.strptime(iso_date, "%Y-%m-%d").strftime("%Y-01-01")
    except ValueError:
        return iso_date


def _flatten(section: PnlSection) -> dict[int, tuple[float, float]]:
    """Account id -> (posted directly, subtree total) for one column."""
    out: dict[int, tuple[float, float]] = {}

    def walk(node: PnlAccountNode) -> None:
        out[node.id] = (
            node.amounts.get(TOTAL_KEY, 0.0),
            node.totals.get(TOTAL_KEY, 0.0),
        )
        for child in node.children:
            walk(child)

    for row in section.rows:
        walk(row)
    return out


def _overlay(
    node: PnlAccountNode,
    per_column: dict[str, dict[int, tuple[float, float]]],
) -> PnlAccountNode:
    keys = list(per_column)
    amounts = {k: per_column[k].get(node.id, (0.0, 0.0))[0] for k in keys}
    totals = {k: per_column[k].get(node.id, (0.0, 0.0))[1] for k in keys}
    return node.model_copy(
        update={
            "amounts": amounts,
            "totals": totals,
            "children": [_overlay(child, per_column) for child in node.children],
        }
    )


def _prune(node: PnlAccountNode) -> PnlAccountNode | None:
    """Drop branches with no activity in any column, as the P&L report does.

    The tree comes from a run over the union of the windows, so an account can
    survive there while contributing nothing to the columns actually shown.
    """
    children = [kept for kept in (_prune(c) for c in node.children) if kept]
    if not children and all(value == 0 for value in node.totals.values()):
        return None
    return node.model_copy(update={"children": children})


def build_sections(
    db: Session,
    company_id: int,
    accounting_method: str,
    columns: list[tuple[str, Window]],
) -> dict[str, PnlSection]:
    """Compute every P&L section over `columns`, one full run per column."""
    union_from = min(window[0] for _, window in columns)
    union_to = max(window[1] for _, window in columns)
    base, _ = compute_sections(
        db, company_id, union_from, union_to, accounting_method, "Total"
    )

    flat: dict[str, dict[str, dict[int, tuple[float, float]]]] = {
        name: {} for name in base
    }
    section_totals: dict[str, ColumnMap] = {name: {} for name in base}
    for key, (start, end) in columns:
        run, _ = compute_sections(db, company_id, start, end, accounting_method, "Total")
        for name, section in run.items():
            flat[name][key] = _flatten(section)
            section_totals[name][key] = section.totals.get(TOTAL_KEY, 0.0)

    out: dict[str, PnlSection] = {}
    for name, section in base.items():
        overlaid = (_overlay(row, flat[name]) for row in section.rows)
        rows = [kept for kept in (_prune(row) for row in overlaid) if kept]
        out[name] = section.model_copy(
            update={"rows": rows, "totals": section_totals[name]}
        )
    return out


def _maps(sections: dict[str, PnlSection], summaries: list[ColumnMap]) -> list[ColumnMap]:
    """Every amount map in the report, so a derived column can be added to all."""
    out: list[ColumnMap] = list(summaries)

    def walk(node: PnlAccountNode) -> None:
        out.append(node.amounts)
        out.append(node.totals)
        for child in node.children:
            walk(child)

    for section in sections.values():
        out.append(section.totals)
        for row in section.rows:
            walk(row)
    return out


def add_change_columns(
    sections: dict[str, PnlSection], summaries: list[ColumnMap]
) -> None:
    """Add $ and % change off the period and prior-year columns, in place."""
    for amounts in _maps(sections, summaries):
        current = amounts.get(PERIOD_KEY, 0.0)
        prior = amounts.get(PRIOR_KEY, 0.0)
        amounts[CHANGE_KEY] = round(current - prior, 2)
        # A percentage off a zero base is undefined; QBO leaves the cell blank.
        if prior:
            amounts[PCT_CHANGE_KEY] = round((current - prior) / abs(prior) * 100, 2)


def add_percent_of_income(
    sections: dict[str, PnlSection], summaries: list[ColumnMap]
) -> None:
    """Add each line's share of total income, in place."""
    total_income = sections["Income"].totals.get(PERIOD_KEY, 0.0)
    if not total_income:
        return
    for amounts in _maps(sections, summaries):
        amounts[PCT_INCOME_KEY] = round(
            amounts.get(PERIOD_KEY, 0.0) / abs(total_income) * 100, 2
        )


def combine(left: ColumnMap, right: ColumnMap, keys: list[str], sign: int) -> ColumnMap:
    """`left + sign * right`, restricted to `keys`."""
    return {k: round(left.get(k, 0.0) + sign * right.get(k, 0.0), 2) for k in keys}
