"""Customer API routes."""

from datetime import date, timedelta

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.account import Account
from app.models.company import Company
from app.models.customer import Customer
from app.models.invoice import Invoice, InvoiceLine
from app.models.estimate import Estimate
from app.models.reminder import Reminder
from app.models.transaction import Transaction, TransactionLine
from app.api.invoices import _compute_next_invoice_number, _sync_transaction
from app.clock import today as clock_today
from app.services.invoice_status import invoice_not_due_filter, invoice_overdue_filter
from app.schemas.customer import (
    CustomerCreate,
    CustomerList,
    CustomerResponse,
    CustomerUpdate,
)


class SendReminderRequest(BaseModel):
    email: str
    subject: str
    message: str


class SendReminderResponse(BaseModel):
    success: bool


class CustomerMoneyBarSummary(BaseModel):
    estimates_total: float
    estimates_count: int
    unbilled_income: float
    overdue_invoices_total: float
    overdue_invoices_count: int
    open_invoices_total: float
    open_invoices_count: int
    recently_paid_total: float
    recently_paid_count: int


class OverdueInvoiceItem(BaseModel):
    id: int
    customer_name: str | None
    customer_id: int | None
    due_date: str
    balance_due: float


class OpenEstimateItem(BaseModel):
    id: int
    customer_name: str | None
    customer_id: int | None
    estimate_date: str
    total: float


class HubOverviewResponse(BaseModel):
    overdue_invoices: list[OverdueInvoiceItem]
    overdue_total: float
    open_estimates: list[OpenEstimateItem]
    open_estimates_total: float
    open_estimates_count: int


router = APIRouter(prefix="/customers", tags=["customers"])

DEFAULT_COMPANY_ID = 1


def _get_company(db: Session) -> Company:
    company = db.query(Company).filter(Company.id == DEFAULT_COMPANY_ID).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    return company


@router.get("", response_model=CustomerList)
def list_customers(
    is_active: bool | None = None,
    search: str | None = None,
    filter_type: str | None = None,
    db: Session = DbSession,
) -> CustomerList:
    """List all customers."""
    query = db.query(Customer).filter(Customer.company_id == DEFAULT_COMPANY_ID)

    if is_active is not None:
        query = query.filter(Customer.is_active == is_active)

    if search:
        pattern = f"%{search}%"
        query = query.filter(
            Customer.display_name.ilike(pattern)
            | Customer.company_name.ilike(pattern)
        )

    if filter_type == "estimates":
        query = query.filter(
            db.query(Estimate).filter(Estimate.customer_id == Customer.id).exists()
        )
    elif filter_type == "unbilled_income":
        query = query.filter(Customer.balance > 0)
    elif filter_type == "overdue_invoices":
        query = query.filter(
            db.query(Invoice)
            .filter(Invoice.customer_id == Customer.id, invoice_overdue_filter(clock_today()))
            .exists()
        )
    elif filter_type == "open_invoices":
        query = query.filter(
            db.query(Invoice)
            .filter(
                Invoice.customer_id == Customer.id,
                invoice_not_due_filter(clock_today()),
            )
            .exists()
        )
    elif filter_type == "recently_paid":
        query = query.filter(
            db.query(Invoice)
            .filter(
                Invoice.customer_id == Customer.id,
                Invoice.status.in_(["Paid", "Deposited", "Closed"]),
            )
            .exists()
        )

    customers = query.order_by(Customer.display_name).all()

    # Compute real open balance from non-voided invoices per customer
    customer_ids = [c.id for c in customers]
    if customer_ids:
        invoice_balances = (
            db.query(
                Invoice.customer_id,
                func.sum(Invoice.balance_due),
            )
            .filter(
                Invoice.customer_id.in_(customer_ids),
                Invoice.company_id == DEFAULT_COMPANY_ID,
                Invoice.status != "Voided",
            )
            .group_by(Invoice.customer_id)
            .all()
        )
        balance_map: dict[int, float] = {
            cid: round(total or 0.0, 2) for cid, total in invoice_balances
        }
    else:
        balance_map = {}

    responses: list[CustomerResponse] = []
    for c in customers:
        resp = CustomerResponse.model_validate(c)
        resp.balance = balance_map.get(c.id, 0.0)
        responses.append(resp)

    return CustomerList(customers=responses, total=len(responses))


