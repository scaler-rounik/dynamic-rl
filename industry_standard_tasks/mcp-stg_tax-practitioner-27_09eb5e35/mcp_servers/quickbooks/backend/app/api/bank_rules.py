"""Bank Rules API — CRUD + reorder."""

from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import DbSession
from app.services.rule_engine import evaluate_rules_for_transactions

DEFAULT_COMPANY_ID = 1
from app.models.bank_rule import BankRule
from app.models.bank_transaction import BankTransaction
from app.models.customer import Customer
from app.schemas.bank_rule import (
    BankRuleCreate,
    BankRuleList,
    BankRuleResponse,
    BankRuleUpdate,
    ReorderRequest,
)

router = APIRouter(prefix="/bank-rules", tags=["bank-rules"])


def _rule_to_response(rule: BankRule, db: Session | None = None) -> BankRuleResponse:
    """Convert a BankRule ORM object to a response, parsing JSON conditions."""
    customer_name: str | None = None
    cid = getattr(rule, "customer_id", None)
    if cid and db:
        cust = db.query(Customer).filter(Customer.id == cid, Customer.company_id == DEFAULT_COMPANY_ID).first()
        if cust:
            customer_name = cust.display_name
    data = {
        "id": rule.id,
        "company_id": rule.company_id,
        "name": rule.name,
        "priority": rule.priority,
        "money_direction": rule.money_direction,
        "account_id": rule.account_id,
        "match_logic": rule.match_logic,
        "conditions": json.loads(rule.conditions) if rule.conditions else [],
        "transaction_type": rule.transaction_type,
        "category": rule.category,
        "category_account_id": rule.category_account_id,
        "payee_name": rule.payee_name,
        "payee_id": rule.payee_id,
        "product_service": rule.product_service,
        "customer_id": cid,
        "customer_name": customer_name,
        "split_by": rule.split_by,
        "split_lines": json.loads(rule.split_lines) if rule.split_lines else None,
        "action_mode": getattr(rule, "action_mode", "assign") or "assign",
        "auto_add": rule.auto_add,
        "is_active": rule.is_active,
        "created_at": rule.created_at,
        "updated_at": rule.updated_at,
    }
    return BankRuleResponse(**data)


