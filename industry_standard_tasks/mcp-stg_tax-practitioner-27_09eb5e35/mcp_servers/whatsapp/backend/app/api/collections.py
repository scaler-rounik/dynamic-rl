"""Catalogue collection endpoints — named groups of products (many-to-many).

A collection groups catalogue items; the same product can sit in several
collections. Membership lives in ``collection_products``. All queries are
scoped to the signed-in business owner.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.config import get_current_user_id
from app.models import Collection, CollectionProduct, Product
from app.schemas.whatsapp import CollectionCreate, CollectionSchema, CollectionUpdate

router = APIRouter(prefix="/v1", tags=["catalogue"])


def _generate_collection_id() -> str:
    return f"col_{uuid.uuid4().hex[:16]}"


def _get_owned_collection(
    db: Session, collection_id: str, owner_id: str
) -> Collection:
    collection = (
        db.query(Collection)
        .filter(Collection.id == collection_id, Collection.owner_user_id == owner_id)
        .first()
    )
    if collection is None:
        raise HTTPException(status_code=404, detail="Collection not found")
    return collection


def _product_ids_for(db: Session, collection_id: str) -> list[str]:
    rows = (
        db.query(CollectionProduct.product_id)
        .filter(CollectionProduct.collection_id == collection_id)
        .all()
    )
    return [str(r[0]) for r in rows]


def _owned_product_ids(db: Session, owner_id: str, ids: list[str]) -> list[str]:
    """Keep only ids that are real products of this business, in input order."""
    if not ids:
        return []
    rows = (
        db.query(Product.id)
        .filter(Product.owner_user_id == owner_id, Product.id.in_(ids))
        .all()
    )
    owned = {str(r[0]) for r in rows}
    seen: set[str] = set()
    result: list[str] = []
    for pid in ids:
        if pid in owned and pid not in seen:
            seen.add(pid)
            result.append(pid)
    return result


def _serialize(db: Session, collection: Collection) -> CollectionSchema:
    return CollectionSchema(
        id=collection.id,
        name=collection.name,
        status=collection.status,
        product_ids=_product_ids_for(db, collection.id),
    )


@router.get(
    "/collections",
    response_model=list[CollectionSchema],
    summary="List catalogue collections",
    response_description="The business's collections, each with its product IDs.",
)
def list_collections(db: Session = DbSession) -> list[CollectionSchema]:
    """Return every collection owned by the signed-in business, with membership."""
    owner_id = get_current_user_id()
    collections = (
        db.query(Collection)
        .filter(Collection.owner_user_id == owner_id)
        .order_by(Collection.name.asc())
        .all()
    )
    col_ids = [c.id for c in collections]
    members: dict[str, list[str]] = {cid: [] for cid in col_ids}
    if col_ids:
        # Bulk-load membership once to avoid an N+1 across collections.
        for cp in (
            db.query(CollectionProduct)
            .filter(CollectionProduct.collection_id.in_(col_ids))
            .all()
        ):
            members.setdefault(cp.collection_id, []).append(cp.product_id)
    return [
        CollectionSchema(
            id=c.id, name=c.name, status=c.status, product_ids=members.get(c.id, [])
        )
        for c in collections
    ]


@router.post(
    "/collections",
    response_model=CollectionSchema,
    status_code=status.HTTP_201_CREATED,
    summary="Create a collection",
    response_description="The newly created collection.",
    responses={
        201: {"description": "Collection created."},
        422: {"description": "Validation error — missing/too-long name."},
    },
)
def create_collection(
    payload: CollectionCreate, db: Session = DbSession
) -> CollectionSchema:
    """Create a collection (name ≤ 30 chars) and optionally seed it with items."""
    owner_id = get_current_user_id()
    collection_id = _generate_collection_id()
    collection = Collection(id=collection_id, owner_user_id=owner_id, name=payload.name)
    db.add(collection)
    db.flush()
    for pid in _owned_product_ids(db, owner_id, payload.product_ids):
        db.add(CollectionProduct(collection_id=collection_id, product_id=pid))
    db.commit()
    db.refresh(collection)
    return _serialize(db, collection)


@router.get(
    "/collections/{collection_id}",
    response_model=CollectionSchema,
    summary="Get a collection",
    response_description="The requested collection.",
    responses={404: {"description": "No such collection for this business."}},
)
def get_collection(collection_id: str, db: Session = DbSession) -> CollectionSchema:
    """Fetch a single collection (with its product IDs)."""
    owner_id = get_current_user_id()
    return _serialize(db, _get_owned_collection(db, collection_id, owner_id))


@router.patch(
    "/collections/{collection_id}",
    response_model=CollectionSchema,
    summary="Rename a collection / replace its items",
    response_description="The updated collection.",
    responses={
        404: {"description": "No such collection for this business."},
        422: {"description": "Validation error on a supplied field."},
    },
)
def update_collection(
    collection_id: str, payload: CollectionUpdate, db: Session = DbSession
) -> CollectionSchema:
    """Rename a collection and/or replace its full item set (`product_ids`)."""
    owner_id = get_current_user_id()
    collection = _get_owned_collection(db, collection_id, owner_id)

    data = payload.model_dump(exclude_unset=True)
    if "name" in data and data["name"] is not None:
        collection.name = data["name"]
    if "product_ids" in data:
        db.query(CollectionProduct).filter(
            CollectionProduct.collection_id == collection_id
        ).delete()
        for pid in _owned_product_ids(db, owner_id, data["product_ids"] or []):
            db.add(CollectionProduct(collection_id=collection_id, product_id=pid))
    db.commit()
    db.refresh(collection)
    return _serialize(db, collection)


@router.delete(
    "/collections/{collection_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a collection",
    response_description="Collection deleted; no content returned.",
    responses={404: {"description": "No such collection for this business."}},
)
def delete_collection(collection_id: str, db: Session = DbSession) -> Response:
    """Delete a collection (its item links cascade away; products are kept)."""
    owner_id = get_current_user_id()
    collection = _get_owned_collection(db, collection_id, owner_id)
    db.delete(collection)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
