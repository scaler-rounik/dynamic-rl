"""Mail Rules API endpoints."""

import json

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_current_user_id, get_db
from app.models.mail_rule import MailRule
from app.schemas.mail_rule import (
    MailRuleCreate,
    MailRuleResponse,
    MailRuleToggle,
    MailRuleUpdate,
    RuleAction,
    RuleCondition,
)

router = APIRouter(prefix="/mail-rules", tags=["mail-rules"])


def parse_conditions(conditions_json: str) -> list[RuleCondition]:
    """Parse JSON string to list of RuleCondition."""
    try:
        data = json.loads(conditions_json) if conditions_json else []
        return [RuleCondition(**item) for item in data]
    except (json.JSONDecodeError, TypeError):
        return []


def parse_actions(actions_json: str) -> list[RuleAction]:
    """Parse JSON string to list of RuleAction."""
    try:
        data = json.loads(actions_json) if actions_json else []
        return [RuleAction(**item) for item in data]
    except (json.JSONDecodeError, TypeError):
        return []


def model_to_response(rule: MailRule) -> MailRuleResponse:
    """Convert MailRule model to MailRuleResponse."""
    conditions = parse_conditions(rule.conditions)
    actions = parse_actions(rule.actions)
    exceptions = parse_conditions(rule.exceptions) if rule.exceptions else None

    return MailRuleResponse(
        id=rule.id,
        name=rule.name,
        enabled=rule.enabled,
        conditions=conditions,
        actions=actions,
        exceptions=exceptions,
        stop_processing=rule.stop_processing,
        order=rule.order,
        created_at=rule.created_at,
        updated_at=rule.updated_at,
    )


@router.get("", response_model=list[MailRuleResponse])
def list_mail_rules(
    db: Session = Depends(get_db),
) -> list[MailRuleResponse]:
    """List all mail rules for the current user."""
    user_id = get_current_user_id(db)
    rules = (
        db.query(MailRule)
        .filter(MailRule.user_id == user_id)
        .order_by(MailRule.order.asc(), MailRule.created_at.desc())
        .all()
    )
    return [model_to_response(rule) for rule in rules]


@router.post("", response_model=MailRuleResponse, status_code=status.HTTP_201_CREATED)
def create_mail_rule(
    payload: MailRuleCreate,
    db: Session = Depends(get_db),
) -> MailRuleResponse:
    """Create a new mail rule."""
    user_id = get_current_user_id(db)

    # Get max order for new rule
    max_order = db.query(func.max(MailRule.order)).filter(MailRule.user_id == user_id).scalar()
    new_order = (max_order or 0) + 1

    # Serialize conditions, actions, and exceptions to JSON
    conditions_json = json.dumps([c.model_dump() for c in payload.conditions])
    actions_json = json.dumps([a.model_dump() for a in payload.actions])
    exceptions_json = (
        json.dumps([e.model_dump() for e in payload.exceptions])
        if payload.exceptions
        else None
    )

    rule = MailRule(
        user_id=user_id,
        name=payload.name,
        enabled=True,
        stop_processing=payload.stop_processing,
        conditions=conditions_json,
        actions=actions_json,
        exceptions=exceptions_json,
        order=new_order,
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)

    return model_to_response(rule)


@router.get("/{rule_id}", response_model=MailRuleResponse)
def get_mail_rule(
    rule_id: int,
    db: Session = Depends(get_db),
) -> MailRuleResponse:
    """Get a specific mail rule by ID."""
    user_id = get_current_user_id(db)
    rule = (
        db.query(MailRule)
        .filter(MailRule.id == rule_id, MailRule.user_id == user_id)
        .first()
    )

    if not rule:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Mail rule not found",
        )

    return model_to_response(rule)


@router.put("/{rule_id}", response_model=MailRuleResponse)
def update_mail_rule(
    rule_id: int,
    payload: MailRuleUpdate,
    db: Session = Depends(get_db),
) -> MailRuleResponse:
    """Update an existing mail rule."""
    user_id = get_current_user_id(db)
    rule = (
        db.query(MailRule)
        .filter(MailRule.id == rule_id, MailRule.user_id == user_id)
        .first()
    )

    if not rule:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Mail rule not found",
        )

    # Update fields if provided
    if payload.name is not None:
        rule.name = payload.name
    if payload.enabled is not None:
        rule.enabled = payload.enabled
    if payload.stop_processing is not None:
        rule.stop_processing = payload.stop_processing
    if payload.conditions is not None:
        rule.conditions = json.dumps([c.model_dump() for c in payload.conditions])
    if payload.actions is not None:
        rule.actions = json.dumps([a.model_dump() for a in payload.actions])
    if payload.exceptions is not None:
        rule.exceptions = json.dumps([e.model_dump() for e in payload.exceptions])

    db.commit()
    db.refresh(rule)

    return model_to_response(rule)


@router.patch("/{rule_id}", response_model=MailRuleResponse)
def patch_mail_rule(
    rule_id: int,
    payload: MailRuleUpdate,
    db: Session = Depends(get_db),
) -> MailRuleResponse:
    """Partially update an existing mail rule."""
    return update_mail_rule(rule_id, payload, db)


@router.patch("/{rule_id}/toggle", response_model=MailRuleResponse)
def toggle_mail_rule(
    rule_id: int,
    payload: MailRuleToggle,
    db: Session = Depends(get_db),
) -> MailRuleResponse:
    """Toggle a mail rule's enabled state."""
    user_id = get_current_user_id(db)
    rule = (
        db.query(MailRule)
        .filter(MailRule.id == rule_id, MailRule.user_id == user_id)
        .first()
    )

    if not rule:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Mail rule not found",
        )

    rule.enabled = payload.enabled
    db.commit()
    db.refresh(rule)

    return model_to_response(rule)


@router.delete("/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_mail_rule(
    rule_id: int,
    db: Session = Depends(get_db),
) -> None:
    """Delete a mail rule."""
    user_id = get_current_user_id(db)
    rule = (
        db.query(MailRule)
        .filter(MailRule.id == rule_id, MailRule.user_id == user_id)
        .first()
    )

    if not rule:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Mail rule not found",
        )

    db.delete(rule)
    db.commit()
