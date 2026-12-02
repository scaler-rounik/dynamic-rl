"""Pydantic schemas for BankRule CRUD."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class BankRuleCondition(BaseModel):
    field: Literal["description", "bank_text", "amount"]
    operator: str
    value: str


class BankRuleSplitLine(BaseModel):
    value: float | None = None
    category: str
    category_account_id: int | None = None


class BankRuleResponse(BaseModel):
    id: int
    company_id: int
    name: str
    priority: int
    money_direction: Literal["money_in", "money_out"]
    account_id: int | None = None
    match_logic: Literal["all", "any"] = "all"
    conditions: list[BankRuleCondition] = []
    transaction_type: str | None = None
    category: str | None = None
    category_account_id: int | None = None
    payee_name: str | None = None
    payee_id: int | None = None
    product_service: str | None = None
    customer_id: int | None = None
    customer_name: str | None = None
    split_by: str | None = None
    split_lines: list[BankRuleSplitLine] | None = None
    action_mode: Literal["assign", "exclude"] = "assign"
    auto_add: bool = False
    is_active: bool = True
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class BankRuleCreate(BaseModel):
    name: str = Field(max_length=255)
    money_direction: Literal["money_in", "money_out"] = "money_out"
    account_id: int | None = None
    match_logic: Literal["all", "any"] = "all"
    conditions: list[BankRuleCondition] = []
    transaction_type: str | None = None
    category: str | None = None
    category_account_id: int | None = None
    payee_name: str | None = None
    payee_id: int | None = None
    product_service: str | None = None
    customer_id: int | None = None
    split_by: str | None = None
    split_lines: list[BankRuleSplitLine] | None = None
    action_mode: Literal["assign", "exclude"] = "assign"
    auto_add: bool = False


class BankRuleUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=255)
    money_direction: Literal["money_in", "money_out"] | None = None
    account_id: int | None = None
    match_logic: Literal["all", "any"] | None = None
    conditions: list[BankRuleCondition] | None = None
    transaction_type: str | None = None
    category: str | None = None
    category_account_id: int | None = None
    payee_name: str | None = None
    payee_id: int | None = None
    product_service: str | None = None
    customer_id: int | None = None
    split_by: str | None = None
    split_lines: list[BankRuleSplitLine] | None = None
    action_mode: Literal["assign", "exclude"] | None = None
    auto_add: bool | None = None
    is_active: bool | None = None


class BankRuleList(BaseModel):
    rules: list[BankRuleResponse]
    total: int


class ReorderRequest(BaseModel):
    ordered_ids: list[int]
