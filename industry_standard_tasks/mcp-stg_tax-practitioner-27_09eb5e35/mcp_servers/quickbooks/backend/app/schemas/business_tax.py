"""Pydantic schemas for the Business Tax screens."""

from pydantic import BaseModel


class BusinessEntityOption(BaseModel):
    """A row in the "Select what best describes your business entity" list."""

    value: str
    label: str
    description: str
    #: Reference greys out the "Future offering" rows; they cannot be picked.
    enabled: bool


class BusinessEntityOptionList(BaseModel):
    options: list[BusinessEntityOption]


class BusinessTaxSettingsResponse(BaseModel):
    business_entity: str | None
    #: Resolved label for the stored value, so the UI need not re-map it.
    business_entity_label: str | None


class BusinessTaxSettingsUpdate(BaseModel):
    business_entity: str | None


class TaxableProfit(BaseModel):
    income: float
    deductions: float
    taxable_profit: float


class TaxDeadline(BaseModel):
    due_date: str
    label: str
    form: str | None
    description: str


class BusinessTaxOverview(BaseModel):
    tax_year: int
    business_entity: str | None
    business_entity_label: str | None
    #: Drives the "Select your business type" prompts on every card.
    needs_entity: bool
    taxable_profit: TaxableProfit
    deadlines: list[TaxDeadline]
    #: Next deadline, for the "Stay ahead of your upcoming deadlines" card.
    next_deadline: TaxDeadline | None


class MoneySplit(BaseModel):
    total: float
    reviewed: float
    to_review: float


class DeductionSplit(MoneySplit):
    vehicle: float
    home_office: float


class ScheduleCRow(BaseModel):
    label: str
    spending: float
    deduction: float


class TransactionDeductions(BaseModel):
    total: float
    rows: list[ScheduleCRow]
    spending_subtotal: float
    deduction_subtotal: float
    #: Drives the "Claim N new deductions" button.
    unreviewed_count: int


class DetailRow(BaseModel):
    """CATEGORY / SPENDING / DEDUCTION row. `deduction` is None where the
    reference prints "-" because the figure depends on the tax profile."""

    label: str
    spending: float
    deduction: float | None = None


class StandardMileage(BaseModel):
    vehicle_label: str
    miles: float
    rate: float
    mileage_deduction: float
    parking_and_tolls: float
    subtotal: float


class ActualVehicleExpenses(BaseModel):
    rows: list[DetailRow]
    spending_subtotal: float
    deduction_subtotal: float


class VehicleDeduction(BaseModel):
    spending: float
    deduction: float
    standard: StandardMileage
    actual: ActualVehicleExpenses


class SimplifiedHomeOffice(BaseModel):
    square_feet: float
    rate: float
    subtotal: float


class RegularHomeOffice(BaseModel):
    rows: list[DetailRow]
    actual_subtotal: float
    standard_subtotal: float


class HomeOfficeDeduction(BaseModel):
    deduction: float
    simplified: SimplifiedHomeOffice
    regular: RegularHomeOffice


class HealthcareDeduction(BaseModel):
    deduction: float
    rows: list[DetailRow]
    spending_subtotal: float
    deduction_subtotal: float


class BusinessAssetRow(BaseModel):
    label: str
    asset_type: str
    cost: float


class BusinessAssets(BaseModel):
    rows: list[BusinessAssetRow]
    subtotal: float


class TaxEstimate(BaseModel):
    business_profit: float
    self_employment_tax: float
    social_security: float
    medicare: float
    income_tax: float
    total_estimated_payment: float
    payments_made: float


class TaxSummaryResponse(BaseModel):
    tax_year: int
    period_label: str
    accounting_method: str
    income: MoneySplit
    deductions: DeductionSplit
    taxable_profit: float
    transaction_deductions: TransactionDeductions
    vehicle: VehicleDeduction
    home_office: HomeOfficeDeduction
    healthcare: HealthcareDeduction
    business_assets: BusinessAssets
    estimate: TaxEstimate


class BusinessTaxYearList(BaseModel):
    tax_years: list[int]
