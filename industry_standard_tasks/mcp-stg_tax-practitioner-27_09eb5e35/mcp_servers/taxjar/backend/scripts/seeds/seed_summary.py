"""Build ALL state_summary + jurisdiction data from the 11 seeded CSV files.

Every $ figure the dashboard tiles, YTD summary, tooltip, and summary report
show is derived here from the CSV aggregation — nothing hardcoded. Account
config (which states, frequency, due dates) lives in seed_dashboard.

- Actual view: gross/marketplace/deductions/taxable/tax straight from the CSVs.
- Expected view: taxable × a per-state statutory rate → realistic variance.
- Jurisdictions: local portion of tax split across the state's CSV cities.
Never modifies the CSV files, csv_import seeder, or transaction table.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

from app.models.nexus import (
    StateSummary,
    StateSummaryJurisdiction,
    StateSummarySectionRow,
)
from scripts.seeds.csv_data import Bucket, load_aggregation
from scripts.seeds.summary_template_data import template_extras

CENTS = Decimal("0.01")
# Share of total tax attributed to LOCAL jurisdictions (rest is state tax).
LOCAL_SHARE = Decimal("0.28")
# Per-state statutory combined rate used for the Expected view. Shared with the
# transactions API so per-transaction variance reconciles with the Expected view.
from app.services.statutory_rates import DEFAULT_RATE, STANDARD_RATE  # noqa: E402

CITY_COUNTY = {
    "Seattle": "KING COUNTY", "Bellevue": "KING COUNTY", "Tacoma": "PIERCE COUNTY",
    "Vancouver": "CLARK COUNTY", "Spokane": "SPOKANE COUNTY",
    "Los Angeles": "LOS ANGELES COUNTY", "San Diego": "SAN DIEGO COUNTY",
    "San Jose": "SANTA CLARA COUNTY", "Fresno": "FRESNO COUNTY",
    "Sacramento": "SACRAMENTO COUNTY",
    "New York": "NEW YORK COUNTY", "Brooklyn": "KINGS COUNTY",
    "Buffalo": "ERIE COUNTY", "Albany": "ALBANY COUNTY", "Rochester": "MONROE COUNTY",
    "Dallas": "DALLAS COUNTY", "Austin": "TRAVIS COUNTY", "Houston": "HARRIS COUNTY",
    "Denver": "DENVER COUNTY", "Aurora": "ARAPAHOE COUNTY", "Boulder": "BOULDER COUNTY",
    "Miami": "MIAMI-DADE COUNTY", "Orlando": "ORANGE COUNTY",
    "Kansas City": "JACKSON COUNTY", "Springfield": "GREENE COUNTY",
    "St. Louis": "ST LOUIS COUNTY", "Columbia": "BOONE COUNTY",
    "Wichita": "SEDGWICK COUNTY", "Topeka": "SHAWNEE COUNTY",
    "Overland Park": "JOHNSON COUNTY", "Olathe": "JOHNSON COUNTY",
    "Atlanta": "FULTON COUNTY", "Savannah": "CHATHAM COUNTY", "Augusta": "RICHMOND COUNTY",
    "Columbus": "FRANKLIN COUNTY", "Cleveland": "CUYAHOGA COUNTY", "Cincinnati": "HAMILTON COUNTY",
    "Cheyenne": "LARAMIE COUNTY", "Casper": "NATRONA COUNTY", "Laramie": "ALBANY COUNTY",
    "Chicago": "COOK COUNTY",
    "Albuquerque": "BERNALILLO COUNTY", "Santa Fe": "SANTA FE COUNTY", "Las Cruces": "DONA ANA COUNTY",
    "Detroit": "WAYNE COUNTY", "Grand Rapids": "KENT COUNTY", "Lansing": "INGHAM COUNTY",
    "Boston": "SUFFOLK COUNTY", "Worcester": "WORCESTER COUNTY",
    "San Juan": "SAN JUAN", "Bayamon": "BAYAMON", "Ponce": "PONCE",
    "Louisville": "JEFFERSON COUNTY", "Lexington": "FAYETTE COUNTY", "Bowling Green": "WARREN COUNTY",
    "Indianapolis": "MARION COUNTY", "Fort Wayne": "ALLEN COUNTY", "Evansville": "VANDERBURGH COUNTY",
    "Hartford": "HARTFORD COUNTY", "New Haven": "NEW HAVEN COUNTY", "Stamford": "FAIRFIELD COUNTY",
    "Newark": "ESSEX COUNTY", "Jersey City": "HUDSON COUNTY", "Trenton": "MERCER COUNTY",
    "Providence": "PROVIDENCE COUNTY", "Warwick": "KENT COUNTY", "Cranston": "PROVIDENCE COUNTY",
    "Las Vegas": "CLARK COUNTY", "Reno": "WASHOE COUNTY", "Henderson": "CLARK COUNTY",
    "Jackson": "HINDS COUNTY", "Gulfport": "HARRISON COUNTY", "Biloxi": "HARRISON COUNTY",
    "Portland": "CUMBERLAND COUNTY", "Bangor": "PENOBSCOT COUNTY",
    "Baltimore": "BALTIMORE CITY", "Rockville": "MONTGOMERY COUNTY", "Annapolis": "ANNE ARUNDEL COUNTY",
}


# States that break jurisdictions down by COUNTY (not city), with alpha codes
# and a separate "(FOOD SALES)" row — matching real TaxJar's KS/MO/IL layout.
COUNTY_BREAKDOWN_STATES = {"KS", "MO", "IL"}

# California lists its Schedule B jurisdictions by COUNTY only (no city suffix),
# with short numeric county codes and the chip AFTER the name. These are CA's
# statutory county codes as shown on app.taxjar.com/summary/CA.
CA_COUNTY_CODE = {
    "LOS ANGELES COUNTY": "19",
    "SACRAMENTO COUNTY": "34",
    "SAN DIEGO COUNTY": "37",
    "SAN FRANCISCO COUNTY": "38",
    "SANTA CLARA COUNTY": "43",
    "FRESNO COUNTY": "10",
    "ALAMEDA COUNTY": "01",
    "ORANGE COUNTY": "30",
}

# City names collide across states (Springfield IL vs MO, Aurora IL vs CO), so
# the flat CITY_COUNTY map can resolve to the wrong state's county. For the
# county-breakdown states, resolve via this (state, city) override first.
STATE_CITY_COUNTY = {
    ("IL", "Chicago"): "COOK COUNTY",
    ("IL", "Aurora"): "KANE COUNTY",
    ("IL", "Naperville"): "DUPAGE COUNTY",
    ("IL", "Springfield"): "SANGAMON COUNTY",
}


def _resolve_county(state: str, city: str) -> str:
    return (
        STATE_CITY_COUNTY.get((state, city))
        or CITY_COUNTY.get(city)
        or (city.upper() + " COUNTY")
    )


def _q(value: Decimal) -> Decimal:
    return value.quantize(CENTS, rounding=ROUND_HALF_UP)


def _county_code(county: str, *, food: bool = False) -> str:
    """Alpha jurisdiction code from a county name, mirroring TaxJar's scheme.

    ``SEDGWICK COUNTY`` -> ``SEDCO``; ``SHAWNEE COUNTY`` -> ``SHACO``;
    ``JOHNSON COUNTY`` -> ``JOHCO``. The food-sales variant flips the halves:
    ``SHAWNEE COUNTY (FOOD SALES)`` -> ``COSHA``.
    """
    first = county.split()[0][:3].upper()
    return f"CO{first}" if food else f"{first}CO"


def _county_juris_rows(
    state: str,
    local_total: Decimal,
    cities: dict[str, "Bucket"],
    weight: str,
) -> list[dict]:
    """KS/MO/IL: aggregate cities into counties, alpha codes, food-sales split.

    Each county emits its regular taxable row; any county with food-code
    (40030) sales additionally emits a ``COUNTY (FOOD SALES)`` row. Rows are
    sorted by code so the table reads alphabetically like the reference.
    """
    # Roll the state's cities up into counties. Keep deduction-only counties
    # (taxable == 0 but deductions > 0) — the reference lists them with $0 tax.
    counties: dict[str, Bucket] = {}
    for city, b in cities.items():
        if b.taxable <= 0 and b.deductions <= 0:
            continue
        county = _resolve_county(state, city)
        agg = counties.setdefault(county, Bucket())
        agg.gross += b.gross
        agg.taxable += b.taxable
        agg.deductions += b.deductions
        agg.tax += b.tax
        agg.food_taxable += b.food_taxable
        agg.food_tax += b.food_tax
    if not counties or local_total <= 0:
        return []

    # Distribute the local tax total across counties by the chosen weight.
    items = sorted(counties.items(), key=lambda kv: kv[1].gross, reverse=True)[:5]
    weights = [(b.tax if weight == "tax" else b.taxable) for _c, b in items]
    wsum = sum(weights, Decimal("0")) or Decimal("1")

    rows: list[dict] = []
    allocated = Decimal("0")
    for i, (county, b) in enumerate(items):
        amount = (
            local_total - allocated
            if i == len(items) - 1
            else _q(local_total * (weights[i] / wsum))
        )
        allocated += amount
        # Carve the food portion out of the county so the two rows don't
        # double-count. Food tax is proportional to the food share of taxable.
        food_taxable = _q(b.food_taxable)
        reg_taxable = _q(b.taxable - b.food_taxable)
        # Total Sales excludes marketplace (reference: Total = Taxed + Deductions).
        # Also carve out the food portion, which gets its own row below.
        reg_gross = _q(b.taxable + b.deductions - b.food_taxable)
        food_amount = (
            _q(amount * (b.food_taxable / b.taxable)) if b.taxable > 0 and food_taxable > 0
            else Decimal("0")
        )
        reg_amount = amount - food_amount
        # Regular county row.
        rows.append(
            {
                "code": _county_code(county),
                "name": county,
                "rate": _rate(reg_amount, reg_taxable),
                "total_sales": reg_gross,
                "deductions": _q(b.deductions),
                "taxable": reg_taxable,
                "tax": reg_amount,
            }
        )
        # Separate food-sales row when this county had food-code sales.
        if food_taxable > 0:
            rows.append(
                {
                    "code": _county_code(county, food=True),
                    "name": f"{county} (FOOD SALES)",
                    "rate": _rate(food_amount, food_taxable),
                    "total_sales": food_taxable,
                    "deductions": Decimal("0"),
                    "taxable": food_taxable,
                    "tax": food_amount,
                }
            )
    rows.sort(key=lambda r: r["code"])
    return rows


def _rate(amount: Decimal, taxable: Decimal) -> Decimal:
    rate = (amount / taxable) if taxable > 0 else Decimal("0")
    return rate.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def _ca_county_juris_rows(
    state: str,
    local_total: Decimal,
    cities: dict[str, "Bucket"],
    weight: str,
) -> list[dict]:
    """California Schedule B: roll cities up into COUNTIES (county-only names,
    short numeric county codes), matching app.taxjar.com/summary/CA."""
    counties: dict[str, Bucket] = {}
    for city, b in cities.items():
        if b.taxable <= 0:
            continue
        county = _resolve_county(state, city)
        agg = counties.setdefault(county, Bucket())
        agg.gross += b.gross
        agg.taxable += b.taxable
        agg.deductions += b.deductions
        agg.tax += b.tax
    if not counties or local_total <= 0:
        return []
    items = sorted(counties.items(), key=lambda kv: kv[1].gross, reverse=True)[:5]
    weights = [(b.tax if weight == "tax" else b.taxable) for _c, b in items]
    wsum = sum(weights, Decimal("0")) or Decimal("1")
    rows: list[dict] = []
    allocated = Decimal("0")
    for i, (county, b) in enumerate(items):
        amount = (
            local_total - allocated if i == len(items) - 1
            else _q(local_total * (weights[i] / wsum))
        )
        allocated += amount
        taxable = _q(b.taxable)
        rate = (amount / taxable) if taxable > 0 else Decimal("0")
        rows.append({
            "code": CA_COUNTY_CODE.get(county, f"{(i + 1) * 7:02d}"),
            "name": county,
            "rate": rate.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP),
            "total_sales": _q(b.gross),
            "deductions": _q(b.gross - b.taxable),
            "taxable": taxable,
            "tax": amount,
        })
    return rows


# New York county → (display name, chip code). The chip is a 2-letter county
# abbreviation + a jurisdiction number, matching app.taxjar.com/summary/NY.
NY_COUNTY = {
    "ALBANY COUNTY": ("ALBANY COUNTY", "AL 0181"),
    "ERIE COUNTY": ("ERIE COUNTY", "ER 1451"),
    "MONROE COUNTY": ("MONROE COUNTY", "MO 2611"),
    "NEW YORK COUNTY": ("NEW YORK CITY", "NE 8081"),
    "KINGS COUNTY": ("KINGS COUNTY", "KI 2481"),
}


def _ny_county_juris_rows(
    state: str,
    local_total: Decimal,
    cities: dict[str, "Bucket"],
    weight: str,
) -> list[dict]:
    """New York Schedule B (main local table): county-only names with a
    "<2-letter> <code>" chip, matching app.taxjar.com/summary/NY."""
    counties: dict[str, Bucket] = {}
    for city, b in cities.items():
        if b.taxable <= 0:
            continue
        county = _resolve_county(state, city)
        agg = counties.setdefault(county, Bucket())
        agg.gross += b.gross
        agg.taxable += b.taxable
        agg.deductions += b.deductions
        agg.tax += b.tax
    if not counties or local_total <= 0:
        return []
    items = sorted(counties.items(), key=lambda kv: kv[1].gross, reverse=True)[:5]
    weights = [(b.tax if weight == "tax" else b.taxable) for _c, b in items]
    wsum = sum(weights, Decimal("0")) or Decimal("1")
    rows: list[dict] = []
    allocated = Decimal("0")
    for i, (county, b) in enumerate(items):
        amount = (
            local_total - allocated if i == len(items) - 1
            else _q(local_total * (weights[i] / wsum))
        )
        allocated += amount
        taxable = _q(b.taxable)
        rate = (amount / taxable) if taxable > 0 else Decimal("0")
        name, code = NY_COUNTY.get(county, (county, f"{(i + 1) * 137:04d}"))
        rows.append({
            "code": code,
            "name": name,
            "rate": rate.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP),
            "total_sales": _q(b.gross),
            "deductions": _q(b.gross - b.taxable),
            "taxable": taxable,
            "tax": amount,
        })
    return rows


def _juris_rows(
    state: str,
    local_total: Decimal,
    cities: dict[str, Bucket],
    weight: str,
) -> list[dict]:
    """Split local_total across a state's cities, weighted by tax or taxable."""
    # KS/MO/IL (Combined template) break down by county with alpha codes and a
    # separate "(FOOD SALES)" row — matching the reference.
    if state in COUNTY_BREAKDOWN_STATES:
        return _county_juris_rows(state, local_total, cities, weight)
    # California: county-only names with short numeric county codes.
    if state == "CA":
        return _ca_county_juris_rows(state, local_total, cities, weight)
    # New York: county-only names with a "<2-letter> <code>" chip.
    if state == "NY":
        return _ny_county_juris_rows(state, local_total, cities, weight)
    items = [(c, b) for c, b in cities.items() if b.taxable > 0]
    items.sort(key=lambda kv: kv[1].gross, reverse=True)
    items = items[:5]
    if not items or local_total <= 0:
        return []
    weights = [(b.tax if weight == "tax" else b.taxable) for _c, b in items]
    wsum = sum(weights, Decimal("0")) or Decimal("1")
    offset = (ord(state[0]) * 7 + ord(state[1])) % 900
    rows: list[dict] = []
    allocated = Decimal("0")
    for i, (city, bucket) in enumerate(items):
        amount = (
            local_total - allocated
            if i == len(items) - 1
            else _q(local_total * (weights[i] / wsum))
        )
        allocated += amount
        taxable = _q(bucket.taxable)
        rate = (amount / taxable) if taxable > 0 else Decimal("0")
        rate = rate.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        rows.append(
            {
                "code": f"{100 + offset + i * 13:04d}",
                "name": f"{CITY_COUNTY.get(city, city.upper() + ' COUNTY')} : {city.upper()}",
                "rate": rate,
                "total_sales": _q(bucket.gross),
                "deductions": _q(bucket.gross - bucket.taxable),
                "taxable": taxable,
                "tax": amount,
            }
        )
    return rows


