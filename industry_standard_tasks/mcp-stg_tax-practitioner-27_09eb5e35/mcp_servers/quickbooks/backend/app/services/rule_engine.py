"""Bank rule evaluation engine.

Evaluates active bank rules against pending transactions
and applies matching rules (category, payee, auto-post).
"""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING

from sqlalchemy import and_
from sqlalchemy.orm import Session

from app.config import settings
from app.models.bank_rule import BankRule
from app.models.bank_transaction import BankTransaction

if TYPE_CHECKING:
    pass

DEFAULT_COMPANY_ID: int = getattr(settings, "default_company_id", 1)


# ── condition evaluation ────────────────────────────────────────────────

def _normalise(text: str | None) -> str:
    return (text or "").strip().lower()


def _eval_condition(cond: dict, txn: BankTransaction) -> bool:
    """Return True when a single condition matches *txn*."""
    field: str = cond.get("field", "")
    operator: str = cond.get("operator", "")
    value: str = str(cond.get("value", ""))

    # Determine the text to test against
    if field in ("description", "bank_text"):
        target = _normalise(txn.description)
    elif field == "amount":
        target = ""  # handled numerically below
    else:
        target = _normalise(txn.description)

    val_lower = value.strip().lower()

    # --- text operators ---
    if operator == "Contains":
        return val_lower in target
    if operator == "Is exactly":
        return target == val_lower
    if operator == "Doesn't contain":
        return val_lower not in target
    if operator == "Starts with":
        return target.startswith(val_lower)
    if operator == "Ends with":
        return target.endswith(val_lower)

    # --- numeric (amount) operators ---
    txn_amount = abs(txn.spent or txn.received or 0)
    try:
        cmp_val = float(value)
    except (ValueError, TypeError):
        cmp_val = 0.0

    if operator == "Is less than":
        return txn_amount < cmp_val
    if operator == "Is greater than":
        return txn_amount > cmp_val
    if operator == "Is exactly" and field == "amount":
        return abs(txn_amount - cmp_val) < 0.01
    if operator == "Is between":
        nums = re.findall(r"-?\d+(?:\.\d+)?", value)
        if len(nums) >= 2:
            try:
                lo, hi = float(nums[0]), float(nums[1])
                return lo <= txn_amount <= hi
            except (ValueError, TypeError):
                pass
        return False

    return False


def _rule_matches(rule: BankRule, txn: BankTransaction) -> bool:
    """Return True when *rule* matches *txn*."""

    # 1. money direction
    if rule.money_direction == "money_out" and not (txn.spent and txn.spent > 0):
        return False
    if rule.money_direction == "money_in" and not (txn.received and txn.received > 0):
        return False

    # 2. account filter (null means all accounts)
    if rule.account_id is not None and rule.account_id != txn.account_id:
        return False

    # 3. conditions
    try:
        conditions: list[dict] = json.loads(rule.conditions) if rule.conditions else []
    except (json.JSONDecodeError, TypeError):
        conditions = []

    if not conditions:
        return True  # no conditions → matches everything in the direction

    results = [_eval_condition(c, txn) for c in conditions]

    if rule.match_logic == "any":
        return any(results)
    return all(results)  # default "all"


# ── public API ──────────────────────────────────────────────────────────

def evaluate_rules_for_transactions(
    db: Session,
    company_id: int = DEFAULT_COMPANY_ID,
) -> int:
    """Evaluate all active rules against un-ruled pending transactions.

    Returns the number of transactions that were updated.
    """
    # Fetch active rules in priority order
    rules: list[BankRule] = (
        db.query(BankRule)
        .filter(
            and_(
                BankRule.company_id == company_id,
                BankRule.is_active == True,  # noqa: E712
            )
        )
        .order_by(BankRule.priority.asc())
        .all()
    )

    if not rules:
        return 0

    # Fetch pending transactions that have NOT yet been ruled
    pending: list[BankTransaction] = (
        db.query(BankTransaction)
        .filter(
            and_(
                BankTransaction.company_id == company_id,
                BankTransaction.status == "pending",
                BankTransaction.has_rule == False,  # noqa: E712
            )
        )
        .all()
    )

    if not pending:
        return 0

    updated = 0

    for txn in pending:
        for rule in rules:
            if _rule_matches(rule, txn):
                # Apply rule fields
                txn.has_rule = True
                txn.applied_rule_id = rule.id

                if rule.category:
                    txn.category = rule.category
                if rule.category_account_id:
                    txn.category_account_id = rule.category_account_id
                if rule.payee_name:
                    txn.payee_name = rule.payee_name

                # Auto-add → post immediately
                if rule.auto_add:
                    txn.status = "posted"

                # Exclude mode
                if rule.action_mode == "exclude":
                    txn.status = "excluded"

                updated += 1
                break  # first-match-wins by priority

    if updated:
        db.commit()

    return updated