@router.get("/money-bar-summary", response_model=CustomerMoneyBarSummary)
def get_money_bar_summary(db: Session = DbSession) -> CustomerMoneyBarSummary:
    """Return aggregated totals for the customer money bar."""
    today = clock_today()
    thirty_days_ago = (today - timedelta(days=30)).isoformat()

    # Estimates
    estimates = (
        db.query(Estimate)
        .filter(Estimate.company_id == DEFAULT_COMPANY_ID)
        .all()
    )
    estimates_total = sum(e.total for e in estimates)
    estimates_count = len(estimates)

    # Unbilled income — customers with positive balance
    unbilled_customers = (
        db.query(Customer)
        .filter(Customer.company_id == DEFAULT_COMPANY_ID, Customer.balance > 0)
        .all()
    )
    unbilled_income = sum(c.balance for c in unbilled_customers)

    # Overdue / open invoices: unsettled invoices split by due date, the same
    # classification the invoices list and its money bar use. The stored status
    # string is not a reliable signal ("Open", "Partial", "Opened", "Overdue"...).
    overdue_invoices = (
        db.query(Invoice)
        .filter(
            Invoice.company_id == DEFAULT_COMPANY_ID,
            invoice_overdue_filter(today),
        )
        .all()
    )
    overdue_total = sum(i.balance_due for i in overdue_invoices)
    overdue_count = len(overdue_invoices)

    open_invoices = (
        db.query(Invoice)
        .filter(
            Invoice.company_id == DEFAULT_COMPANY_ID,
            invoice_not_due_filter(today),
        )
        .all()
    )
    open_total = sum(i.balance_due for i in open_invoices)
    open_count = len(open_invoices)

    # Recently paid (last 30 days)
    paid_invoices = (
        db.query(Invoice)
        .filter(
            Invoice.company_id == DEFAULT_COMPANY_ID,
            Invoice.status.in_(["Paid", "Deposited", "Closed"]),
            Invoice.updated_at >= thirty_days_ago,
        )
        .all()
    )
    paid_total = sum(i.total for i in paid_invoices)
    paid_count = len(paid_invoices)

    return CustomerMoneyBarSummary(
        estimates_total=estimates_total,
        estimates_count=estimates_count,
        unbilled_income=unbilled_income,
        overdue_invoices_total=overdue_total,
        overdue_invoices_count=overdue_count,
        open_invoices_total=open_total,
        open_invoices_count=open_count,
        recently_paid_total=paid_total,
        recently_paid_count=paid_count,
    )


@router.get("/hub-overview", response_model=HubOverviewResponse)
def get_hub_overview(db: Session = DbSession) -> HubOverviewResponse:
    """Return data for the Customer Hub overview page."""
    overdue_txns = (
        db.query(Transaction)
        .filter(
            Transaction.company_id == DEFAULT_COMPANY_ID,
            Transaction.txn_type == "Invoice",
            Transaction.status.ilike("Overdue%"),
            Transaction.balance_due > 0,
        )
        .order_by(Transaction.due_date.asc())
        .all()
    )
    overdue_total = sum(t.balance_due for t in overdue_txns)

    open_estimates = (
        db.query(Estimate)
        .filter(
            Estimate.company_id == DEFAULT_COMPANY_ID,
            # Converted (turned into an invoice) and Declined are closed too.
            Estimate.status.notin_(["Accepted", "Closed", "Converted", "Rejected", "Declined", "Expired"]),
        )
        .order_by(Estimate.estimate_date.asc())
        .all()
    )
    open_estimates_total = sum(e.total for e in open_estimates)

    return HubOverviewResponse(
        overdue_invoices=[
            OverdueInvoiceItem(
                id=t.id,
                customer_name=t.payee_name,
                customer_id=t.customer_id,
                due_date=t.due_date or "",
                balance_due=t.balance_due,
            )
            for t in overdue_txns
        ],
        overdue_total=overdue_total,
        open_estimates=[
            OpenEstimateItem(
                id=e.id,
                customer_name=e.customer_name,
                customer_id=e.customer_id,
                estimate_date=e.estimate_date,
                total=e.total,
            )
            for e in open_estimates
        ],
        open_estimates_total=open_estimates_total,
        open_estimates_count=len(open_estimates),
    )


class CustomerSummaryResponse(BaseModel):
    open_balance: float
    overdue_payment: float


