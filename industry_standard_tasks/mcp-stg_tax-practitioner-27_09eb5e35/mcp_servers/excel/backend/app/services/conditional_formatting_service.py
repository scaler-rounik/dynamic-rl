"""Service layer for Conditional Formatting Rule operations."""

import json

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.models.conditional_formatting import ConditionalFormattingRule
from app.schemas.conditional_formatting import (
    ConditionalFormattingRuleCreate,
    ConditionalFormattingRuleUpdate,
)


def get_rules_by_sheet(
    db: Session,
    sheet_id: str,
) -> tuple[list[ConditionalFormattingRule], int]:
    """Get all conditional formatting rules for a sheet, ordered by priority."""
    base_filter = ConditionalFormattingRule.sheet_id == sheet_id

    total: int = db.execute(
        select(func.count()).select_from(ConditionalFormattingRule).where(base_filter)
    ).scalar_one()

    stmt = (
        select(ConditionalFormattingRule)
        .where(base_filter)
        .order_by(ConditionalFormattingRule.priority)
    )
    rules: list[ConditionalFormattingRule] = list(db.execute(stmt).scalars().all())

    return rules, total


def get_rule(db: Session, rule_id: int) -> ConditionalFormattingRule | None:
    """Get a conditional formatting rule by ID."""
    stmt = select(ConditionalFormattingRule).where(ConditionalFormattingRule.id == rule_id)
    return db.execute(stmt).scalar_one_or_none()


def create_rule(
    db: Session,
    sheet_id: str,
    data: ConditionalFormattingRuleCreate,
) -> ConditionalFormattingRule:
    """Create a new conditional formatting rule."""
    # Auto-assign next priority if not specified
    priority: int = data.priority if data.priority is not None else _assign_top_priority(db, sheet_id)

    rule = ConditionalFormattingRule(
        sheet_id=sheet_id,
        rule_type=data.rule_type,
        operator=data.operator,
        values=json.dumps(data.values) if data.values is not None else None,
        ranges=data.ranges,
        format_style=json.dumps(data.format_style.model_dump(exclude_none=True)),
        priority=priority,
        stop_if_true=data.stop_if_true,
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return rule


def update_rule(
    db: Session,
    rule_id: int,
    data: ConditionalFormattingRuleUpdate,
) -> ConditionalFormattingRule | None:
    """Update a conditional formatting rule."""
    rule: ConditionalFormattingRule | None = get_rule(db, rule_id)
    if not rule:
        return None

    if data.rule_type is not None:
        rule.rule_type = data.rule_type
    if data.operator is not None:
        rule.operator = data.operator
    if data.values is not None:
        rule.values = json.dumps(data.values)
    if data.ranges is not None:
        rule.ranges = data.ranges
    if data.format_style is not None:
        rule.format_style = json.dumps(data.format_style.model_dump(exclude_none=True))
    if data.priority is not None:
        rule.priority = data.priority
    if data.stop_if_true is not None:
        rule.stop_if_true = data.stop_if_true
    if data.enabled is not None:
        rule.enabled = data.enabled

    db.commit()
    db.refresh(rule)
    return rule


def delete_rule(db: Session, rule_id: int) -> bool:
    """Delete a conditional formatting rule."""
    rule: ConditionalFormattingRule | None = get_rule(db, rule_id)
    if not rule:
        return False

    db.delete(rule)
    db.commit()
    return True


def reorder_rules(
    db: Session,
    sheet_id: str,
    rule_ids: list[int],
) -> list[ConditionalFormattingRule]:
    """Reorder conditional formatting rules by reassigning priorities."""
    rules_map: dict[int, ConditionalFormattingRule] = {}
    for rule_id in rule_ids:
        rule: ConditionalFormattingRule | None = get_rule(db, rule_id)
        if rule and rule.sheet_id == sheet_id:
            rules_map[rule_id] = rule

    # Assign priorities based on order in the list
    for idx, rule_id in enumerate(rule_ids):
        if rule_id in rules_map:
            rules_map[rule_id].priority = idx + 1

    db.commit()

    # Refresh and return in order
    ordered_rules: list[ConditionalFormattingRule] = []
    for rule_id in rule_ids:
        if rule_id in rules_map:
            db.refresh(rules_map[rule_id])
            ordered_rules.append(rules_map[rule_id])

    return ordered_rules


def delete_all_rules_for_sheet(db: Session, sheet_id: str) -> int:
    """Delete all conditional formatting rules for a sheet. Returns count deleted."""
    result = db.execute(
        delete(ConditionalFormattingRule).where(
            ConditionalFormattingRule.sheet_id == sheet_id
        )
    )
    db.commit()
    deleted_count: int = result.rowcount
    return deleted_count


def _assign_top_priority(db: Session, sheet_id: str) -> int:
    """Bump all existing rules' priorities up by 1 and return 1 for the new rule.

    In Excel, the most recently created rule has the highest precedence
    (lowest priority number). This mirrors that behavior.
    """
    db.execute(
        update(ConditionalFormattingRule)
        .where(ConditionalFormattingRule.sheet_id == sheet_id)
        .values(priority=ConditionalFormattingRule.priority + 1)
    )
    return 1
