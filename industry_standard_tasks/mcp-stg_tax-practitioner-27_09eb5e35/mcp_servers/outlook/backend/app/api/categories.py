"""Categories API endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import get_current_user_id, get_db
from app.models.category import Category
from app.schemas.category import CategoryCreate, CategoryResponse, CategoryUpdate

router = APIRouter(prefix="/categories", tags=["categories"])


@router.get("", response_model=list[CategoryResponse])
def list_categories(
    db: Session = Depends(get_db),
) -> list[CategoryResponse]:
    """List all categories for the current user (includes system categories)."""
    user_id = get_current_user_id(db)
    categories = (
        db.query(Category)
        .filter(
            or_(
                Category.user_id == user_id,
                Category.is_system == True,  # noqa: E712
            )
        )
        .order_by(Category.name)
        .all()
    )
    return [CategoryResponse.model_validate(cat) for cat in categories]


@router.post("", response_model=CategoryResponse, status_code=status.HTTP_201_CREATED)
def create_category(
    payload: CategoryCreate,
    db: Session = Depends(get_db),
) -> CategoryResponse:
    """Create a new user category."""
    user_id = get_current_user_id(db)

    category = Category(
        user_id=user_id,
        name=payload.name,
        color=payload.color,
        is_system=False,
        is_favorite=payload.is_favorite,
    )
    db.add(category)
    db.commit()
    db.refresh(category)

    return CategoryResponse.model_validate(category)


@router.get("/{category_id}", response_model=CategoryResponse)
def get_category(
    category_id: int,
    db: Session = Depends(get_db),
) -> CategoryResponse:
    """Get a specific category by ID."""
    user_id = get_current_user_id(db)
    category = (
        db.query(Category)
        .filter(
            Category.id == category_id,
            or_(
                Category.user_id == user_id,
                Category.is_system == True,  # noqa: E712
            ),
        )
        .first()
    )

    if not category:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Category not found",
        )

    return CategoryResponse.model_validate(category)


@router.patch("/{category_id}", response_model=CategoryResponse)
def update_category(
    category_id: int,
    payload: CategoryUpdate,
    db: Session = Depends(get_db),
) -> CategoryResponse:
    """Update an existing category."""
    user_id = get_current_user_id(db)
    category = (
        db.query(Category)
        .filter(
            Category.id == category_id,
            or_(
                Category.user_id == user_id,
                Category.is_system == True,  # noqa: E712
            ),
        )
        .first()
    )

    if not category:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Category not found",
        )

    # Update fields if provided
    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(category, field, value)

    db.commit()
    db.refresh(category)

    return CategoryResponse.model_validate(category)


@router.delete("/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_category(
    category_id: int,
    db: Session = Depends(get_db),
) -> None:
    """Delete a category (only non-system categories can be deleted)."""
    user_id = get_current_user_id(db)
    category = (
        db.query(Category)
        .filter(
            Category.id == category_id,
            or_(
                Category.user_id == user_id,
                Category.is_system == True,  # noqa: E712
            ),
        )
        .first()
    )

    if not category:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Category not found",
        )

    if category.is_system:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="System categories cannot be deleted",
        )

    db.delete(category)
    db.commit()


@router.patch("/{category_id}/toggle-favorite", response_model=CategoryResponse)
def toggle_favorite(
    category_id: int,
    db: Session = Depends(get_db),
) -> CategoryResponse:
    """Toggle the favorite status of a category."""
    user_id = get_current_user_id(db)
    category = (
        db.query(Category)
        .filter(
            Category.id == category_id,
            or_(
                Category.user_id == user_id,
                Category.is_system == True,  # noqa: E712
            ),
        )
        .first()
    )

    if not category:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Category not found",
        )

    category.is_favorite = not category.is_favorite
    db.commit()
    db.refresh(category)

    return CategoryResponse.model_validate(category)
