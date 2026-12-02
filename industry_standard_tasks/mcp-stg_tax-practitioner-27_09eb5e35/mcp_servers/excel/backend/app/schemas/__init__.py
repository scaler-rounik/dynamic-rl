"""Pydantic schemas for the Excel backend API."""

from app.schemas.auth import LoginRequest, LoginResponse
from app.schemas.cell import (
    CellBase,
    CellBatchOperation,
    CellBatchRequest,
    CellBatchResponse,
    CellCreate,
    CellFillRequest,
    CellFormatData,
    CellFormatResponse,
    CellPasteRequest,
    CellRangeRequest,
    CellResponse,
    CellUpdate,
    ColInsertRequest,
    RowInsertRequest,
    ViewportRequest,
    ViewportResponse,
)
from app.schemas.comment import (
    CommentCreate,
    CommentListResponse,
    CommentMentionCreate,
    CommentMentionResponse,
    CommentResponse,
    CommentUpdate,
    CommentWithRepliesResponse,
)
from app.schemas.folder import (
    FolderCreate,
    FolderListResponse,
    FolderMove,
    FolderResponse,
    FolderUpdate,
    FolderWithContentsResponse,
)
from app.schemas.named_range import (
    NamedRangeCreate,
    NamedRangeListResponse,
    NamedRangeResponse,
    NamedRangeUpdate,
)
from app.schemas.share import (
    WorkbookLinkCreate,
    WorkbookLinkListResponse,
    WorkbookLinkResponse,
    WorkbookLinkValidateResponse,
    WorkbookShareCreate,
    WorkbookShareListResponse,
    WorkbookShareResponse,
    WorkbookShareUpdate,
)
from app.schemas.sheet import (
    ColMetadataResponse,
    ColMetadataUpdate,
    RowMetadataResponse,
    RowMetadataUpdate,
    SheetCreate,
    SheetListResponse,
    SheetMove,
    SheetResponse,
    SheetUpdate,
)
from app.schemas.stock_image import (
    StockImageListResponse,
    StockImageResponse,
)
from app.schemas.user import (
    UserCreate,
    UserListResponse,
    UserResponse,
    UserSearchResponse,
    UserUpdate,
)
from app.schemas.version import (
    CellVersionListResponse,
    CellVersionResponse,
    WorkbookVersionCreate,
    WorkbookVersionListResponse,
    WorkbookVersionResponse,
)
from app.schemas.workbook import (
    WorkbookCreate,
    WorkbookListResponse,
    WorkbookResponse,
    WorkbookUpdate,
    WorkbookWithSheetsResponse,
)

__all__ = [
    # Auth
    "LoginRequest",
    "LoginResponse",
    # User
    "UserCreate",
    "UserUpdate",
    "UserResponse",
    "UserListResponse",
    "UserSearchResponse",
    # Folder
    "FolderCreate",
    "FolderUpdate",
    "FolderMove",
    "FolderResponse",
    "FolderWithContentsResponse",
    "FolderListResponse",
    # Workbook
    "WorkbookCreate",
    "WorkbookUpdate",
    "WorkbookResponse",
    "WorkbookWithSheetsResponse",
    "WorkbookListResponse",
    # Sheet
    "SheetCreate",
    "SheetUpdate",
    "SheetMove",
    "SheetResponse",
    "SheetListResponse",
    "RowMetadataUpdate",
    "ColMetadataUpdate",
    "RowMetadataResponse",
    "ColMetadataResponse",
    # Cell
    "CellBase",
    "CellCreate",
    "CellUpdate",
    "CellResponse",
    "CellBatchOperation",
    "CellBatchRequest",
    "CellBatchResponse",
    "ViewportRequest",
    "ViewportResponse",
    "CellRangeRequest",
    "CellPasteRequest",
    "CellFillRequest",
    "CellFormatData",
    "CellFormatResponse",
    "RowInsertRequest",
    "ColInsertRequest",
    # Comment
    "CommentCreate",
    "CommentUpdate",
    "CommentResponse",
    "CommentWithRepliesResponse",
    "CommentListResponse",
    "CommentMentionCreate",
    "CommentMentionResponse",
    # Share
    "WorkbookShareCreate",
    "WorkbookShareUpdate",
    "WorkbookShareResponse",
    "WorkbookShareListResponse",
    "WorkbookLinkCreate",
    "WorkbookLinkResponse",
    "WorkbookLinkValidateResponse",
    "WorkbookLinkListResponse",
    # Version
    "WorkbookVersionCreate",
    "WorkbookVersionResponse",
    "WorkbookVersionListResponse",
    "CellVersionResponse",
    "CellVersionListResponse",
    # Stock Images
    "StockImageResponse",
    "StockImageListResponse",
    # Named Range
    "NamedRangeCreate",
    "NamedRangeUpdate",
    "NamedRangeResponse",
    "NamedRangeListResponse",
]
