"""Business Tax API — overview figures and the filing-entity selection (FR-084)."""

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy.orm import Session

from app import clock
from app.api.deps import DbSession
from app.models.business_tax import BusinessTaxSettings
from app.schemas.business_tax import (
    BusinessEntityOption,
    BusinessEntityOptionList,
    BusinessTaxOverview,
    BusinessTaxSettingsResponse,
    BusinessTaxSettingsUpdate,
    BusinessTaxYearList,
    TaxableProfit,
    TaxDeadline,
    TaxSummaryResponse,
)
from app.services.tax_summary import build_tax_summary

router = APIRouter(prefix="/business-tax", tags=["business-tax"])

DEFAULT_COMPANY_ID = 1

#: Transaction types that make up taxable income / deductible expense. Mirrors
#: the dashboard's profit-and-loss buckets so both screens agree.
INCOME_TYPES = ["Invoice", "Sales Receipt", "Payment", "Credit Memo", "Refund Receipt"]
EXPENSE_TYPES = [
    "Expense",
    "Bill",
    "Check",
    "Cash Expense",
    "Credit Card Expense",
    "Vendor Credit",
    "Bill Payment",
]

#: Entity list and copy exactly as the reference presents it, in order.
ENTITY_TYPES: list[dict[str, object]] = [
    {
        "value": "sole_proprietor",
        "label": "Sole proprietor or single-member LLC",
        "description": "Reporting business profit on personal tax return with form 1040 schedule C",
        "enabled": True,
    },
    {
        "value": "partnership",
        "label": "Partnership or multi-member LLC",
        "description": "Filing with form 1065",
        "enabled": True,
    },
    {
        "value": "s_corp",
        "label": "Small business corporation (S Corp)",
        "description": "Filing with form 1120S",
        "enabled": True,
    },
    {
        "value": "c_corp",
        "label": "Future offering - Corporation (C Corp)",
        "description": "Filing with form 1120",
        "enabled": False,
    },
    {
        "value": "nonprofit",
        "label": "Future offering - Nonprofit organization",
        "description": "Filing with form 990",
        "enabled": False,
    },
    {
        "value": "not_sure",
        "label": "Not sure",
        "description": "",
        "enabled": True,
    },
]

_BY_VALUE = {e["value"]: e for e in ENTITY_TYPES}
_SELECTABLE = {v for v, e in _BY_VALUE.items() if e["enabled"]}

#: Annual return form and due date (month, day) per entity.
_ANNUAL_RETURN: dict[str, tuple[str, int, int]] = {
    "sole_proprietor": ("1040 Schedule C", 4, 15),
    "partnership": ("1065", 3, 15),
    "s_corp": ("1120S", 3, 15),
    "c_corp": ("1120", 4, 15),
}

#: The Tax summary year picker offers the current year plus six prior ones.
TAX_YEAR_WINDOW = 7

#: Estimated-tax instalment due dates, for entities that pay them.
_ESTIMATED_DUE = [(4, 15), (6, 15), (9, 15), (1, 15)]


def _label_for(value: str | None) -> str | None:
    if not value:
        return None
    entry = _BY_VALUE.get(value)
    return str(entry["label"]) if entry else None


def _settings(db: Session) -> BusinessTaxSettings:
    """The company's settings row, created on first access."""
    row = (
        db.query(BusinessTaxSettings)
        .filter(BusinessTaxSettings.company_id == DEFAULT_COMPANY_ID)
        .first()
    )
    if not row:
        row = BusinessTaxSettings(company_id=DEFAULT_COMPANY_ID, business_entity=None)
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def _taxable_profit(db: Session, tax_year: int) -> TaxableProfit:
    """Income less deductions, taken from the same source as the Tax summary
    so the overview card and that screen can never disagree."""
    summary = build_tax_summary(db, DEFAULT_COMPANY_ID, tax_year)
    income = summary["income"]["total"]  # type: ignore[index]
    deductions = summary["deductions"]["total"]  # type: ignore[index]
    return TaxableProfit(
        income=income,
        deductions=deductions,
        taxable_profit=summary["taxable_profit"],  # type: ignore[arg-type]
    )


