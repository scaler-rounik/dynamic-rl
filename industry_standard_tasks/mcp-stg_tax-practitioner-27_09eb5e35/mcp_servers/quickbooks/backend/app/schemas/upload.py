"""Pydantic schemas for the generic file-upload endpoint."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

# Record types that accept attachments. Mirrors the backend ALLOWED_FOLDERS
# allowlist and the frontend `UploadFolder` union — a bad folder is rejected
# at validation time (422) instead of reaching the filesystem.
UploadFolder = Literal[
    "InvoiceAttachment",
    "EstimateAttachment",
    "CreditMemoAttachment",
    "SalesReceiptAttachment",
    "ExpenseAttachment",
    "BillAttachment",
]


class UploadFileRequest(BaseModel):
    """Upload a file as a base64 data-URL into a known attachments folder."""

    # data:<mime>;base64,<...>
    data_url: str
    # Target attachments folder (validated server-side against the allowlist).
    folder: UploadFolder = "InvoiceAttachment"
    # Original filename — used to pick a safe extension for non-image documents.
    filename: str | None = None


class UploadFileResponse(BaseModel):
    """Served path + metadata of the stored file."""

    url: str
    name: str | None = None
    size: int
