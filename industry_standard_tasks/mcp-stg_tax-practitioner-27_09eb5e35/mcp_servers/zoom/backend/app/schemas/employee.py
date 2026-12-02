"""Pydantic schemas for the employees (invitee directory) API."""

from __future__ import annotations

import re

from pydantic import BaseModel, field_validator

_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


class EmployeeRead(BaseModel):
    id: int
    name: str
    email: str
    avatarInitial: str
    avatarColor: str


class InviteeRef(BaseModel):
    """Persisted form of a meeting invitee — name, email, color tag."""

    name: str
    email: str
    avatarColor: str

    @field_validator("email")
    @classmethod
    def _email_is_valid(cls, v: str) -> str:
        normalized = v.strip().lower()
        if not normalized or not _EMAIL_RE.match(normalized):
            raise ValueError(f"invalid email address: {v!r}")
        return normalized
