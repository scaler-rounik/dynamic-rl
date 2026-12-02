"""Shared enumerations for TaxJar domain models.

These mirror the enum values documented in the project data schema. Using
``str, enum.Enum`` keeps values JSON/DB-friendly (stored as their string value)
while giving Python-side type safety.
"""

from __future__ import annotations

import enum


class UserRole(str, enum.Enum):
    owner = "owner"
    admin = "admin"
    member = "member"
    invited = "invited"


class UserStatus(str, enum.Enum):
    active = "active"
    invited = "invited"


class LinkedAccountProvider(str, enum.Enum):
    amazon = "amazon"
    shopify = "shopify"
    magento = "magento"
    ebay = "ebay"
    etsy = "etsy"
    paypal = "paypal"
    bigcommerce = "bigcommerce"
    square = "square"
    woocommerce = "woocommerce"
    stripe = "stripe"
    ecwid = "ecwid"
    walmart = "walmart"
    squarespace = "squarespace"
    quickbooks = "quickbooks"
    netsuite = "netsuite"
    acumatica = "acumatica"
    xero = "xero"
    csv = "csv"
    api = "api"


class LinkedAccountStatus(str, enum.Enum):
    connected = "connected"
    disconnected = "disconnected"
    importing = "importing"


class FilingFrequency(str, enum.Enum):
    monthly = "monthly"
    quarterly = "quarterly"
    annually = "annually"
    semi_annual = "semi_annual"
    fiscal_annual = "fiscal_annual"
    quarterly_prepay = "quarterly_prepay"
    bimonthly = "bimonthly"


class TaxSource(str, enum.Enum):
    origin = "origin"
    destination = "destination"
    modified_origin = "modified_origin"


class TransactionType(str, enum.Enum):
    order = "order"
    refund = "refund"


class ExemptionType(str, enum.Enum):
    wholesale_resale = "wholesale_resale"
    government = "government"
    entity = "entity"
    not_exempt = "not_exempt"


class CsvImportStatus(str, enum.Enum):
    """Lifecycle of a spreadsheet (CSV) import job."""

    pending = "pending"
    processing = "processing"
    failed = "failed"
    cancelled = "cancelled"
    completed = "completed"


class FilingSource(str, enum.Enum):
    manual = "manual"
    autofile = "autofile"


class EconomicNexusStatus(str, enum.Enum):
    met = "met"
    approaching = "approaching"
    not_met = "not_met"


class PlanFamily(str, enum.Enum):
    starter = "starter"
    professional = "professional"


class BillingFrequency(str, enum.Enum):
    monthly = "monthly"
    annual = "annual"


class SubscriptionStatus(str, enum.Enum):
    trial = "trial"
    active = "active"
    canceled = "canceled"


class PlanVolumeBand(str, enum.Enum):
    b_200 = "200"
    b_500 = "500"
    b_1k = "1k"
    b_2_5k = "2.5k"
    b_5k = "5k"
    b_10k = "10k"
    b_25k = "25k"
    b_50k = "50k"


class AutofileEnrollmentStatus(str, enum.Enum):
    not_enrolled = "not_enrolled"
    pending = "pending"
    active = "active"


class BankAccountType(str, enum.Enum):
    checking = "checking"
    savings = "savings"


__all__ = [
    "UserRole",
    "UserStatus",
    "LinkedAccountProvider",
    "LinkedAccountStatus",
    "FilingFrequency",
    "TaxSource",
    "TransactionType",
    "ExemptionType",
    "CsvImportStatus",
    "FilingSource",
    "EconomicNexusStatus",
    "PlanFamily",
    "BillingFrequency",
    "SubscriptionStatus",
    "PlanVolumeBand",
    "AutofileEnrollmentStatus",
    "BankAccountType",
]
