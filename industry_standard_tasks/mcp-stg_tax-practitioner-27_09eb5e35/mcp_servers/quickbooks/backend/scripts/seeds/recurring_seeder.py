"""Seeders for recurring transactions and bank rules.

Extracted from quickbooks_seed.py to keep files under 800 lines.
"""

from __future__ import annotations

import json

from sqlalchemy.orm import Session

from scripts.seeds.quickbooks_seed import load_json


# ---------------------------------------------------------------------------
# Recurring Transactions
# ---------------------------------------------------------------------------

def seed_recurring_transactions(db: Session, company_id: int) -> None:
    """Seed recurring transactions from recurring_transactions.json."""
    from app.models.recurring_transaction import RecurringTransaction

    existing_count = (
        db.query(RecurringTransaction)
        .filter(RecurringTransaction.company_id == company_id)
        .count()
    )
    if existing_count > 0:
        print(f"    Recurring transactions already seeded ({existing_count}), skipping")
        return

    data = load_json("recurring_transactions.json")
    if not data:
        return

    items = data if isinstance(data, list) else data.get("recurring_transactions", [])

    count = 0
    for row in items:
        template_name = row.get("templateName", "").strip()
        if not template_name:
            continue
        amount_str = row.get("amount", "0")
        try:
            amount = float(amount_str)
        except (ValueError, TypeError):
            amount = 0.0

        rt = RecurringTransaction(
            company_id=company_id,
            template_name=template_name,
            type=row.get("type", "Scheduled"),
            txn_type=row.get("txnType", "Bill"),
            interval=row.get("interval", "Every Month"),
            previous_date=row.get("previousDate") or None,
            next_date=row.get("nextDate") or None,
            customer_vendor=row.get("customerVendor") or None,
            amount=amount,
        )
        db.add(rt)
        count += 1

    db.flush()
    print(f"    Seeded {count} recurring transactions")


# ---------------------------------------------------------------------------
# Bank Rules
# ---------------------------------------------------------------------------

def seed_bank_rules(db: Session, company_id: int) -> int:
    """Seed sample bank rules matching QBO test drive data."""
    from app.models.bank_rule import BankRule

    existing = db.query(BankRule).filter(BankRule.company_id == company_id).count()
    if existing > 0:
        print(f"    Bank rules already seeded ({existing}), skipping")
        return 0

    rules_data = [
        {
            "name": "Office Supplies Rule",
            "priority": 1,
            "money_direction": "money_out",
            "account_id": None,
            "match_logic": "all",
            "conditions": json.dumps([{"field": "description", "operator": "Contains", "value": "Books By Bessie"}]),
            "transaction_type": "Expense",
            "category": "Advertising",
            "payee_name": "Books by Bessie",
            # auto_add off: the rule pre-fills the category but leaves the transaction
            # in the For review (pending) tab with a RULE badge, so it can be confirmed.
            "auto_add": False,
            "is_active": True,
        },
        {
            "name": "Pam Seitz Payments",
            "priority": 2,
            "money_direction": "money_in",
            "account_id": None,
            "match_logic": "all",
            "conditions": json.dumps([{"field": "bank_text", "operator": "Is exactly", "value": "Pam Seitz"}]),
            "transaction_type": "Deposit",
            "category": "Design income",
            "product_service": "Design:Fountain",
            "auto_add": False,
            "is_active": True,
        },
        {
            "name": "Insurance Payments",
            "priority": 3,
            "money_direction": "money_out",
            "account_id": None,
            "match_logic": "any",
            "conditions": json.dumps([
                {"field": "description", "operator": "Contains", "value": "Insurance"},
                {"field": "description", "operator": "Contains", "value": "Brosnahan"},
            ]),
            "transaction_type": "Expense",
            "category": "Insurance",
            "payee_name": "Brosnahan Insurance Agency",
            "auto_add": False,
            "is_active": True,
        },
        {
            "name": "Rental Equipment",
            "priority": 4,
            "money_direction": "money_out",
            "account_id": None,
            "match_logic": "all",
            "conditions": json.dumps([
                {"field": "description", "operator": "Contains", "value": "A Rental"},
                {"field": "amount", "operator": "Is greater than", "value": "500"},
            ]),
            "transaction_type": "Expense",
            "category": "Equipment Rental",
            "auto_add": False,
            "is_active": True,
        },
        {
            "name": "Hicks Hardware",
            "priority": 5,
            "money_direction": "money_out",
            "account_id": None,
            "match_logic": "all",
            "conditions": json.dumps([{"field": "bank_text", "operator": "Contains", "value": "Hicks"}]),
            "transaction_type": "Check",
            "category": "Job Supplies",
            "payee_name": "Hicks Hardware",
            "auto_add": True,
            "is_active": True,
        },
    ]
    for r in rules_data:
        db.add(BankRule(company_id=company_id, **r))
    db.flush()
    return len(rules_data)
