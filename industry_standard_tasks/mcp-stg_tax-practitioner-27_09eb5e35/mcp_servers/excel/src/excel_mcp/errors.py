"""Error types shared by the client and the tools."""

from __future__ import annotations

from typing import Any


class ExcelToolError(Exception):
    """A failure an agent can act on. The message is returned verbatim as the tool error."""


class BackendError(ExcelToolError):
    """The backend answered with an error status; carries its own validation message."""

    def __init__(self, status: int, detail: Any, method: str, path: str, message: str | None = None) -> None:
        self.status: int = status
        self.detail: Any = detail
        self.method: str = method
        self.path: str = path
        super().__init__(message or f"Backend {method} {path} failed ({status}): {format_detail(detail)}")


def format_detail(detail: Any) -> str:
    """Flatten a FastAPI ``detail`` payload (string or 422 list) into one readable line."""
    if isinstance(detail, str):
        return detail
    if isinstance(detail, list):
        parts: list[str] = []
        for item in detail:
            if isinstance(item, dict):
                loc = ".".join(str(p) for p in item.get("loc", []) if p not in ("body", "query", "path"))
                msg = str(item.get("msg", item))
                parts.append(f"{loc}: {msg}" if loc else msg)
            else:
                parts.append(str(item))
        return "; ".join(parts)
    if isinstance(detail, dict) and "detail" in detail:
        return format_detail(detail["detail"])
    return str(detail)
