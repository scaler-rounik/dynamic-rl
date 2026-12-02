"""Item (product/service) API routes."""

from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.account import Account
from app.models.company import Company
from app.models.item import Item
from app.schemas.item import ItemCreate, ItemList, ItemResponse, ItemUpdate

router = APIRouter(prefix="/items", tags=["items"])

DEFAULT_COMPANY_ID = 1
DEFAULT_CATEGORY = "Pest Control"


def _get_company(db: Session) -> Company:
    company = db.query(Company).filter(Company.id == DEFAULT_COMPANY_ID).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    return company


def _resolve_account_name(db: Session, name: str | None) -> int | None:
    """Resolve an account name to its ID."""
    if not name:
        return None
    account = (
        db.query(Account)
        .filter(Account.company_id == DEFAULT_COMPANY_ID, Account.name == name)
        .first()
    )
    if account:
        return account.id
    # Fallback: try matching last segment of colon-separated path
    last_segment = name.split(":")[-1].strip()
    if last_segment != name:
        account = (
            db.query(Account)
            .filter(
                Account.company_id == DEFAULT_COMPANY_ID,
                Account.name == last_segment,
            )
            .first()
        )
        if account:
            return account.id
    return None


def _build_response(item: Item) -> ItemResponse:
    """Build an ItemResponse with resolved account names."""
    data = {
        c.key: getattr(item, c.key) for c in Item.__table__.columns
    }
    # Resolve account names from relationships
    data["income_account_name"] = (
        item.income_account.name if item.income_account else None
    )
    data["expense_account_name"] = (
        item.expense_account.name if item.expense_account else None
    )
    data["asset_account_name"] = (
        item.asset_account.name if item.asset_account else None
    )
    return ItemResponse.model_validate(data)


@router.get("", response_model=ItemList)
def list_items(
    item_type: str | None = None,
    is_active: bool | None = None,
    db: Session = DbSession,
) -> ItemList:
    """List all products and services."""
    query = db.query(Item).filter(Item.company_id == DEFAULT_COMPANY_ID)

    if item_type is not None:
        query = query.filter(Item.item_type == item_type)
    if is_active is not None:
        query = query.filter(Item.is_active == is_active)

    items = query.order_by(Item.name).all()
    return ItemList(
        items=[_build_response(i) for i in items],
        total=len(items),
    )


@router.get("/{item_id}", response_model=ItemResponse)
def get_item(item_id: int, db: Session = DbSession) -> ItemResponse:
    """Get a single item by ID."""
    item = (
        db.query(Item)
        .filter(Item.id == item_id, Item.company_id == DEFAULT_COMPANY_ID)
        .first()
    )
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    return _build_response(item)


@router.post("", response_model=ItemResponse, status_code=201)
def create_item(body: ItemCreate, db: Session = DbSession) -> ItemResponse:
    """Create a new item."""
    _get_company(db)
    data = body.model_dump(
        exclude={"income_account_name", "expense_account_name", "asset_account_name"}
    )

    # Default category to Pest Control
    if not data.get("category"):
        data["category"] = DEFAULT_CATEGORY

    # Resolve account names to IDs if provided
    if body.income_account_name and not data.get("income_account_id"):
        data["income_account_id"] = _resolve_account_name(
            db, body.income_account_name
        )
    if body.expense_account_name and not data.get("expense_account_id"):
        data["expense_account_id"] = _resolve_account_name(
            db, body.expense_account_name
        )
    if body.asset_account_name and not data.get("asset_account_id"):
        data["asset_account_id"] = _resolve_account_name(
            db, body.asset_account_name
        )

    item = Item(company_id=DEFAULT_COMPANY_ID, **data)
    db.add(item)
    db.commit()
    db.refresh(item)
    return _build_response(item)


@router.patch("/{item_id}", response_model=ItemResponse)
def update_item(
    item_id: int, body: ItemUpdate, db: Session = DbSession
) -> ItemResponse:
    """Partially update an item."""
    item = (
        db.query(Item)
        .filter(Item.id == item_id, Item.company_id == DEFAULT_COMPANY_ID)
        .first()
    )
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")

    update_data = body.model_dump(
        exclude_unset=True,
        exclude={"income_account_name", "expense_account_name", "asset_account_name"},
    )

    # Resolve account names to IDs if provided
    if body.income_account_name:
        resolved = _resolve_account_name(db, body.income_account_name)
        if resolved:
            update_data["income_account_id"] = resolved
    if body.expense_account_name:
        resolved = _resolve_account_name(db, body.expense_account_name)
        if resolved:
            update_data["expense_account_id"] = resolved
    if body.asset_account_name:
        resolved = _resolve_account_name(db, body.asset_account_name)
        if resolved:
            update_data["asset_account_id"] = resolved

    for field, value in update_data.items():
        setattr(item, field, value)

    db.commit()
    db.refresh(item)
    return _build_response(item)
