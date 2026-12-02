"""Pydantic schemas for the user profile API."""

from __future__ import annotations

from pydantic import BaseModel


class LicenseItem(BaseModel):
    product: str
    status: str
    capacity: str | None = None


class LinkedAccountItem(BaseModel):
    provider: str


class SessionItem(BaseModel):
    id: int
    device_name: str | None
    device_version: str | None
    os: str | None
    last_login_location: str | None
    last_login_at: str | None
    is_current: bool


class UserProfileRead(BaseModel):
    id: int
    email: str
    display_name: str
    first_name: str | None
    last_name: str | None
    phone: str | None
    phone_country_code: str | None
    phone_label: str | None
    zmail: str | None
    location: str | None
    company: str | None
    department: str | None
    job_title: str | None
    manager: str | None
    name_pronunciation: str | None
    language: str
    time_zone: str
    date_format: str
    time_format: str
    plan_type: str
    plan_label: str | None
    pmi: str
    pmi_passcode: str | None
    pmi_use_for_instant: bool
    host_key: str | None
    sign_in_email: str | None
    avatar_url: str | None = None
    avatar_initials_color: str | None
    is_account_owner: bool
    account_no: str
    direct_chat_link: str
    pmi_invite_link: str
    licenses: list[LicenseItem]
    linked_accounts: list[LinkedAccountItem]
    sessions: list[SessionItem]


class UserProfileUpdate(BaseModel):
    first_name: str | None = None
    last_name: str | None = None
    display_name: str | None = None
    name_pronunciation: str | None = None
    phone: str | None = None
    phone_country_code: str | None = None
    phone_label: str | None = None
    zmail: str | None = None
    time_zone: str | None = None
    date_format: str | None = None
    time_format: str | None = None
    pmi: str | None = None
    pmi_use_for_instant: bool | None = None
    host_key: str | None = None
    location: str | None = None
    company: str | None = None
    department: str | None = None
    job_title: str | None = None
    manager: str | None = None
