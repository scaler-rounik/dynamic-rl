"""Pydantic schemas for Account Register endpoints."""

from pydantic import BaseModel


class RegisterEntry(BaseModel):
    """A single row in the bank register."""

    id: int
    transaction_id: int | None = None
    date: str
    ref_no: str | None = None
    txn_type: str
    payee: str | None = None
    account: str | None = None
    memo: str | None = None
    payment: float | None = None
    deposit: float | None = None
    due_date: str | None = None
    is_reconciled: bool = False
    balance: float = 0.0


class RegisterEntryDetail(BaseModel):
    """Full detail for a single register transaction."""

    id: int
    date: str
    ref_no: str | None = None
    txn_type: str
    payee: str | None = None
    account: str | None = None
    memo: str | None = None
    payment: float | None = None
    deposit: float | None = None
    is_reconciled: bool = False
    account_id: int
    account_name: str
    created_at: str | None = None


class RegisterTransactionUpdate(BaseModel):
    """Partial update schema for a register transaction."""

    date: str | None = None
    ref_no: str | None = None
    payee: str | None = None
    #: Distribution account shown in the register's Account column.
    account_name: str | None = None
    memo: str | None = None
    payment: float | None = None
    deposit: float | None = None


class RegisterResponse(BaseModel):
    """Response schema for a bank register."""

    account_id: int
    account_name: str
    account_type: str
    bank_balance: float
    ending_balance: float
    entries: list[RegisterEntry]
    total: int