def _summary_row(
    state: str,
    period: str,
    view: str,
    bucket: Bucket,
    total_tax: Decimal,
    *,
    ship_deduction: Decimal = Decimal("0"),
    taxable_override: Optional[Decimal] = None,
) -> StateSummary:
    # Deductions breakdown (category -> $) for the tooltip, ordered by amount.
    # Shipping was folded into bucket.taxable at aggregation time; for no-ship-tax
    # states move it into deductions so the tooltip breakdown reconciles with the
    # header total and sales_subject_to_state_tax isn't inflated by untaxed shipping.
    cats = dict(bucket.dedux_by_cat)
    taxable = bucket.taxable
    deductions = bucket.deductions
    if ship_deduction > 0:
        cats["Shipping"] = ship_deduction
        taxable -= ship_deduction
        deductions += ship_deduction
    # The EXPECTED view's "Sales Subject to Tax" base is TaxJar's estimate:
    # gross − marketplace (exemptions NOT considered — exempt items are included),
    # which differs from the ACTUAL view's collected-basis `taxable`. Callers pass
    # it via `taxable_override`; the Expected tab then shows $0 deductions.
    if taxable_override is not None:
        taxable = taxable_override
        deductions = Decimal("0")
        breakdown: list[dict[str, float]] = []
    else:
        breakdown = [
            {"label": label, "amount": float(_q(amt))}
            for label, amt in sorted(cats.items(), key=lambda kv: -kv[1])
            if amt > 0
        ]
    return StateSummary(
        state=state,
        period=period,
        view=view,
        gross_sales=_q(bucket.gross),
        marketplace_sales=_q(bucket.marketplace),
        deductions_exemptions=_q(deductions),
        sales_subject_to_state_tax=_q(taxable),
        sales_subject_to_local_tax=_q(taxable),
        state_local_total=_q(total_tax),
        payments_made=Decimal("0"),
        min_or_expected_due=_q(total_tax),
        deductions_breakdown=breakdown,
    )


