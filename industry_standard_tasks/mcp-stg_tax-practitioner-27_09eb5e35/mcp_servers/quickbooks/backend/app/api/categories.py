"""Category API routes."""

from collections import defaultdict

from fastapi import APIRouter, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.models.category import Category
from app.models.company import Company
from app.models.item import Item
from app.schemas.category import CategoryCreate, CategoryList, CategoryResponse, CategoryUpdate

router = APIRouter(prefix="/categories", tags=["categories"])

DEFAULT_COMPANY_ID = 1


def _get_company(db: Session) -> Company:
    company = db.query(Company).filter(Company.id == DEFAULT_COMPANY_ID).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    return company


def _normalize_name(value: str) -> str:
    return value.strip()


def _load_company_categories(db: Session) -> list[Category]:
    return (
        db.query(Category)
        .filter(Category.company_id == DEFAULT_COMPANY_ID)
        .order_by(Category.name.asc(), Category.id.asc())
        .all()
    )


def _build_children_map(categories: list[Category]) -> dict[int | None, list[Category]]:
    by_parent: dict[int | None, list[Category]] = defaultdict(list)
    for category in categories:
        by_parent[category.parent_id].append(category)

    for children in by_parent.values():
        children.sort(key=lambda category: (category.name.lower(), category.id))
    return by_parent


def _flatten_categories(categories: list[Category]) -> list[tuple[Category, int]]:
    by_parent = _build_children_map(categories)
    flattened: list[tuple[Category, int]] = []

    def dfs(parent_id: int | None, depth: int) -> None:
        for child in by_parent.get(parent_id, []):
            flattened.append((child, depth))
            dfs(child.id, depth + 1)

    dfs(None, 0)
    return flattened


def _item_counts_by_category(db: Session) -> dict[str, int]:
    rows = (
        db.query(Item.category, func.count(Item.id))
        .filter(Item.company_id == DEFAULT_COMPANY_ID)
        .filter(Item.category.isnot(None))
        .group_by(Item.category)
        .all()
    )
    counts: dict[str, int] = {}
    for category_name, count in rows:
        if not category_name:
            continue
        normalized = category_name.strip()
        if not normalized:
            continue
        counts[normalized] = int(count)
    return counts


def _to_response_rows(db: Session, categories: list[Category]) -> list[CategoryResponse]:
    parent_name_by_id = {category.id: category.name for category in categories}
    child_count_by_parent: dict[int | None, int] = defaultdict(int)
    for category in categories:
        child_count_by_parent[category.parent_id] += 1

    item_count_by_name = _item_counts_by_category(db)
    rows: list[CategoryResponse] = []
    for category, depth in _flatten_categories(categories):
        parent_name = (
            parent_name_by_id[category.parent_id]
            if category.parent_id is not None and category.parent_id in parent_name_by_id
            else None
        )
        rows.append(
            CategoryResponse(
                id=category.id,
                company_id=category.company_id,
                name=category.name,
                parent_id=category.parent_id,
                parent_name=parent_name,
                depth=depth,
                has_children=child_count_by_parent.get(category.id, 0) > 0,
                item_count=item_count_by_name.get(category.name, 0),
                created_at=category.created_at,
                updated_at=category.updated_at,
            )
        )
    return rows


def _assert_unique_name(
    db: Session,
    *,
    name: str,
    exclude_id: int | None = None,
) -> None:
    query = db.query(Category).filter(
        Category.company_id == DEFAULT_COMPANY_ID,
        func.lower(Category.name) == name.lower(),
    )
    if exclude_id is not None:
        query = query.filter(Category.id != exclude_id)

    existing = query.first()
    if existing:
        raise HTTPException(
            status_code=400,
            detail="A category with this name already exists.",
        )


def _get_descendant_ids(categories: list[Category], category_id: int) -> set[int]:
    by_parent = _build_children_map(categories)
    descendants: set[int] = set()

    def dfs(parent_id: int) -> None:
        for child in by_parent.get(parent_id, []):
            descendants.add(child.id)
            dfs(child.id)

    dfs(category_id)
    return descendants