@router.get("/{customer_id}/summary", response_model=CustomerSummaryResponse)
def get_customer_summary(
    customer_id: int, db: Session = DbSession
) -> CustomerSummaryResponse:
    """Return open balance and overdue payment total for a single customer."""
    customer = (
        db.query(Customer)
        .filter(
            Customer.id == customer_id, Customer.company_id == DEFAULT_COMPANY_ID
        )
        .first()
    )
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")

    # Open balance: sum of balance_due from all non-voided invoices for this customer
    open_invoices = (
        db.query(Invoice)
        .filter(
            Invoice.customer_id == customer_id,
            Invoice.company_id == DEFAULT_COMPANY_ID,
            Invoice.status != "Voided",
        )
        .all()
    )
    open_balance = sum(i.balance_due for i in open_invoices)

    # Overdue payment: invoices past due date with outstanding balance
    today = date.today()

    def _parse_due_date(d: str) -> date | None:
        """Parse due date string in MM/DD/YYYY or YYYY-MM-DD format."""
        for fmt in ("%m/%d/%Y", "%Y-%m-%d"):
            try:
                return date.fromisoformat(d) if fmt == "%Y-%m-%d" else date(
                    int(d.split("/")[2]), int(d.split("/")[0]), int(d.split("/")[1])
                )
            except (ValueError, IndexError):
                continue
        return None

    overdue_total = sum(
        i.balance_due
        for i in open_invoices
        if i.due_date and i.balance_due > 0 and (
            (parsed := _parse_due_date(i.due_date)) is not None and parsed < today
        )
    )

    return CustomerSummaryResponse(
        open_balance=round(open_balance, 2),
        overdue_payment=round(overdue_total, 2),
    )


@router.get("/{customer_id}", response_model=CustomerResponse)
def get_customer(customer_id: int, db: Session = DbSession) -> CustomerResponse:
    """Get a single customer by ID."""
    customer = (
        db.query(Customer)
        .filter(
            Customer.id == customer_id, Customer.company_id == DEFAULT_COMPANY_ID
        )
        .first()
    )
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    return CustomerResponse.model_validate(customer)


@router.post("", response_model=CustomerResponse, status_code=201)
def create_customer(
    body: CustomerCreate, db: Session = DbSession
) -> CustomerResponse:
    """Create a new customer."""
    _get_company(db)
    data = body.model_dump()
    if data.get("opening_balance") and not data.get("balance"):
        data["balance"] = data["opening_balance"]
    customer = Customer(company_id=DEFAULT_COMPANY_ID, **data)
    db.add(customer)
    db.flush()

    # Auto-create opening balance invoice (mirrors real QuickBooks behaviour)
    opening_bal = data.get("opening_balance", 0.0)
    if opening_bal and opening_bal > 0:
        ob_date = data.get("opening_balance_date") or date.today().strftime("%m/%d/%Y")
        inv_number = _compute_next_invoice_number(db)
        inv = Invoice(
            company_id=DEFAULT_COMPANY_ID,
            customer_id=customer.id,
            customer_name=customer.display_name,
            customer_email=customer.email,
            invoice_number=inv_number,
            invoice_date=ob_date,
            due_date=ob_date,
            subtotal=opening_bal,
            tax_amount=0.0,
            total=opening_bal,
            balance_due=opening_bal,
            status="Opened",
        )
        db.add(inv)
        db.flush()

        line = InvoiceLine(
            invoice_id=inv.id,
            line_number=1,
            line_type="item",
            description="Opening Balance",
            quantity=0,
            unit_price=0,
            amount=opening_bal,
            tax=False,
        )
        db.add(line)
        db.flush()

        _sync_transaction(db, inv)

    db.commit()
    db.refresh(customer)
    return CustomerResponse.model_validate(customer)


@router.patch("/{customer_id}", response_model=CustomerResponse)
def update_customer(
    customer_id: int, body: CustomerUpdate, db: Session = DbSession
) -> CustomerResponse:
    """Partially update a customer."""
    customer = (
        db.query(Customer)
        .filter(
            Customer.id == customer_id, Customer.company_id == DEFAULT_COMPANY_ID
        )
        .first()
    )
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")

    update_data = body.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(customer, field, value)

    db.commit()
    db.refresh(customer)
    return CustomerResponse.model_validate(customer)


@router.post("/{customer_id}/send-reminder", response_model=SendReminderResponse)
def send_reminder(
    customer_id: int, body: SendReminderRequest, db: Session = DbSession
) -> SendReminderResponse:
    """Send a payment reminder to a customer."""
    customer = (
        db.query(Customer)
        .filter(
            Customer.id == customer_id, Customer.company_id == DEFAULT_COMPANY_ID
        )
        .first()
    )
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    reminder = Reminder(
        company_id=DEFAULT_COMPANY_ID,
        customer_id=customer_id,
        email=body.email,
        subject=body.subject,
        message=body.message,
    )
    db.add(reminder)
    db.commit()
    return SendReminderResponse(success=True)
