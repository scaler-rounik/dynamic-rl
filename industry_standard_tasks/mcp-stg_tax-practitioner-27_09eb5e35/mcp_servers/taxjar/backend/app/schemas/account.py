"""Pydantic schemas for the account settings endpoints."""

from __future__ import annotations

from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, field_validator

FrequencyLiteral = Literal[
    "monthly",
    "quarterly",
    "annually",
    "semi_annual",
    "fiscal_annual",
    "quarterly_prepay",
    "bimonthly",
]


class AccountNexusStateSchema(BaseModel):
    state_code: str
    state_name: str
    has_nexus: bool
    established_on: Optional[date]
    filing_frequency: Optional[FrequencyLiteral]
    api_enabled: bool


class AccountStatesResponse(BaseModel):
    pending_enrollment: list[AccountNexusStateSchema]
    not_enrolled: list[AccountNexusStateSchema]


class FrequencyOptionSchema(BaseModel):
    id: int
    label: str


class AvailableStateSchema(BaseModel):
    district_id: int
    state_code: str
    state_name: str
    default_freight_taxability: Literal["exempt", "taxable"]
    # The State Assigned Payment Schedule options are per-state; each state
    # exposes its own ordered subset (matches the reference /frequencies call).
    frequencies: list[FrequencyOptionSchema]


class NewStateOptionsResponse(BaseModel):
    available_states: list[AvailableStateSchema]
    # Default options shown before a state is selected (reference behaviour).
    frequencies: list[FrequencyOptionSchema]


class CreateStateRequest(BaseModel):
    district_id: int
    sole_frequency_id: int
    business_name: Optional[str] = None
    state_tax_id: Optional[str] = None
    nexus_established: Optional[date] = None
    freight_taxability: Optional[Literal["exempt", "taxable"]] = None
    calculate_sales_tax: bool = True


class AddressSchema(BaseModel):
    street1: Optional[str]
    street2: Optional[str]
    city: str
    state: str
    zip: str
    country: str


class AccountProfileResponse(BaseModel):
    email: str
    first_name: str
    last_name: str
    business_name: str
    federal_tax_id: Optional[str]
    shipping_address: Optional[AddressSchema]
    billing_address: Optional[AddressSchema]


class UpdateAddressRequest(BaseModel):
    street1: Optional[str] = None
    street2: Optional[str] = None
    city: str
    state: str
    zip: str
    country: str = "US"


class UpdateAccountProfileRequest(BaseModel):
    email: str
    first_name: str
    last_name: str
    business_name: str
    federal_tax_id: Optional[str] = None
    shipping_address: UpdateAddressRequest
    billing_address: UpdateAddressRequest


class AccountUserSchema(BaseModel):
    id: int
    name: str
    email: str
    role: str
    status: str


class InviteUserRequest(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    email: str
    role: Literal["admin", "member"] = "member"


class NotificationPreferencesResponse(BaseModel):
    due_date_reminders: bool
    linked_account_disconnect: bool


class UpdateNotificationPreferencesRequest(BaseModel):
    due_date_reminders: bool
    linked_account_disconnect: bool


class StateSettingsResponse(BaseModel):
    """Per-state overview screen (registration + advanced calc + location)."""

    state_code: str
    state_name: str
    tax_source: Literal["origin", "destination", "modified_origin"]
    # AutoFile enrollment: None -> show the enrollment ask; otherwise the card.
    autofile_status: Optional[Literal["pending", "active"]]
    autofile_enrolled_on: Optional[date]
    cost_per_filing: float

    # Registration information (None -> "…not established/set yet").
    payment_schedule: Optional[FrequencyLiteral]
    # Ordered per-state payment-schedule options offered by the "New payment
    # schedule" select (same subset the Add State form uses, in display order).
    payment_schedule_options: list[FrequencyLiteral]
    # A future payment-schedule change already scheduled by the user.
    scheduled_frequency: Optional[FrequencyLiteral]
    scheduled_frequency_on: Optional[date]
    business_name: Optional[str]
    # Pending scheduled business-name change (null when none scheduled).
    scheduled_business_name: Optional[str]
    scheduled_business_name_on: Optional[date]
    nexus_established: Optional[date]
    # Set when nexus was removed -> overview shows the removed state + Reinstate.
    nexus_removed_on: Optional[date]
    # The reason recorded when nexus was removed (null when active).
    nexus_removal_reason: Optional[str]
    license_type: Optional[str]
    license_effective_on: Optional[date]
    state_tax_id: Optional[str]

    # Advanced calculation settings.
    api_enabled: bool
    shipping_taxable: bool
    # Pending scheduled freight-taxability change (null when none scheduled).
    scheduled_shipping_taxable: Optional[bool]
    scheduled_shipping_taxable_on: Optional[date]
    default_freight_taxability: Literal["exempt", "taxable"]
    # Origin-based states lock API calcs and hide the sourcing/freight rows.
    api_editable: bool
    show_sourcing_freight: bool

    # Location (primary nexus address).
    nexus_address: Optional[AddressSchema]


class UpdateStateSettingRequest(BaseModel):
    """Single-field update from an Edit <setting> screen."""

    payment_schedule: Optional[FrequencyLiteral] = None
    # Effective date for a payment-schedule change → stored as a scheduled change.
    payment_schedule_effective_on: Optional[date] = None
    # Set true from the "Delete scheduled change" action to clear a pending change.
    clear_scheduled_frequency: bool = False
    business_name: Optional[str] = None
    # Effective date for a business-name change → stored as a scheduled change.
    business_name_effective_on: Optional[date] = None
    nexus_established: Optional[date] = None
    # Set true to clear the nexus-established date (saving the field empty).
    clear_nexus_established: bool = False
    license_type: Optional[str] = None
    license_effective_on: Optional[date] = None
    # Set true to clear the license effective date (saving the field empty).
    clear_license_effective_on: bool = False
    state_tax_id: Optional[str] = None
    api_enabled: Optional[bool] = None
    tax_source: Optional[Literal["origin", "destination", "modified_origin"]] = None
    shipping_taxable: Optional[bool] = None
    # Effective date for a freight-taxability change → stored as a scheduled change.
    shipping_taxable_effective_on: Optional[date] = None
    nexus_address: Optional[UpdateAddressRequest] = None

    @field_validator(
        "payment_schedule_effective_on",
        "business_name_effective_on",
        "shipping_taxable_effective_on",
        "nexus_established",
        "license_effective_on",
        mode="before",
    )
    @classmethod
    def _blank_date_to_none(cls, v: object) -> object:
        # Tolerate an empty-string date from the client (e.g. an empty effective
        # date submitted as "") by coercing it to None instead of 422-ing.
        if isinstance(v, str) and v.strip() == "":
            return None
        return v


class RemoveNexusRequest(BaseModel):
    """Request from the Remove Nexus screen."""

    # The dropdown's selected primary reason for removing nexus.
    reason: str
