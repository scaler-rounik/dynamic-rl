"""Pydantic schemas for API validation."""

from app.schemas.block import BlockCreate, BlockListResponse, BlockResponse, BlockUpdate
from app.schemas.bookmark import (
    BookmarkCreate,
    BookmarkListResponse,
    BookmarkResponse,
    BookmarkUpdate,
)
from app.schemas.comment import (
    CommentCreate,
    CommentListResponse,
    CommentResponse,
    CommentUpdate,
    CommentWithRepliesResponse,
)
from app.schemas.document import (
    DocumentCreate,
    DocumentListResponse,
    DocumentResponse,
    DocumentUpdate,
    DocumentWithBlocksResponse,
)
from app.schemas.document_share import (
    DocumentShareCreate,
    DocumentShareListResponse,
    DocumentShareResponse,
    DocumentShareUpdate,
)
from app.schemas.document_version import (
    DocumentVersionCreate,
    DocumentVersionListResponse,
    DocumentVersionResponse,
)
from app.schemas.user import UserCreate, UserListResponse, UserResponse, UserUpdate

__all__ = [
    "UserCreate",
    "UserUpdate",
    "UserResponse",
    "UserListResponse",
    "DocumentCreate",
    "DocumentUpdate",
    "DocumentResponse",
    "DocumentListResponse",
    "DocumentWithBlocksResponse",
    "BlockCreate",
    "BlockUpdate",
    "BlockResponse",
    "BlockListResponse",
    "CommentCreate",
    "CommentUpdate",
    "CommentResponse",
    "CommentListResponse",
    "CommentWithRepliesResponse",
    "DocumentShareCreate",
    "DocumentShareUpdate",
    "DocumentShareResponse",
    "DocumentShareListResponse",
    "BookmarkCreate",
    "BookmarkUpdate",
    "BookmarkResponse",
    "BookmarkListResponse",
    "DocumentVersionCreate",
    "DocumentVersionResponse",
    "DocumentVersionListResponse",
]
