"""Database engine and session factory for direct SQLite access.

Imports backend ORM models via sys.path manipulation so the MCP server
can talk directly to the same SQLite database used by the FastAPI backend
(``backend/data/data.db``) — no HTTP round-trips, zero model duplication.

The trick: inject *stub* packages for ``app`` / ``app.db`` / ``app.models``
into ``sys.modules`` BEFORE importing leaf modules, so that importing e.g.
``app.models.meeting`` does NOT execute ``app/__init__.py`` (which would pull
in FastAPI, the router stack, etc.). We only want the ORM models + ``Base``.
"""

from __future__ import annotations

import importlib
import os
import sys
import types
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

# ---------------------------------------------------------------------------
# Resolve paths relative to this file so it works regardless of cwd.
#   db.py -> zoom_mcp/ -> src/ -> mcp/ -> project root -> backend/
# ---------------------------------------------------------------------------
_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_BACKEND_ROOT = _PROJECT_ROOT / "backend"
_DB_PATH = _BACKEND_ROOT / "data" / "data.db"

# Make backend importable.
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

# ---------------------------------------------------------------------------
# Inject stub packages so importing leaf model modules does NOT trigger
# app/__init__.py (which imports FastAPI via `from .main import create_app`).
# ---------------------------------------------------------------------------
_STUB_PACKAGES = ["app", "app.db", "app.models"]
for _pkg_name in _STUB_PACKAGES:
    if _pkg_name not in sys.modules:
        _stub = types.ModuleType(_pkg_name)
        _parts = _pkg_name.split(".")
        _stub.__path__ = [str(_BACKEND_ROOT / Path(*_parts))]  # type: ignore[attr-defined]
        _stub.__package__ = _pkg_name
        sys.modules[_pkg_name] = _stub

# Current user id — mirrors backend/app/config.py (default 1, env-overridable).
CURRENT_USER_ID: int = int(
    os.getenv("MCP_CURRENT_USER_ID", os.getenv("RL_ENV_CURRENT_USER_ID", "1"))
)

# ---------------------------------------------------------------------------
# Engine & session factory (sync — matches the backend's session.py config).
# ---------------------------------------------------------------------------
DATABASE_URL = f"sqlite+pysqlite:///{_DB_PATH}"

engine = create_engine(
    DATABASE_URL,
    echo=False,
    future=True,
    connect_args={"check_same_thread": False},
)


@event.listens_for(engine, "connect")
def _set_sqlite_pragma(dbapi_conn, connection_record):  # noqa: ANN001
    """Enable foreign-key enforcement on every SQLite connection."""
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

# ---------------------------------------------------------------------------
# Import all backend model modules so every table is registered on
# Base.metadata and the SQLAlchemy mapper registry is complete (avoids
# "expression has no mapper" errors when a relationship references a class).
# ---------------------------------------------------------------------------
_MODEL_MODULES = [
    "app.db.base",
    "app.models.audit",
    "app.models.breakout",
    "app.models.calendar_integration",
    "app.models.dbchangelog",
    "app.models.home",
    "app.models.meeting",
    "app.models.meeting_template",
    "app.models.mock_env",
    "app.models.personal",
    "app.models.recording",
    "app.models.summary",
    "app.models.survey",
    "app.models.transcript",
    "app.models.user",
    "app.models.user_settings",
    "app.models.workspace",
]

for _mod in _MODEL_MODULES:
    importlib.import_module(_mod)

# ---------------------------------------------------------------------------
# Re-export the models the Zoom tools use, for convenient imports.
# ---------------------------------------------------------------------------
from app.models.meeting import Meeting as Meeting  # noqa: E402
from app.models.meeting import MeetingInvitee as MeetingInvitee  # noqa: E402
from app.models.meeting import MeetingMessage as MeetingMessage  # noqa: E402
from app.models.meeting import MeetingParticipant as MeetingParticipant  # noqa: E402
from app.models.recording import Recording as Recording  # noqa: E402
from app.models.recording import RecordingChatMessage as RecordingChatMessage  # noqa: E402
from app.models.recording import RecordingFile as RecordingFile  # noqa: E402
from app.models.summary import Summary as Summary  # noqa: E402
from app.models.summary import SummarySection as SummarySection  # noqa: E402
from app.models.transcript import Transcript as Transcript  # noqa: E402
from app.models.user import User as User  # noqa: E402
from app.models.workspace import AIDoc as AIDoc  # noqa: E402
from app.models.workspace import Note as Note  # noqa: E402
from app.models.workspace import Whiteboard as Whiteboard  # noqa: E402


@contextmanager
def get_db() -> Generator[Session, None, None]:
    """Yield a DB session, auto-closing on exit."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def resolve_user_id(value: str | int | None) -> int:
    """Resolve a Zoom ``userId`` (incl. the ``me`` keyword) to a local user id.

    - ``""`` / ``None`` / ``"me"`` → the acting user (CURRENT_USER_ID).
    - a numeric string / int → that id.
    - an email → looked up against ``users.email`` (falls back to CURRENT_USER_ID).
    """
    if value is None or value == "" or value == "me":
        return CURRENT_USER_ID
    if isinstance(value, int):
        return value
    text = str(value).strip()
    if text.isdigit():
        return int(text)
    with get_db() as db:
        row = db.query(User).filter(User.email.ilike(text)).first()
        return row.id if row else CURRENT_USER_ID


def resolve_meeting(db: Session, raw: str) -> Any:
    """Resolve a Zoom ``meetingId`` to a local Meeting row.

    Accepts the numeric Zoom meeting number (``Meeting.meeting_id``), the local
    integer PK, or a recording/summary UUID. Returns the Meeting or ``None``.
    Zoom requires ``meetingId`` to be double-encoded, so we URL-unquote twice.
    """
    from urllib.parse import unquote

    candidate = unquote(unquote(str(raw or ""))).strip()
    if not candidate:
        return None
    # 1) Zoom meeting number (stored as a string on meetings.meeting_id).
    row = db.query(Meeting).filter(Meeting.meeting_id == candidate).first()
    if row is not None:
        return row
    # 2) Local integer primary key.
    if candidate.isdigit():
        row = db.query(Meeting).filter(Meeting.id == int(candidate)).first()
        if row is not None:
            return row
    # 3) UUID via a linked summary or recording.
    summary = db.query(Summary).filter(Summary.meeting_uuid == candidate).first()
    if summary is not None and summary.meeting_id is not None:
        return db.query(Meeting).filter(Meeting.id == summary.meeting_id).first()
    rec = db.query(Recording).filter(Recording.uuid == candidate).first()
    if rec is not None and rec.meeting_id is not None:
        return db.query(Meeting).filter(Meeting.id == rec.meeting_id).first()
    return None
