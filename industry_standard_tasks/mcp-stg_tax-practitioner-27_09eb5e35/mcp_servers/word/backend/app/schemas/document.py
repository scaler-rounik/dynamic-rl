"""Pydantic schemas for Document API."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class OwnerInfo(BaseModel):
    """Basic owner information for documents."""

    id: int
    name: str | None
    email: str

    class Config:
        from_attributes = True


class HeaderFooterContent(BaseModel):
    """Schema for header/footer content (JSON from TipTap editor).

    Supports different content for different page types in the document.
    """

    default: Optional[dict] = Field(
        None,
        description="Default header/footer content in TipTap JSON format. "
        "Applied to all pages unless overridden by page-specific content.",
    )
    first_page: Optional[dict] = Field(
        None,
        description="Header/footer content for the first page only. "
        "Requires 'different_first_page' to be enabled.",
    )
    odd_page: Optional[dict] = Field(
        None,
        description="Header/footer content for odd-numbered pages. "
        "Requires 'different_odd_even' to be enabled.",
    )
    even_page: Optional[dict] = Field(
        None,
        description="Header/footer content for even-numbered pages. "
        "Requires 'different_odd_even' to be enabled.",
    )


class DocumentSettings(BaseModel):
    """Schema for document layout and page settings.

    All fields are optional for partial updates. Settings control the visual
    appearance and layout of the document pages.
    """

    # Page size
    page_width: Optional[str] = Field(
        None,
        description="Page width with unit (e.g., '8.5in', '210mm'). "
        "Common values: '8.5in' (Letter), '210mm' (A4).",
        examples=["8.5in", "210mm"],
    )
    page_height: Optional[str] = Field(
        None,
        description="Page height with unit (e.g., '11in', '297mm'). "
        "Common values: '11in' (Letter), '297mm' (A4).",
        examples=["11in", "297mm"],
    )
    page_size_name: Optional[str] = Field(
        None,
        description="Named page size preset.",
        examples=["Letter", "A4", "Legal", "Tabloid"],
    )

    # Margins
    margin_top: Optional[str] = Field(
        None,
        description="Top margin with unit. Default is typically '1in'.",
        examples=["1in", "25mm", "72pt"],
    )
    margin_bottom: Optional[str] = Field(
        None,
        description="Bottom margin with unit. Default is typically '1in'.",
        examples=["1in", "25mm", "72pt"],
    )
    margin_left: Optional[str] = Field(
        None,
        description="Left margin with unit. Default is typically '1in'.",
        examples=["1in", "25mm", "72pt"],
    )
    margin_right: Optional[str] = Field(
        None,
        description="Right margin with unit. Default is typically '1in'.",
        examples=["1in", "25mm", "72pt"],
    )

    # Orientation
    orientation: Optional[str] = Field(
        None,
        description="Page orientation. Affects how page dimensions are interpreted.",
        examples=["portrait", "landscape"],
    )

    # Columns
    columns: Optional[int] = Field(
        None,
        description="Number of text columns per page.",
        ge=1,
        le=3,
        examples=[1, 2, 3],
    )
    column_spacing: Optional[str] = Field(
        None,
        description="Space between columns when using multi-column layout.",
        examples=["0.5in", "12mm"],
    )

    # Page color
    page_color: Optional[str] = Field(
        None,
        description="Page background color in hex format.",
        examples=["#ffffff", "#f5f5f5"],
    )

    # Page border
    page_border_style: Optional[str] = Field(
        None,
        description="Border style - which sides have borders.",
        examples=["Box", "Bottom", "Top", "Left", "Right", "None"],
    )
    page_border_weight: Optional[str] = Field(
        None,
        description="Border thickness.",
        examples=["1pt", "2px", "0.5mm"],
    )
    page_border_line_style: Optional[str] = Field(
        None,
        description="Border line pattern.",
        examples=["solid", "dashed", "dotted", "double"],
    )
    page_border_color: Optional[str] = Field(
        None,
        description="Border color in hex format.",
        examples=["#000000", "#cccccc"],
    )

    # Line Numbers
    line_number_mode: Optional[str] = Field(
        None,
        description="Line numbering mode for the document.",
        examples=["None", "Continuous", "RestartEachPage"],
    )

    # Header and Footer
    header_content: Optional[HeaderFooterContent] = Field(
        None,
        description="Header content configuration for different page types.",
    )
    footer_content: Optional[HeaderFooterContent] = Field(
        None,
        description="Footer content configuration for different page types.",
    )
    different_first_page: Optional[bool] = Field(
        None,
        description="Enable different header/footer for the first page.",
    )
    different_odd_even: Optional[bool] = Field(
        None,
        description="Enable different headers/footers for odd and even pages.",
    )
    header_active: Optional[bool] = Field(
        None,
        description="Whether the header is visible/active.",
    )
    footer_active: Optional[bool] = Field(
        None,
        description="Whether the footer is visible/active.",
    )


class DocumentBase(BaseModel):
    """Base document schema with common fields."""

    title: str | None = Field(
        None,
        description="Document title displayed in the document list and header.",
        max_length=512,
        examples=["Quarterly Report Q4 2025", "Meeting Notes"],
    )
    folder_id: int | None = Field(
        None,
        description="ID of the folder containing this document. "
        "Null means document is at root level.",
        examples=[1, None],
    )
    metadata_: str | None = Field(
        None,
        description="Document metadata as JSON string. Contains settings, "
        "page configuration, and other document-level data.",
        alias="metadata",
    )


class DocumentCreate(DocumentBase):
    """Schema for creating a new document.

    Only owner_id is required. Other fields default to sensible values.
    """

    owner_id: int = Field(
        ...,
        description="ID of the user who owns this document. "
        "Owner has full permissions including delete and share.",
        examples=[1],
    )


class DocumentUpdate(BaseModel):
    """Schema for updating an existing document.

    All fields are optional - only provided fields will be updated.
    """

    title: str | None = Field(
        None,
        description="New document title.",
        max_length=512,
    )
    folder_id: int | None = Field(
        None,
        description="Move document to a different folder. " "Set to null to move to root level.",
    )
    metadata_: str | None = Field(
        None,
        description="Updated metadata JSON string.",
        # Note: No alias - DocumentUpdate is for internal use only
    )
    is_deleted: bool | None = Field(
        None,
        description="Soft delete flag. Use dedicated delete/restore endpoints instead.",
    )


class DocumentResponse(BaseModel):
    """Schema for document response.

    Contains all document metadata without the actual content blocks.
    """

    id: int = Field(
        ...,
        description="Unique document identifier.",
        examples=[1],
    )
    title: str | None = Field(
        None,
        description="Document title.",
        examples=["My Document"],
    )
    owner_id: int = Field(
        ...,
        description="ID of the document owner.",
        examples=[1],
    )
    owner: OwnerInfo | None = Field(
        None,
        description="Owner information (name, email).",
    )
    folder_id: int | None = Field(
        None,
        description="ID of the containing folder, or null for root level.",
    )
    metadata_: str | None = Field(
        None,
        description="Document metadata as JSON string.",
        serialization_alias="metadata",
    )
    created_at: datetime = Field(
        ...,
        description="Timestamp when document was created (ISO 8601).",
        examples=["2025-01-01T00:00:00Z"],
    )
    updated_at: datetime = Field(
        ...,
        description="Timestamp when document was last modified (ISO 8601).",
        examples=["2025-01-15T10:30:00Z"],
    )
    last_accessed_at: datetime | None = Field(
        None,
        description="Timestamp when document was last opened/accessed.",
    )
    is_deleted: bool = Field(
        ...,
        description="Whether the document has been soft-deleted.",
        examples=[False],
    )
    deleted_at: datetime | None = Field(
        None,
        description="Timestamp when document was soft-deleted.",
    )
    deleted_by: int | None = Field(
        None,
        description="ID of user who deleted the document.",
    )

    class Config:
        from_attributes = True
        populate_by_name = True


class DocumentListResponse(BaseModel):
    """Paginated list of documents."""

    documents: list[DocumentResponse] = Field(
        ...,
        description="Array of document objects.",
    )
    total: int = Field(
        ...,
        description="Total number of documents matching the query (for pagination).",
        examples=[42],
    )


class BlockSummary(BaseModel):
    """Summary of a document block for inclusion in document responses."""

    id: int = Field(..., description="Block ID.")
    block_type: str | None = Field(None, description="Block type (paragraph, heading, list, etc.).")
    block_index: int | None = Field(None, description="Position of block in document.")
    content: str | None = Field(None, description="Block content as JSON string.")
    is_deleted: bool = Field(False, description="Whether block is soft-deleted.")


class DocumentWithBlocksResponse(DocumentResponse):
    """Document response including all content blocks.

    Use this when you need the full document content, not just metadata.
    """

    blocks: list[BlockSummary] = Field(
        default_factory=list,
        description="Array of content blocks in document order.",
    )


class DocumentSettingsResponse(BaseModel):
    """Response schema for document settings endpoint."""

    document_id: int = Field(
        ...,
        description="ID of the document these settings belong to.",
        examples=[1],
    )
    settings: DocumentSettings = Field(
        ...,
        description="Document layout and page settings.",
    )
    updated_at: datetime = Field(
        ...,
        description="Timestamp when settings were last modified.",
    )
