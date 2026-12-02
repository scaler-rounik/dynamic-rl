"""Per-state template seed extras: the numeric splits and section rows that the
18 report templates need but the CSV aggregation doesn't directly provide.

``template_extras`` returns, for one (state, view) summary:
  - a dict of scalar column values to set on the ``StateSummary`` row, and
  - a list of ``StateSummarySectionRow`` payloads (dicts) to insert.

Numbers are derived from the already-computed bucket (gross / taxable / tax /
local_total) so they stay internally consistent with the dashboard totals, with
realistic per-state splits chosen to match the live audit captures. Families not
listed here need no extras (generic / combined / state-only fall through).
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

CENTS = Decimal("0.01")


def _q(v: Decimal) -> Decimal:
    return v.quantize(CENTS, rounding=ROUND_HALF_UP)


# Per-state single expected credit line (label + fraction of tax) for the ~30
# param-driven states whose only expected extra is one named discount.
CREDIT_LABELS = {
    "TX": "Expected Timely Filing Discount", "OH": "Expected Timely Filing Discount",
    "GA": "Expected Vendor's Compensation", "KY": "Expected Vendor's Compensation",
    "PA": "Expected Less Timely Filing Vendor Discount",
    "MS": "Expected Discount for Timely Reporting",
    "MO": "Expected Timely Payment Allowance", "IN": "Expected Collection Allowance",
    "SD": "Expected Collection Allowance", "NV": "Expected Collection Allowance for Timely Filing",
    "NE": "Expected Sales Tax Collection Fee", "ND": "Expected Compensation Discount",
    "MI": "Expected Allowable Discount", "MD": "Expected Timely Discount",
    "IL": "Expected Retailer's Discount", "WY": "Expected Vendor's Compensation",
    "ME": "Expected Collection Allowance",
}
_CREDIT_RATE = Decimal("0.005")  # ~0.5% of tax, matches audit magnitudes


def template_extras(
    state: str, view: str, gross: Decimal, taxable: Decimal,
    total_tax: Decimal, local_total: Decimal, state_tax: Decimal,
) -> tuple[dict, list[dict]]:
    """Return (scalar column overrides, section-row payloads) for one summary."""
    expected = view == "expected"
    cols: dict = {}
    rows: list[dict] = []

    # Generic single expected credit line.
    if expected and state in CREDIT_LABELS:
        cols["credit_label"] = CREDIT_LABELS[state]
        cols["credit_amount"] = _q(total_tax * _CREDIT_RATE)

    grocery_taxable = _q(taxable * Decimal("0.35"))
    grocery_tax = _q(local_total * Decimal("0.3"))

    if state == "HI":
        cols["wholesaling_sales"] = _q(taxable * Decimal("0.2"))
        cols["wholesaling_tax"] = _q(total_tax * Decimal("0.05"))
        cols["retailing_sales"] = _q(taxable * Decimal("0.8"))
        cols["retailing_tax"] = _q(total_tax * Decimal("0.95"))

    elif state == "CA":
        cols["county_tax"] = _q(total_tax * Decimal("0.1"))
        cols["district_tax"] = _q(total_tax * Decimal("0.15"))
        cols["district_taxable_sales"] = _q(taxable * Decimal("0.9"))
        # Schedule A groups district-tax areas under a bold COUNTY header, with
        # each district row carrying its jurisdiction code after the name
        # (matching app.taxjar.com/summary/CA, e.g. "SAN FRANCISCO COUNTY [940]").
        districts = [
            ("LOS ANGELES COUNTY", "LOS ANGELES COUNTY DISTRICT TAX SP", "0594", Decimal("0.55")),
            ("LOS ANGELES COUNTY", "LOS ANGELES CO LOCAL TAX SL", "0660", Decimal("0.45")),
        ]
        dt = _q(total_tax * Decimal("0.15"))
        dbase = _q(taxable * Decimal("0.9"))
        for i, (county, nm, code, share) in enumerate(districts):
            rows.append(_srow("schedule_a", i, nm,
                              {"taxed": _q(dbase * share), "tax": _q(dt * share)},
                              code=code, group=county))

    elif state == "NY":
        cols["vendor_collection_credit"] = _q(Decimal("200")) if expected else None
        # Schedule H chip = "<2-letter county> <code>" (matches the reference,
        # e.g. "NE X8024", "AL H0175", "ER H1445").
        h_rows = [
            ("NEW YORK CITY", "NE X8024", Decimal("0.000"), Decimal("0.45")),
            ("ALBANY COUNTY", "AL H0175", Decimal("0.040"), Decimal("0.35")),
            ("ERIE COUNTY", "ER H1445", Decimal("0.0475"), Decimal("0.20")),
        ]
        for i, (nm, code, rate, share) in enumerate(h_rows):
            base = _q(taxable * Decimal("0.3") * share)
            # Tax is derived from the row's own rate so it never contradicts the
            # displayed rate (the NYC 0.000% row correctly yields $0). Rate goes
            # through the dedicated rate= kwarg (Numeric(6,4)).
            rows.append(_srow("schedule_h", i, nm,
                              {"taxed": base, "tax": _q(base * rate)},
                              code=code, rate=rate))

    elif state == "WA" and expected:
        cols["bo_retailing_sales"] = _q(taxable * Decimal("0.8"))
        cols["bo_retailing_tax"] = _q(taxable * Decimal("0.8") * Decimal("0.00471"))
        cols["bo_wholesaling_sales"] = _q(taxable * Decimal("0.2"))
        cols["bo_wholesaling_tax"] = _q(taxable * Decimal("0.2") * Decimal("0.00484"))
        cols["bo_services_sales"] = Decimal("0")
        cols["bo_services_tax"] = Decimal("0")
        cols["bo_credit"] = Decimal("0")
        cols["bo_total"] = _q(cols["bo_retailing_tax"] + cols["bo_wholesaling_tax"])

    elif state == "CO":
        cols["service_fee"] = _q(total_tax * Decimal("0.0333"))
        vals = {"total_sales": gross, "deductions": Decimal("0"),
                "taxed": taxable, "tax": local_total}
        if expected:
            vals.update({"excess": Decimal("0"), "service_fee": cols["service_fee"],
                         "total_due": local_total})
        rows.append(_srow("state_admin", 0, "AURORA-ARAPAHOE", vals, code="10-0001"))
        rows.append(_srow("home_rule", 0, "AURORA",
                          {"total_sales": gross, "deductions": Decimal("0"),
                           "taxed": taxable, "tax": Decimal("0")}, code="10-0001"))

    elif state == "FL":
        cols["exclusions"] = _q(gross * Decimal("0.05"))
        if expected:
            cols["collection_allowance"] = _q(total_tax * Decimal("0.025"))
        no_surtax = "Counties with no surtax (including yours)"
        with_surtax = "Counties with 1.00% surtax"
        # Partition taxable sales across the counties. No-surtax counties collect
        # $0 surtax; the 1.00%-surtax county collects the full discretionary
        # surtax. The Florida recipe aggregates these rows for its detail lines,
        # so identical totals with a different county mix yield a different split.
        rows.append(_srow("surtax", 0, "MIAMI-DADE",
                          {"total_sales": _q(gross * Decimal("0.45")),
                           "taxed": _q(taxable * Decimal("0.50")), "surtax": Decimal("0")},
                          group=no_surtax))
        rows.append(_srow("surtax", 1, "ORANGE",
                          {"total_sales": _q(gross * Decimal("0.25")),
                           "taxed": _q(taxable * Decimal("0.15")), "surtax": Decimal("0")},
                          group=no_surtax))
        rows.append(_srow("surtax", 2, "BROWARD",
                          {"total_sales": _q(gross * Decimal("0.30")),
                           "taxed": _q(taxable * Decimal("0.35")), "surtax": local_total},
                          group=with_surtax))

    elif state == "LA":
        # Parish-wide schedule columns mirror the reference: gross, deductions,
        # prescription-drug sales (we have none → 0), all-other, adjusted, tax.
        vals = {"gross": gross, "deductions": _q(gross - taxable),
                "prescription": Decimal("0"), "all_other": taxable, "adjusted": taxable,
                "gross_tax": total_tax, "tax": total_tax}
        rows.append(_srow("parish", 0, "ORLEANS PARISH - A: PARISHWIDE", vals, code="3600",
                          group="ORLEANS PARISH"))

    elif state == "AZ":
        # Arizona renders only the summary lines + footer (no county/city
        # breakdown tables), so no section rows are seeded.
        cols["exclusions"] = None
        if expected:
            cols["accounting_credit"] = Decimal("0")
            cols["excess_accounting_credit"] = Decimal("0")

    elif state == "VA":
        if expected:
            cols["dealer_discount"] = _q(total_tax * Decimal("0.012"))
        rows.append(_srow("local", 0, "RICHMOND CITY",
                          {"total_sales": gross, "deductions": _q(gross - taxable),
                           "taxed": taxable}, code="51760"))

    elif state == "WI":
        rows.append(_srow("county", 0, "MILWAUKEE COUNTY",
                          {"total_sales": taxable, "taxed": taxable,
                           "tax": _q(local_total * Decimal("0.4"))}, code="40"))
        rows.append(_srow("city", 0, "MILWAUKEE",
                          {"total_sales": taxable, "taxed": taxable,
                           "tax": _q(local_total * Decimal("0.6"))}, code="53000"))
        if expected:
            cols["seller_discount"] = Decimal("0")

    elif state == "UT":
        cols["grocery_taxable_sales"] = grocery_taxable
        cols["grocery_tax"] = grocery_tax
        if expected:
            cols["seller_discount"] = _q(total_tax * Decimal("0.0131"))
            cols["grocery_discount"] = _q(grocery_tax * Decimal("0.005"))
        rows.append(_srow("general", 0, "SALT LAKE CITY",
                          {"total_sales": taxable, "deductions": Decimal("0"),
                           "taxed": _q(taxable - grocery_taxable),
                           "tax": _q(total_tax - grocery_tax)}, code="18122"))
        rows.append(_srow("grocery", 0, "SALT LAKE CITY",
                          {"total_sales": grocery_taxable, "deductions": Decimal("0"),
                           "taxed": grocery_taxable, "tax": grocery_tax}, code="18122"))

    elif state == "AL":
        cols["grocery_taxable_sales"] = grocery_taxable
        cols["grocery_tax"] = grocery_tax
        # Alabama splits local tax across State-Administered and Self-Administered
        # cities/counties (matching the reference). Each jurisdiction row shows a
        # per-row deduction ($ blue link) and its taxed base; the section total
        # sums the taxed sales / tax. Codes: cities start 9, counties start 7.
        per_ded = _q(taxable * Decimal("0.033"))  # per-row Deductions/Exemptions
        per_taxed = _q(taxable - per_ded)

        # State-Administered cities & counties (state collects on their behalf).
        state_admin = [
            ("DECATUR", "9051", Decimal("0.18")),
            ("MORGAN COUNTY", "7017", Decimal("0.07")),
            ("DOTHAN", "9179", Decimal("0.15")),
            ("HOUSTON COUNTY", "7069", Decimal("0.06")),
        ]
        # Self-Administered cities & counties (file directly; TaxJar lists each).
        self_admin = [
            ("BIRMINGHAM", "9137", Decimal("0.162")),
            ("HUNTSVILLE", "9145", Decimal("0.180")),
            ("JEFFERSON COUNTY", "7037", Decimal("0.040")),
            ("MADISON COUNTY", "7745", Decimal("0.014")),
            ("MOBILE", "9149", Decimal("0.194")),
            ("MOBILE COUNTY", "7749", Decimal("0.008")),
            ("MONTGOMERY", "9454", Decimal("0.144")),
            ("MONTGOMERY COUNTY", "7051", Decimal("0.058")),
            ("TUSCALOOSA", "9163", Decimal("0.126")),
            ("TUSCALOOSA COUNTY", "7763", Decimal("0.076")),
        ]

        def _admin_rows(section: str, items: list, pool: Decimal) -> None:
            allocated = Decimal("0")
            for i, (name, code, share) in enumerate(items):
                tax = (pool - allocated if i == len(items) - 1
                       else _q(pool * share))
                allocated += tax
                rows.append(_srow(
                    section, i, name,
                    {"total_sales": per_taxed + per_ded, "deductions": per_ded,
                     "taxed": per_taxed, "tax": tax},
                    code=code,
                ))

        # Split the local pool: ~35% state-administered, ~65% self-administered.
        state_pool = _q(local_total * Decimal("0.35"))
        self_pool = _q(local_total - state_pool)
        _admin_rows("state_admin", state_admin, state_pool)
        _admin_rows("self_admin", self_admin, self_pool)

    elif state == "SC":
        if expected:
            cols["collection_allowance"] = _q(total_tax * Decimal("0.03"))
        rows.append(_srow("schedule", 0, "RICHLAND:COLUMBIA",
                          {"state_only": None, "capital": None, "catawba": None,
                           "local_option": taxable, "school": None, "tourism": None,
                           "transport": taxable, "green_space": None}))

    elif state in ("AK", "IL", "RI"):
        cols["exclusions"] = _q(gross * Decimal("0.04"))

    elif state in ("MS", "ME", "MD"):
        # Multi-rate reduced-rate line.
        cols["grocery_taxable_sales"] = grocery_taxable
        cols["grocery_tax"] = grocery_tax

    elif state == "NC":
        # 2% food-rate line (reduced-rate reuse of the grocery columns).
        food_taxable = _q(taxable * Decimal("0.05"))
        cols["grocery_taxable_sales"] = food_taxable
        cols["grocery_tax"] = _q(food_taxable * Decimal("0.02"))
        # Per-county wide schedule. Each county carries general/food taxable,
        # and its share of the food-2% / county-2% / county-2.25% / transit-0.5%
        # taxes. "taxed_county_2" / "taxed_225" back the subtotal lines.
        general = _q(taxable - food_taxable)
        counties = [
            ("DURHAM COUNTY", "32", Decimal("0.10"), False),
            ("MECKLENBURG COUNTY", "60", Decimal("0.35"), False),
            ("WAKE COUNTY", "92", Decimal("0.55"), True),
        ]
        for i, (nm, code, share, has_food) in enumerate(counties):
            gen = _q(general * share)
            food = food_taxable if has_food else Decimal("0")
            f_tax = _q(food * Decimal("0.02"))
            c2 = _q(gen * Decimal("0.02")) if has_food else Decimal("0")
            # Counties without the 2% food-county rate fall under the 2.25% county
            # rate; their general taxable backs the "2.25% County Rate" subtotal.
            c225_taxable = gen if not has_food else Decimal("0")
            transit = _q(gen * Decimal("0.005"))
            rows.append(_srow("local", i, nm, {
                "total_sales": _q(gen + food),
                "taxed_general": gen if share != Decimal("0.10") else None,
                "taxed_food": food if has_food else None,
                "food_tax": f_tax if has_food else None,
                "county_2_tax": c2 if has_food else None,
                "county_225_tax": None,
                "transit_tax": transit if has_food else None,
                # Backing values for the section subtotal lines.
                "taxed_county_2": gen if has_food else Decimal("0"),
                "taxed_225": c225_taxable,
            }, code=code))

    return cols, rows


def _srow(
    section_id: str, order: int, label: str, values: dict,
    *, code: str | None = None, rate: Decimal | None = None,
    group: str | None = None, is_total: bool = False,
) -> dict:
    """Build a StateSummarySectionRow payload; values quantized to cents."""
    vj = {
        k: (float(_q(v)) if isinstance(v, Decimal) else v)
        for k, v in values.items()
    }
    return {
        "section_id": section_id,
        "group_title": group,
        "sort_order": order,
        "is_total": is_total,
        "label": label,
        "code": code,
        "rate": rate,
        "values_json": vj,
    }