@router.get("", response_model=BankRuleList)
def list_bank_rules(
    status: str | None = Query(None, description="active|inactive"),
    account_id: int | None = None,
    search: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=300),
    db: Session = DbSession,
) -> BankRuleList:
    """List bank rules ordered by priority."""
    query = db.query(BankRule).filter(BankRule.company_id == DEFAULT_COMPANY_ID)

    if status == "active":
        query = query.filter(BankRule.is_active.is_(True))
    elif status == "inactive":
        query = query.filter(BankRule.is_active.is_(False))
    if account_id is not None:
        query = query.filter(
            (BankRule.account_id == account_id) | (BankRule.account_id.is_(None))
        )
    if search:
        term = f"%{search}%"
        query = query.filter(
            BankRule.name.ilike(term) | BankRule.conditions.ilike(term)
        )

    total = query.count()
    rules = (
        query.order_by(BankRule.priority.asc(), BankRule.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return BankRuleList(rules=[_rule_to_response(r, db) for r in rules], total=total)


@router.post("", response_model=BankRuleResponse, status_code=201)
def create_bank_rule(
    body: BankRuleCreate, db: Session = DbSession
) -> BankRuleResponse:
    """Create a new bank rule with auto-assigned priority."""
    max_priority = (
        db.query(BankRule.priority)
        .filter(BankRule.company_id == DEFAULT_COMPANY_ID)
        .order_by(BankRule.priority.desc())
        .first()
    )
    next_priority = (max_priority[0] + 1) if max_priority else 1

    conditions_json = json.dumps(
        [c.model_dump() for c in body.conditions]
    )

    split_lines_json = (
        json.dumps([sl.model_dump() for sl in body.split_lines])
        if body.split_lines
        else None
    )

    if body.customer_id is not None:
        cust = db.query(Customer).filter(Customer.id == body.customer_id, Customer.company_id == DEFAULT_COMPANY_ID).first()
        if not cust:
            raise HTTPException(status_code=400, detail="Customer not found")

    rule = BankRule(
        company_id=DEFAULT_COMPANY_ID,
        name=body.name,
        priority=next_priority,
        money_direction=body.money_direction,
        account_id=body.account_id,
        match_logic=body.match_logic,
        conditions=conditions_json,
        transaction_type=body.transaction_type,
        category=body.category,
        category_account_id=body.category_account_id,
        payee_name=body.payee_name,
        payee_id=body.payee_id,
        product_service=body.product_service,
        customer_id=body.customer_id,
        split_by=body.split_by,
        split_lines=split_lines_json,
        action_mode=body.action_mode,
        auto_add=body.auto_add,
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)

    db.query(BankTransaction).filter(
        BankTransaction.company_id == DEFAULT_COMPANY_ID,
        BankTransaction.status == "pending",
        BankTransaction.has_rule == True,
    ).update({
        BankTransaction.has_rule: False,
        BankTransaction.applied_rule_id: None,
        BankTransaction.category: None,
        BankTransaction.category_account_id: None,
    }, synchronize_session="fetch")
    db.commit()

    evaluate_rules_for_transactions(db, DEFAULT_COMPANY_ID)

    return _rule_to_response(rule, db)


@router.patch("/reorder", response_model=BankRuleList)
def reorder_bank_rules(
    body: ReorderRequest, db: Session = DbSession
) -> BankRuleList:
    """Reorder bank rules by setting priorities based on ordered_ids."""
    existing_ids = {
        r[0]
        for r in db.query(BankRule.id)
        .filter(BankRule.company_id == DEFAULT_COMPANY_ID)
        .all()
    }
    ordered_set = set(body.ordered_ids)
    if len(body.ordered_ids) != len(ordered_set):
        raise HTTPException(status_code=400, detail="ordered_ids contains duplicates")
    if ordered_set != existing_ids:
        raise HTTPException(
            status_code=400,
            detail="ordered_ids must contain exactly all rule IDs for this company",
        )

    rules = (
        db.query(BankRule)
        .filter(
            BankRule.id.in_(body.ordered_ids),
            BankRule.company_id == DEFAULT_COMPANY_ID,
        )
        .all()
    )
    rule_map = {r.id: r for r in rules}
    for i, rid in enumerate(body.ordered_ids, start=1):
        rule_map[rid].priority = i
    db.commit()

    all_rules = (
        db.query(BankRule)
        .filter(BankRule.company_id == DEFAULT_COMPANY_ID)
        .order_by(BankRule.priority.asc(), BankRule.id.asc())
        .all()
    )
    return BankRuleList(
        rules=[_rule_to_response(r, db) for r in all_rules], total=len(all_rules)
    )


@router.get("/{rule_id}", response_model=BankRuleResponse)
def get_bank_rule(rule_id: int, db: Session = DbSession) -> BankRuleResponse:
    """Get a single bank rule."""
    rule = (
        db.query(BankRule)
        .filter(BankRule.id == rule_id, BankRule.company_id == DEFAULT_COMPANY_ID)
        .first()
    )
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    return _rule_to_response(rule, db)


@router.patch("/{rule_id}", response_model=BankRuleResponse)
def update_bank_rule(
    rule_id: int, body: BankRuleUpdate, db: Session = DbSession
) -> BankRuleResponse:
    """Update a bank rule."""
    rule = (
        db.query(BankRule)
        .filter(BankRule.id == rule_id, BankRule.company_id == DEFAULT_COMPANY_ID)
        .first()
    )
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")

    update_data = body.model_dump(exclude_unset=True)
    if "customer_id" in update_data and update_data["customer_id"] is not None:
        cust = db.query(Customer).filter(Customer.id == update_data["customer_id"], Customer.company_id == DEFAULT_COMPANY_ID).first()
        if not cust:
            raise HTTPException(status_code=400, detail="Customer not found")
    if "conditions" in update_data and update_data["conditions"] is not None:
        update_data["conditions"] = json.dumps(
            [c if isinstance(c, dict) else c.model_dump() for c in update_data["conditions"]]
        )
    if "split_lines" in update_data:
        sl = update_data["split_lines"]
        update_data["split_lines"] = (
            json.dumps([s if isinstance(s, dict) else s.model_dump() for s in sl])
            if sl
            else None
        )

    for field, value in update_data.items():
        setattr(rule, field, value)

    db.commit()
    db.refresh(rule)

    db.query(BankTransaction).filter(
        BankTransaction.company_id == DEFAULT_COMPANY_ID,
        BankTransaction.status == "pending",
        BankTransaction.has_rule == True,
    ).update({
        BankTransaction.has_rule: False,
        BankTransaction.applied_rule_id: None,
        BankTransaction.category: None,
        BankTransaction.category_account_id: None,
    }, synchronize_session="fetch")
    db.commit()

    evaluate_rules_for_transactions(db, DEFAULT_COMPANY_ID)

    return _rule_to_response(rule, db)


@router.delete("/{rule_id}", status_code=204, response_model=None)
def delete_bank_rule(rule_id: int, db: Session = DbSession) -> None:
    """Delete a bank rule and reorder remaining priorities."""
    rule = (
        db.query(BankRule)
        .filter(BankRule.id == rule_id, BankRule.company_id == DEFAULT_COMPANY_ID)
        .first()
    )
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")

    db.delete(rule)
    db.commit()

    # Reorder remaining rules
    remaining = (
        db.query(BankRule)
        .filter(BankRule.company_id == DEFAULT_COMPANY_ID)
        .order_by(BankRule.priority.asc(), BankRule.id.asc())
        .all()
    )
    for i, r in enumerate(remaining, start=1):
        r.priority = i
    db.commit()

    db.query(BankTransaction).filter(
        BankTransaction.company_id == DEFAULT_COMPANY_ID,
        BankTransaction.status == "pending",
        BankTransaction.has_rule == True,
    ).update({
        BankTransaction.has_rule: False,
        BankTransaction.applied_rule_id: None,
        BankTransaction.category: None,
        BankTransaction.category_account_id: None,
    }, synchronize_session="fetch")
    db.commit()

    evaluate_rules_for_transactions(db, DEFAULT_COMPANY_ID)
