"""Link API endpoints (public shareable links)."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.share import (
    WorkbookLinkCreate,
    WorkbookLinkListResponse,
    WorkbookLinkResponse,
    WorkbookLinkUpdate,
    WorkbookLinkValidatePasswordRequest,
    WorkbookLinkValidateResponse,
)
from app.services import share_service

router = APIRouter(prefix="/links", tags=["Links"])


@router.get("/workbook/{workbook_id}", response_model=WorkbookLinkListResponse)
def list_links_by_workbook(
    workbook_id: str,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
) -> WorkbookLinkListResponse:
    """Get all links for a workbook."""
    links, total = share_service.get_links_by_workbook(db, workbook_id, skip=skip, limit=limit)
    return WorkbookLinkListResponse(
        links=[WorkbookLinkResponse.model_validate(link) for link in links],
        total=total,
    )


@router.get("/validate/{token}", response_model=WorkbookLinkValidateResponse)
def validate_link(
    token: str,
    db: Session = Depends(get_db),
) -> WorkbookLinkValidateResponse:
    """Validate a link and get access info."""
    result = share_service.validate_link(db, token)
    return WorkbookLinkValidateResponse(
        valid=result["valid"],
        workbook_id=result["workbook_id"],
        permission=result["permission"],
        expired=result["expired"],
        requires_password=result["requires_password"],
    )


@router.post("", response_model=WorkbookLinkResponse, status_code=status.HTTP_201_CREATED)
def create_link(
    link_data: WorkbookLinkCreate,
    db: Session = Depends(get_db),
) -> WorkbookLinkResponse:
    """Create a shareable link."""
    link = share_service.create_link(db, link_data)
    return WorkbookLinkResponse.model_validate(link)


@router.post("/validate/{token}/password", response_model=dict)
def validate_link_password(
    token: str,
    body: WorkbookLinkValidatePasswordRequest,
    db: Session = Depends(get_db),
) -> dict[str, bool]:
    """Validate a link's password."""
    valid: bool = share_service.validate_link_password(db, token, body.password)
    return {"valid": valid}


@router.patch("/{link_id}", response_model=WorkbookLinkResponse)
def update_link(
    link_id: int,
    link_data: WorkbookLinkUpdate,
    db: Session = Depends(get_db),
) -> WorkbookLinkResponse:
    """Update a link's settings."""
    link = share_service.update_link(db, link_id, link_data)
    if not link:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Link {link_id} not found",
        )
    return WorkbookLinkResponse.model_validate(link)


@router.post("/{link_id}/deactivate", response_model=WorkbookLinkResponse)
def deactivate_link(
    link_id: int,
    db: Session = Depends(get_db),
) -> WorkbookLinkResponse:
    """Deactivate a link."""
    link = share_service.deactivate_link(db, link_id)
    if not link:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Link {link_id} not found",
        )
    return WorkbookLinkResponse.model_validate(link)


@router.post("/{link_id}/activate", response_model=WorkbookLinkResponse)
def activate_link(
    link_id: int,
    db: Session = Depends(get_db),
) -> WorkbookLinkResponse:
    """Re-activate a link."""
    link = share_service.activate_link(db, link_id)
    if not link:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Link {link_id} not found",
        )
    return WorkbookLinkResponse.model_validate(link)


@router.delete("/{link_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_link(
    link_id: int,
    db: Session = Depends(get_db),
) -> None:
    """Delete a link."""
    success = share_service.delete_link(db, link_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Link {link_id} not found",
        )