def _deadlines(entity: str | None, tax_year: int) -> list[TaxDeadline]:
    """Federal deadlines for the entity. Empty until an entity is chosen."""
    if not entity or entity not in _ANNUAL_RETURN:
        return []

    form, month, day = _ANNUAL_RETURN[entity]
    out = [
        TaxDeadline(
            due_date=f"{tax_year + 1:04d}-{month:02d}-{day:02d}",
            label=f"{tax_year} federal income tax return",
            form=form,
            description=f"File form {form} for tax year {tax_year}.",
        )
    ]

    # Sole proprietors and pass-through owners pay quarterly estimates; the
    # January instalment falls in the following calendar year.
    if entity == "sole_proprietor":
        for idx, (m, d) in enumerate(_ESTIMATED_DUE, start=1):
            year = tax_year + 1 if m == 1 else tax_year
            out.append(
                TaxDeadline(
                    due_date=f"{year:04d}-{m:02d}-{d:02d}",
                    label=f"Q{idx} estimated tax payment",
                    form="1040-ES",
                    description=f"Quarterly estimated tax for {tax_year}.",
                )
            )

    return sorted(out, key=lambda x: x.due_date)


@router.get("/entity-types", response_model=BusinessEntityOptionList)
def list_entity_types() -> BusinessEntityOptionList:
    """Options for the "Select what best describes your business entity" list."""
    return BusinessEntityOptionList(
        options=[BusinessEntityOption(**e) for e in ENTITY_TYPES]  # type: ignore[arg-type]
    )


@router.get("/settings", response_model=BusinessTaxSettingsResponse)
def get_settings(db: Session = DbSession) -> BusinessTaxSettingsResponse:
    """The company's chosen filing entity."""
    row = _settings(db)
    return BusinessTaxSettingsResponse(
        business_entity=row.business_entity,
        business_entity_label=_label_for(row.business_entity),
    )


@router.put("/settings", response_model=BusinessTaxSettingsResponse)
def update_settings(
    body: BusinessTaxSettingsUpdate, db: Session = DbSession
) -> BusinessTaxSettingsResponse:
    """Store the chosen filing entity. Pass null to clear it."""
    if body.business_entity is not None and body.business_entity not in _SELECTABLE:
        raise HTTPException(
            status_code=400,
            detail=f"'{body.business_entity}' is not a selectable business entity",
        )
    row = _settings(db)
    row.business_entity = body.business_entity
    db.commit()
    db.refresh(row)
    return BusinessTaxSettingsResponse(
        business_entity=row.business_entity,
        business_entity_label=_label_for(row.business_entity),
    )


@router.get("/overview", response_model=BusinessTaxOverview)
def get_overview(
    tax_year: int | None = Query(default=None),
    db: Session = DbSession,
) -> BusinessTaxOverview:
    """Everything the Business Tax overview cards render."""
    year = tax_year if tax_year is not None else clock.now().year
    row = _settings(db)
    entity = row.business_entity

    deadlines = _deadlines(entity, year)
    today = clock.today().isoformat()
    upcoming = [d for d in deadlines if d.due_date >= today]

    # "not_sure" is a valid selection but carries no filing schedule, so the
    # cards keep prompting for a concrete business type.
    needs_entity = entity is None or entity == "not_sure"

    return BusinessTaxOverview(
        tax_year=year,
        business_entity=entity,
        business_entity_label=_label_for(entity),
        needs_entity=needs_entity,
        taxable_profit=_taxable_profit(db, year),
        deadlines=deadlines,
        next_deadline=upcoming[0] if upcoming else None,
    )


@router.get("/tax-summary", response_model=TaxSummaryResponse)
def get_tax_summary(
    tax_year: int | None = Query(default=None),
    db: Session = DbSession,
) -> TaxSummaryResponse:
    """Figures for both Tax summary tabs, derived from the company's books."""
    year = tax_year if tax_year is not None else clock.now().year
    return TaxSummaryResponse.model_validate(
        build_tax_summary(db, DEFAULT_COMPANY_ID, year)
    )


@router.get("/tax-years", response_model=BusinessTaxYearList)
def list_tax_years() -> BusinessTaxYearList:
    """Years offered by the Tax summary picker: this year and the six before it."""
    current = clock.now().year
    return BusinessTaxYearList(
        tax_years=[current - offset for offset in range(TAX_YEAR_WINDOW)]
    )
