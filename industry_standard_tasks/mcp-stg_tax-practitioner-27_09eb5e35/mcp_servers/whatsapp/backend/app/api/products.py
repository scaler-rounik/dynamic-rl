"""Catalogue product endpoints — list / create / get / update / delete.

The signed-in business owner (``settings.current_user_id``) owns every product;
all queries are scoped to that owner. Mirrors the WhatsApp Business catalogue
"add item" flow. Prices are integers in the smallest currency unit.
"""

from __future__ import annotations

import uuid
from typing import Optional
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException, Query, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.config import get_current_user_id
from app.models import Product
from app.schemas.whatsapp import ProductCreate, ProductSchema, ProductUpdate

router = APIRouter(prefix="/v1", tags=["catalogue"])

# Exact WhatsApp validation copy (mirrored on the frontend).
_SALE_PRICE_ERROR = "Sale price must be less than price"
_COUNTRY_ERROR = "Add a country of origin"
_LINK_ERROR = "URL is incorrect"


def _is_valid_link(value: str) -> bool:
    """A product link must be a well-formed http/https URL (scheme required —
    a bare domain like 'shop.example.com' is invalid, matching WhatsApp)."""
    try:
        parsed = urlparse(value)
    except ValueError:
        return False
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def _generate_product_id() -> str:
    return f"p_{uuid.uuid4().hex[:16]}"


def _get_owned_product(db: Session, product_id: str, owner_id: str) -> Product:
    product = (
        db.query(Product)
        .filter(Product.id == product_id, Product.owner_user_id == owner_id)
        .first()
    )
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return product


def _retailer_id_taken(
    db: Session, owner_id: str, retailer_id: str, *, exclude_id: Optional[str] = None
) -> bool:
    q = db.query(Product).filter(
        Product.owner_user_id == owner_id, Product.retailer_id == retailer_id
    )
    if exclude_id is not None:
        q = q.filter(Product.id != exclude_id)
    return bool(db.query(q.exists()).scalar())


@router.get(
    "/products",
    response_model=list[ProductSchema],
    summary="List catalogue items",
    response_description="The business's catalogue items, newest first.",
)
def list_products(
    db: Session = DbSession,
    include_hidden: bool = Query(
        True,
        description=(
            "When true (default) hidden items are included (the owner's catalogue "
            "manager view). Set false to return only publicly-visible items."
        ),
    ),
) -> list[Product]:
    """Return every catalogue item owned by the signed-in business, newest first."""
    owner_id = get_current_user_id()
    q = db.query(Product).filter(Product.owner_user_id == owner_id)
    if not include_hidden:
        q = q.filter(Product.is_hidden.is_(False))
    return q.order_by(Product.created_at.desc()).all()


@router.post(
    "/products",
    response_model=ProductSchema,
    status_code=status.HTTP_201_CREATED,
    summary="Add a catalogue item",
    response_description="The newly created catalogue item.",
    responses={
        201: {"description": "Item created."},
        409: {"description": "An item with this item code already exists for the business."},
        422: {"description": "Validation error — missing name/price, no image, or bad field."},
    },
)
def create_product(payload: ProductCreate, db: Session = DbSession) -> Product:
    """Create a catalogue item. Requires a name, a price (>= 0) and at least one
    image. The item code (``retailer_id``) is auto-generated when omitted and
    must be unique per business (409 on conflict)."""
    owner_id = get_current_user_id()
    if not (payload.country_of_origin or "").strip():
        raise HTTPException(status_code=422, detail=_COUNTRY_ERROR)
    if payload.sale_price is not None and payload.sale_price >= payload.price:
        raise HTTPException(status_code=422, detail=_SALE_PRICE_ERROR)
    if payload.link and not _is_valid_link(payload.link):
        raise HTTPException(status_code=422, detail=_LINK_ERROR)

    product_id = _generate_product_id()
    retailer_id = payload.retailer_id or product_id
    if _retailer_id_taken(db, owner_id, retailer_id):
        raise HTTPException(status_code=409, detail="Item code already in use")

    product = Product(
        id=product_id,
        owner_user_id=owner_id,
        retailer_id=retailer_id,
        name=payload.name,
        description=payload.description,
        price=payload.price,
        sale_price=payload.sale_price,
        currency=payload.currency,
        image_urls=payload.image_urls,
        link=payload.link,
        category=payload.category,
        brand=payload.brand,
        country_of_origin=payload.country_of_origin,
        importer_not_applicable=payload.importer_not_applicable,
        importer_name=payload.importer_name,
        importer_address_line1=payload.importer_address_line1,
        importer_address_line2=payload.importer_address_line2,
        importer_city=payload.importer_city,
        importer_region=payload.importer_region,
        importer_country=payload.importer_country,
        importer_zip=payload.importer_zip,
        is_hidden=payload.is_hidden,
    )
    db.add(product)
    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=409, detail="Item code already in use") from e
    db.refresh(product)
    return product


@router.get(
    "/products/{product_id}",
    response_model=ProductSchema,
    summary="Get a catalogue item",
    response_description="The requested catalogue item.",
    responses={404: {"description": "No such item for this business."}},
)
def get_product(product_id: str, db: Session = DbSession) -> Product:
    """Fetch a single catalogue item owned by the signed-in business."""
    return _get_owned_product(db, product_id, get_current_user_id())


@router.patch(
    "/products/{product_id}",
    response_model=ProductSchema,
    summary="Edit a catalogue item",
    response_description="The updated catalogue item.",
    responses={
        404: {"description": "No such item for this business."},
        409: {"description": "An item with the new item code already exists."},
        422: {"description": "Validation error on a supplied field."},
    },
)
def update_product(
    product_id: str, payload: ProductUpdate, db: Session = DbSession
) -> Product:
    """Partially update a catalogue item. Only the supplied fields change; this
    also powers the "Hide item" toggle (``is_hidden``)."""
    owner_id = get_current_user_id()
    product = _get_owned_product(db, product_id, owner_id)

    # Country of origin is mandatory on every edit (schema requires it; this
    # also rejects whitespace-only, which min_length=1 alone would let through).
    if not (payload.country_of_origin or "").strip():
        raise HTTPException(status_code=422, detail=_COUNTRY_ERROR)

    data = payload.model_dump(exclude_unset=True)
    # Sale price must stay below the (effective) price after the merge.
    eff_price = data.get("price", product.price)
    eff_sale = data.get("sale_price", product.sale_price)
    if eff_sale is not None and eff_price is not None and eff_sale >= eff_price:
        raise HTTPException(status_code=422, detail=_SALE_PRICE_ERROR)
    if "link" in data and data["link"] and not _is_valid_link(data["link"]):
        raise HTTPException(status_code=422, detail=_LINK_ERROR)

    new_retailer = data.get("retailer_id")
    if (
        new_retailer is not None
        and new_retailer != product.retailer_id
        and _retailer_id_taken(db, owner_id, new_retailer, exclude_id=product_id)
    ):
        raise HTTPException(status_code=409, detail="Item code already in use")

    for key, value in data.items():
        setattr(product, key, value)
    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status_code=409, detail="Item code already in use") from e
    db.refresh(product)
    return product


@router.delete(
    "/products/{product_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a catalogue item",
    response_description="Item deleted; no content returned.",
    responses={404: {"description": "No such item for this business."}},
)
def delete_product(product_id: str, db: Session = DbSession) -> Response:
    """Permanently remove a catalogue item (collection links cascade away)."""
    owner_id = get_current_user_id()
    product = _get_owned_product(db, product_id, owner_id)
    db.delete(product)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
