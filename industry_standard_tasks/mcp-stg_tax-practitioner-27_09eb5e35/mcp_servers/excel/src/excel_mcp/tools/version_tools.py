"""Version history."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from excel_mcp.client import backend, workbook_ref
from excel_mcp.errors import BackendError, ExcelToolError
from excel_mcp.model import fetch_workbook_full
from excel_mcp.tools._common import destructive, read_only


def _version(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"], "workbook_id": row["workbook_id"], "version_number": row.get("version_number"),
        "created_at": row.get("created_at"), "created_by": row.get("created_by"),
        "description": row.get("description"), "is_auto_save": bool(row.get("is_auto_save")),
    }


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("List Versions"))
    async def list_versions(workbook_id: str) -> dict[str, Any]:
        """List a workbook's saved versions (Review > Version History), newest first.

        Each version has an id (used by restore_version), a version number, the time it
        was created, an optional description and whether it was an automatic save.
        """
        await fetch_workbook_full(workbook_id)
        page = await backend.get(f"/versions/workbook/{workbook_ref(workbook_id)}", limit=1000)
        versions = [_version(v) for v in page.get("versions") or []]
        return {"workbook_id": workbook_id, "total": len(versions), "versions": versions}

    @mcp.tool(annotations=destructive("Restore Version"))
    async def restore_version(version_id: int) -> dict[str, Any]:
        """Restore a workbook to a previous version ("Restore this version").

        Every cell change made after that version was saved is reverted (sheets created
        afterwards are removed, sheets deleted afterwards come back), and a new version
        entry "Restored to version N" is added. Find `version_id` with list_versions.
        """
        try:
            target = await backend.get(f"/versions/{version_id}")
        except BackendError as exc:
            if exc.status == 404:
                raise ExcelToolError(f"version_id: no version with id {version_id}. Use list_versions.") from exc
            raise
        try:
            restored = await backend.post(f"/versions/{version_id}/restore")
        except BackendError as exc:
            if exc.status == 404:
                # The backend restores only the sheets that existed at the version's time.
                raise ExcelToolError(
                    f"The app could not restore version {target.get('version_number') or version_id} "
                    f"({target.get('description') or 'saved ' + str(target.get('created_at'))}): none of the "
                    f"workbook's sheets existed yet at that version's time ({target.get('created_at')}). Nothing "
                    "was changed. Pick a later version from list_versions."
                ) from exc
            raise
        return {
            "restored_to": _version(target), "new_version": _version(restored),
            "workbook_id": restored["workbook_id"],
        }