def seed_summary(db) -> None:
    """Rebuild state_summary + jurisdictions entirely from the CSV aggregation."""
    print("  → Seeding Summary data (derived from CSVs: state_summary + jurisdictions)...")

    db.query(StateSummarySectionRow).delete()
    db.query(StateSummaryJurisdiction).delete()
    db.query(StateSummary).delete()
    db.flush()

    # States that DON'T tax shipping — their shipping is a deduction line item.
    from app.models.nexus import NexusState

    no_ship_tax = {
        s for (s,) in db.query(NexusState.state).filter(NexusState.shipping_taxable.is_(False))
    }

    agg = load_aggregation()
    summaries = 0
    juris = 0
    secs = 0
    for (state, period), bucket in agg.by_state_period.items():
        cities = agg.cities.get((state, period), {})
        std = STANDARD_RATE.get(state, DEFAULT_RATE)
        ship_ded = bucket.shipping_total if state in no_ship_tax else Decimal("0")

        # Actual view — tax as collected in the CSVs.
        actual_total = bucket.tax
        actual = _summary_row(state, period, "actual", bucket, actual_total, ship_deduction=ship_ded)
        db.add(actual)
        db.flush()
        summaries += 1
        actual_local = _q(actual_total * LOCAL_SHARE)
        for r in _juris_rows(state, actual_local, cities, weight="tax"):
            db.add(_juris_model(actual.id, r))
            juris += 1
        secs += _apply_extras(db, actual, "actual", bucket, actual_total, actual_local)

        # Expected view — TaxJar's estimate: base × statutory rate. The base is
        # gross − marketplace, with exemptions NOT considered (exempt items are
        # INCLUDED — matching the reference, whose Expected tab shows $0
        # deductions). Non-taxable shipping is still excluded so no-ship-tax
        # states don't overstate (ship_ded is 0 for states that DO tax shipping).
        expected_base = bucket.gross - bucket.marketplace - ship_ded
        expected_total = expected_base * std
        expected = _summary_row(
            state, period, "expected", bucket, expected_total,
            ship_deduction=ship_ded, taxable_override=expected_base,
        )
        db.add(expected)
        db.flush()
        summaries += 1
        expected_local = _q(expected_total * LOCAL_SHARE)
        for r in _juris_rows(state, expected_local, cities, weight="taxable"):
            db.add(_juris_model(expected.id, r))
            juris += 1
        secs += _apply_extras(
            db, expected, "expected", bucket, expected_total, expected_local,
            taxable_base=expected_base,
        )

    db.flush()
    print(
        f"    ✓ Summary data seeded ({summaries} state_summary rows, "
        f"{juris} jurisdiction rows, {secs} section rows)"
    )


