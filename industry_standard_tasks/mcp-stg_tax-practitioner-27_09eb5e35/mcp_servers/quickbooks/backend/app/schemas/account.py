"""Pydantic schemas for Account endpoints."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AccountBase(BaseModel):
    """Shared fields for account schemas."""

    name: str
    account_type: str
    detail_type: str | None = None
    description: str | None = None
    balance: float = 0.0
    bank_balance: float | None = None
    balance_type: str | None = None
    account_number: str | None = None
    display_name: str | None = None
    is_sub_account: bool = False
    parent_id: int | None = None
    is_active: bool = True
    is_default: bool = False
    is_bank_connected: bool = True


class AccountCreate(AccountBase):
    """Request body for creating an account."""

    pass


class AccountUpdate(BaseModel):
    """Request body for updating an account (partial)."""

    name: str | None = None
    account_type: str | None = None
    detail_type: str | None = None
    description: str | None = None
    balance: float | None = None
    bank_balance: float | None = None
    balance_type: str | None = None
    account_number: str | None = None
    display_name: str | None = None
    is_sub_account: bool | None = None
    parent_id: int | None = None
    is_active: bool | None = None
    is_bank_connected: bool | None = None


class AccountResponse(AccountBase):
    """Response schema for a single account."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    created_at: datetime | None = None
    updated_at: datetime | None = None


class AccountList(BaseModel):
    """Response schema for listing accounts."""

    accounts: list[AccountResponse]
    total: int


class AccountDisconnectResponse(BaseModel):
    """Result of disconnecting an account's bank feed."""

    account: AccountResponse
    removed_pending_transactions: int
