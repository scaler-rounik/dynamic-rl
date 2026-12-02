"""Stock images API endpoints."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.stock_image import StockImageListResponse, StockImageResponse
from app.services.stock_image_service import get_stock_images

router = APIRouter(prefix="/stock-images", tags=["Stock Images"])


@router.get(
    "",
    response_model=StockImageListResponse,
    summary="List stock images",
    description="Retrieve stock images, optionally filtered by category.",
    responses={
        200: {
            "description": "List of stock images",
            "content": {
                "application/json": {
                    "example": {
                        "images": [
                            {
                                "id": 1,
                                "url": "/images/stock/photos/food/food_1.jpg",
                                "title": "Fresh food platter",
                                "category": "food",
                                "premium": False,
                            }
                        ],
                        "total": 1,
                    }
                }
            },
        }
    },
)
def list_stock_images(
    category: str | None = Query(
        None, description="Filter images by category name"
    ),
    skip: int = Query(0, ge=0, description="Number of records to skip"),
    limit: int = Query(
        200, ge=1, le=1000, description="Maximum number of records to return"
    ),
    db: Session = Depends(get_db),
) -> StockImageListResponse:
    """Return stock images filtered by optional category."""
    images, total = get_stock_images(db, category=category, skip=skip, limit=limit)
    return StockImageListResponse(
        images=[StockImageResponse.model_validate(img) for img in images],
        total=total,
    )