def _apply_extras(
    db, summary: StateSummary, view: str, bucket: Bucket,
    total_tax: Decimal, local_total: Decimal,
    *, taxable_base: Optional[Decimal] = None,
) -> int:
    """Set per-template split columns on the summary + insert its section rows.

    Returns the number of section rows inserted. ``state_tax`` = total − local.
    ``taxable_base`` overrides the taxable figure fed to the template splits so
    the Expected view's section rows use its Sales-Subject-to-Tax base
    (``expected_base``) instead of the collected-basis ``bucket.taxable``,
    keeping template rows consistent with the Expected summary header.
    """
    state_tax = _q(total_tax - local_total)
    taxable = _q(taxable_base if taxable_base is not None else bucket.taxable)
    cols, rows = template_extras(
        summary.state, view, _q(bucket.gross), taxable,
        _q(total_tax), local_total, state_tax,
    )
    for name, value in cols.items():
        setattr(summary, name, value)
    n = 0
    for r in rows:
        db.add(
            StateSummarySectionRow(
                state_summary_id=summary.id,
                section_id=r["section_id"],
                group_title=r["group_title"],
                sort_order=r["sort_order"],
                is_total=r["is_total"],
                label=r["label"],
                code=r["code"],
                rate=r["rate"],
                values_json=r["values_json"],
            )
        )
        n += 1
    return n


def _juris_model(summary_id: int, r: dict) -> StateSummaryJurisdiction:
    return StateSummaryJurisdiction(
        state_summary_id=summary_id,
        jurisdiction_code=r["code"],
        jurisdiction_name=r["name"],
        total_sales=r["total_sales"],
        deductions=r["deductions"],
        tax_rate=r["rate"],
        taxable_sales=r["taxable"],
        tax_amount=r["tax"],
    )
