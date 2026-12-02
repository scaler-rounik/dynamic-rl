"""Pydantic schemas for Mail Rules API."""

from datetime import datetime

from pydantic import BaseModel, Field


class RuleCondition(BaseModel):
    """Schema for a rule condition."""

    id: str
    value: str = Field(default="")
    input: str = Field(default="")
    flagValue: str = Field(default="")


class RuleAction(BaseModel):
    """Schema for a rule action."""

    id: str
    value: str = Field(default="")
    folder: str = Field(default="")
    route: str = Field(default="")


class MailRuleCreate(BaseModel):
    """Schema for creating a new mail rule."""

    name: str = Field(..., min_length=1, max_length=320)
    conditions: list[RuleCondition] = Field(default_factory=list)
    actions: list[RuleAction] = Field(default_factory=list)
    exceptions: list[RuleCondition] | None = Field(default=None)
    stop_processing: bool = Field(default=True)


class MailRuleUpdate(BaseModel):
    """Schema for updating an existing mail rule."""

    name: str | None = Field(default=None, min_length=1, max_length=320)
    enabled: bool | None = Field(default=None)
    conditions: list[RuleCondition] | None = Field(default=None)
    actions: list[RuleAction] | None = Field(default=None)
    exceptions: list[RuleCondition] | None = Field(default=None)
    stop_processing: bool | None = Field(default=None)


class MailRuleToggle(BaseModel):
    """Schema for toggling a mail rule's enabled state."""

    enabled: bool


class MailRuleResponse(BaseModel):
    """Schema for mail rule response."""

    id: int
    name: str
    enabled: bool
    conditions: list[RuleCondition]
    actions: list[RuleAction]
    exceptions: list[RuleCondition] | None
    stop_processing: bool
    order: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
