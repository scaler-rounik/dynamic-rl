"""Pydantic schemas for stock images."""

from pydantic import BaseModel, ConfigDict, Field


class StockImageResponse(BaseModel):
    """Response schema for a single stock image."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., description="Unique image identifier")
    url: str = Field(..., description="Image URL path")
    title: str = Field(..., description="Image title/description")
    category: str = Field(..., description="Image category")
    premium: bool = Field(..., description="Whether this is a premium image")


class StockImageListResponse(BaseModel):
    """Response schema for a list of stock images."""

    images: list[StockImageResponse] = Field(
        ..., description="List of stock images"
    )
    total: int = Field(..., description="Total number of matching images")