@router.get("", response_model=CategoryList)
def list_categories(db: Session = DbSession) -> CategoryList:
    """List all product categories for the current company."""
    categories = _load_company_categories(db)
    rows = _to_response_rows(db, categories)
    return CategoryList(categories=rows, total=len(rows))


@router.post("", response_model=CategoryResponse, status_code=201)
def create_category(body: CategoryCreate, db: Session = DbSession) -> CategoryResponse:
    """Create a category or sub-category."""
    _get_company(db)

    normalized_name = _normalize_name(body.name)
    if not normalized_name:
        raise HTTPException(status_code=400, detail="Name is required.")

    if body.parent_id is not None:
        parent = (
            db.query(Category)
            .filter(
                Category.id == body.parent_id,
                Category.company_id == DEFAULT_COMPANY_ID,
            )
            .first()
        )
        if not parent:
            raise HTTPException(status_code=404, detail="Parent category not found")

    _assert_unique_name(db, name=normalized_name)

    category = Category(
        company_id=DEFAULT_COMPANY_ID,
        name=normalized_name,
        parent_id=body.parent_id,
    )
    db.add(category)
    db.commit()

    categories = _load_company_categories(db)
    response_by_id = {row.id: row for row in _to_response_rows(db, categories)}
    return response_by_id[category.id]


@router.patch("/{category_id}", response_model=CategoryResponse)
def update_category(
    category_id: int,
    body: CategoryUpdate,
    db: Session = DbSession,
) -> CategoryResponse:
    """Update category name and/or parent."""
    category = (
        db.query(Category)
        .filter(
            Category.id == category_id,
            Category.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not category:
        raise HTTPException(status_code=404, detail="Category not found")

    previous_name = category.name
    next_name = category.name
    next_parent_id = category.parent_id

    if body.name is not None:
        normalized_name = _normalize_name(body.name)
        if not normalized_name:
            raise HTTPException(status_code=400, detail="Name is required.")
        next_name = normalized_name

    if body.parent_id is not None or (body.parent_id is None and "parent_id" in body.model_fields_set):
        next_parent_id = body.parent_id

    if next_parent_id == category.id:
        raise HTTPException(
            status_code=400,
            detail="A category cannot be set as its own parent.",
        )

    if next_parent_id is not None:
        parent = (
            db.query(Category)
            .filter(
                Category.id == next_parent_id,
                Category.company_id == DEFAULT_COMPANY_ID,
            )
            .first()
        )
        if not parent:
            raise HTTPException(status_code=404, detail="Parent category not found")

        categories = _load_company_categories(db)
        descendants = _get_descendant_ids(categories, category.id)
        if next_parent_id in descendants:
            raise HTTPException(
                status_code=400,
                detail="A category cannot be moved under one of its sub-categories.",
            )

    _assert_unique_name(db, name=next_name, exclude_id=category.id)

    category.name = next_name
    category.parent_id = next_parent_id

    if previous_name != next_name:
        items_to_update = (
            db.query(Item)
            .filter(Item.company_id == DEFAULT_COMPANY_ID, Item.category == previous_name)
            .all()
        )
        for item in items_to_update:
            item.category = next_name

    db.commit()

    categories = _load_company_categories(db)
    response_by_id = {row.id: row for row in _to_response_rows(db, categories)}
    return response_by_id[category.id]


@router.delete("/{category_id}")
def delete_category(category_id: int, db: Session = DbSession) -> dict[str, int | bool]:
    """Delete a category, unlinking any sub-categories and items first."""
    category = (
        db.query(Category)
        .filter(
            Category.id == category_id,
            Category.company_id == DEFAULT_COMPANY_ID,
        )
        .first()
    )
    if not category:
        raise HTTPException(status_code=404, detail="Category not found")

    # Unlink sub-categories (set parent_id to None)
    db.query(Category).filter(
        Category.company_id == DEFAULT_COMPANY_ID,
        Category.parent_id == category.id,
    ).update({Category.parent_id: None})

    # Unlink items using this category (set category to None)
    db.query(Item).filter(
        Item.company_id == DEFAULT_COMPANY_ID,
        Item.category == category.name,
    ).update({Item.category: None})

    db.delete(category)
    db.commit()
    return {"deleted": True, "id": category_id}
