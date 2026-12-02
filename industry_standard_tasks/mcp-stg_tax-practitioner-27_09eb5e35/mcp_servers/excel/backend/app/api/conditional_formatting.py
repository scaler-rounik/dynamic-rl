"""Conditional Formatting API endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.conditional_formatting import (
    BulkDeleteResponse,
    ConditionalFormattingRuleCreate,
    ConditionalFormattingRuleListResponse,
    ConditionalFormattingRuleResponse,
    ConditionalFormattingRuleUpdate,
    ReorderRequest,
)
from app.services import conditional_formatting_service

router = APIRouter(
    prefix="/v1/sheets/{sheet_id}/conditional-formatting",
    tags=["Conditional Formatting"],
)


@router.get(
    "",
    response_model=ConditionalFormattingRuleListResponse,
    summary="List conditional formatting rules",
    description="Get all conditional formatting rules for a specific sheet.",
)
def list_rules(
    sheet_id: str,
    db: Session = Depends(get_db),
) -> ConditionalFormattingRuleListResponse:
    """Get all conditional formatting rules for a sheet."""
    rules, total = conditional_formatting_service.get_rules_by_sheet(db, sheet_id)
    return ConditionalFormattingRuleListResponse(
        rules=[ConditionalFormattingRuleResponse.model_validate(r) for r in rules],
        total=total,
    )


@router.post(
    "",
    response_model=ConditionalFormattingRuleResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a conditional formatting rule",
    description="Create a new conditional formatting rule for a sheet.",
)
def create_rule(
    sheet_id: str,
    data: ConditionalFormattingRuleCreate,
    db: Session = Depends(get_db),
) -> ConditionalFormattingRuleResponse:
    """Create a new conditional formatting rule."""
    rule = conditional_formatting_service.create_rule(db, sheet_id, data)
    return ConditionalFormattingRuleResponse.model_validate(rule)


@router.put(
    "/reorder",
    response_model=ConditionalFormattingRuleListResponse,
    summary="Reorder conditional formatting rules",
    description="Reorder rules by specifying the desired order of rule IDs.",
)
def reorder_rules(
    sheet_id: str,
    data: ReorderRequest,
    db: Session = Depends(get_db),
) -> ConditionalFormattingRuleListResponse:
    """Reorder conditional formatting rules."""
    rules = conditional_formatting_service.reorder_rules(db, sheet_id, data.rule_ids)
    return ConditionalFormattingRuleListResponse(
        rules=[ConditionalFormattingRuleResponse.model_validate(r) for r in rules],
        total=len(rules),
    )


@router.put(
    "/{rule_id}",
    response_model=ConditionalFormattingRuleResponse,
    summary="Update a conditional formatting rule",
    description="Update an existing conditional formatting rule.",
)
def update_rule(
    sheet_id: str,
    rule_id: int,
    data: ConditionalFormattingRuleUpdate,
    db: Session = Depends(get_db),
) -> ConditionalFormattingRuleResponse:
    """Update a conditional formatting rule."""
    # Verify rule exists and belongs to this sheet before updating
    existing = conditional_formatting_service.get_rule(db, rule_id)
    if not existing or existing.sheet_id != sheet_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conditional formatting rule {rule_id} not found",
        )
    rule = conditional_formatting_service.update_rule(db, rule_id, data)
    if not rule:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conditional formatting rule {rule_id} not found",
        )
    return ConditionalFormattingRuleResponse.model_validate(rule)


@router.delete(
    "",
    response_model=BulkDeleteResponse,
    summary="Delete all conditional formatting rules",
    description="Delete all conditional formatting rules for a specific sheet.",
)
def delete_all_rules(
    sheet_id: str,
    db: Session = Depends(get_db),
) -> BulkDeleteResponse:
    """Delete all conditional formatting rules for a sheet."""
    deleted_count: int = conditional_formatting_service.delete_all_rules_for_sheet(
        db, sheet_id
    )
    return BulkDeleteResponse(deleted_count=deleted_count)


@router.delete(
    "/{rule_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a conditional formatting rule",
    description="Delete a conditional formatting rule by its ID.",
)
def delete_rule(
    sheet_id: str,
    rule_id: int,
    db: Session = Depends(get_db),
) -> None:
    """Delete a conditional formatting rule."""
    # Verify rule belongs to this sheet
    rule = conditional_formatting_service.get_rule(db, rule_id)
    if not rule or rule.sheet_id != sheet_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conditional formatting rule {rule_id} not found",
        )
    conditional_formatting_service.delete_rule(db, rule_id)
