"""Service layer for stock image operations."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.stock_image import StockImage


def get_stock_images(
    db: Session,
    category: str | None = None,
    skip: int = 0,
    limit: int = 200,
) -> tuple[list[StockImage], int]:
    """Fetch stock images, optionally filtered by category."""
    base_query = select(StockImage)

    if category is not None:
        base_query = base_query.where(StockImage.category == category)

    total: int = db.execute(
        select(func.count()).select_from(base_query.subquery())
    ).scalar_one()

    stmt = base_query.offset(skip).limit(limit).order_by(StockImage.id)
    images: list[StockImage] = list(db.execute(stmt).scalars().all())

    return images, total
