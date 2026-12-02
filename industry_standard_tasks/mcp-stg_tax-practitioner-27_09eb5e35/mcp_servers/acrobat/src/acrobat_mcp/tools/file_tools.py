"""Files: list / inspect / read bytes / page images / upload / rename / move / delete /
compress / convert / delete pages."""

from __future__ import annotations

import base64
import binascii
import json
import mimetypes
from pathlib import Path
from typing import Annotated, Any, Literal

import pymupdf
from mcp.server.fastmcp import FastMCP
from mcp.types import CallToolResult, ImageContent, TextContent
from pydantic import Field

from acrobat_mcp import pdfgen, pdfread
from acrobat_mcp.client import BackendClient, BackendError, backend
from acrobat_mcp.tools._common import (
    ToolFailure,
    contains,
    dense,
    folder_paths,
    is_pdf,
    nothing_contains,
    path_id,
    read_only,
    require_own_file,
    require_pdf,
    unknown_folder,
    write,
)

MAX_UPLOAD_BYTES = 100 * 1024 * 1024
# Rows of one list_files call. A row is about 300 characters, and a client often shows a result
# twice (as text and as structured content), so 50 rows stay well inside what one reply can hold.
DEFAULT_FILE_ROWS = 50
MAX_FILE_ROWS = 500
# Bytes of a file returned by one get_file_content call (base64 makes the result a third larger).
DEFAULT_CONTENT_CHUNK = 256 * 1024
MAX_CONTENT_CHUNK = 2 * 1024 * 1024
_IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tif", ".tiff")


def _is_image(meta: dict[str, Any]) -> bool:
    content_type = str(meta.get("content_type") or "").lower()
    return content_type.startswith("image/") or str(meta.get("name") or "").lower().endswith(_IMAGE_EXTS)


def _kind(meta: dict[str, Any]) -> str:
    if is_pdf(meta):
        return "pdf"
    if _is_image(meta):
        return "image"
    return "other"


def with_pdf_ext(name: str) -> str:
    """``hiring.png`` -> ``hiring.pdf`` (the UI's ``withPdfExt``)."""
    dot = name.rfind(".")
    base = name[:dot] if dot > 0 else name
    return f"{base}.pdf"


async def upload_bytes(
    name: str,
    content: bytes,
    content_type: str,
    *,
    original_path: str | None = None,
    folder_id: str | None = None,
) -> dict[str, Any]:
    """POST /api/files/upload exactly like the UI's ``uploadFile`` helper."""
    if not content:
        raise ToolFailure("The file is empty; nothing to upload.")
    if len(content) > MAX_UPLOAD_BYTES:
        raise ToolFailure(f"The file is larger than the {MAX_UPLOAD_BYTES} byte upload limit.")
    data: dict[str, Any] = {"original_path": original_path or f"/uploads/{name}"}
    if folder_id:
        data["folder_id"] = folder_id
    return await backend().request(
        "POST",
        "/api/files/upload",
        data=data,
        files={"file": (name, content, content_type)},
    )


async def stored_bytes(
    client: BackendClient, file_id: str, *, with_saved_edits: bool = False
) -> tuple[dict[str, Any], bytes]:
    """A file's metadata and its bytes, exactly as the Viewer gets them.

    ``with_saved_edits`` asks the app for its "Save as PDF" export instead of the stored
    bytes: the same document with the saved text edits and annotations baked in.
    """
    meta = await client.get(f"/api/files/{path_id(file_id, 'File')}")
    if with_saved_edits:
        if not is_pdf(meta):
            raise ToolFailure(
                f"'{meta.get('name')}' is {meta.get('content_type')}: saved edits and annotations exist "
                "for PDFs only. Leave include_saved_edits off for this file."
            )
        content, _ = await client.post_bytes(f"/api/files/{path_id(file_id, 'File')}/export")
    else:
        content, _ = await client.get_bytes(f"/api/files/{path_id(file_id, 'File')}/content")
    return meta, content


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=read_only("List Files"))
    async def list_files(
        name_contains: Annotated[
            str | None,
            Field(
                description="Fragment to look for in the file name, as in the app's search box: case, spaces "
                "and punctuation are ignored ('bay-ridge' finds 'Bay Ridge'); the fragment must be unbroken."
            ),
        ] = None,
        folder_id: Annotated[
            str | None,
            Field(
                description="Only the files directly in this folder (an id from list_folders, not a name). "
                "Use 'root' for files that are in no folder. Omit for every file in every folder."
            ),
        ] = None,
        file_type: Annotated[
            Literal["pdf", "image", "other"] | None, Field(description="Only files of this kind.")
        ] = None,
        sort_by: Annotated[
            Literal["newest", "oldest", "name", "largest", "smallest"],
            Field(
                description="Order of the rows: 'newest' (default, by upload time), 'oldest', 'name' (A-Z), "
                "'largest' or 'smallest' (by size in bytes)."
            ),
        ] = "newest",
        limit: Annotated[
            int,
            Field(ge=1, le=MAX_FILE_ROWS, description=f"Most rows to return in this call (1-{MAX_FILE_ROWS}; default {DEFAULT_FILE_ROWS})."),
        ] = DEFAULT_FILE_ROWS,
        offset: Annotated[
            int, Field(ge=0, description="Rows to skip. Use next_offset of the previous call to continue.")
        ] = 0,
        compact: Annotated[
            bool,
            Field(
                description="Return only id, name and folder_path for each file, as JSON without indentation: "
                f"well under half the size per row, so a higher 'limit' (up to {MAX_FILE_ROWS}) fits in one call. "
                "The other columns are in the default form and in get_file."
            ),
        ] = False,
    ) -> dict[str, Any]:
        """List the files in Your Documents. Use it to find a file's id by name, type, folder or size.

        Returns files the current user owns that are not deleted; files other people shared
        with you are listed by list_shared_with_me_files instead. Each row has id, name, kind,
        content_type, size (bytes), folder_id, folder_path (the folder's path from the top, as
        the breadcrumb shows it; null for a file in no folder), sharing ('Only you' or 'Shared',
        the page's Sharing column), created_at and compressed.

        The result is paged, 50 rows at a time unless 'limit' says otherwise: 'total' is how
        many files matched, 'returned' how many are in this call, and 'has_more' says whether
        rows are left; when it is true call again with offset=next_offset (a 'note' says the
        same). Nothing is left out for good: every file is reached by paging, and compact=true
        gives the short form (id, name, folder_path) that fits far more rows in one call.
        With folder_id the result also names that folder and its 'subfolders', which the
        folder's page shows beside its files: a file in a subfolder is not in this list.
        sort_by='largest' with file_type='pdf' puts the biggest PDF first.
        """
        client = backend()
        folders = (await client.get("/api/folders", all="1")).get("folders", [])
        paths = folder_paths(folders)
        rows = await client.get("/api/files", folder_id=folder_id)
        if folder_id is not None and folder_id != "root" and folder_id not in paths and not rows:
            raise ToolFailure(unknown_folder("folder_id", folder_id, folders))
        wanted = contains(name_contains)
        matched = [
            row for row in rows if wanted(row.get("name")) and (file_type is None or _kind(row) == file_type)
        ]
        # The backend answers newest first; the other orders are stable re-sorts of that.
        if sort_by == "oldest":
            matched = list(reversed(matched))
        elif sort_by == "name":
            matched = sorted(matched, key=lambda row: str(row.get("name", "")).lower())
        elif sort_by == "largest":
            matched = sorted(matched, key=lambda row: -int(row.get("size") or 0))
        elif sort_by == "smallest":
            matched = sorted(matched, key=lambda row: int(row.get("size") or 0))
        page = matched[offset : offset + limit]
        end = offset + len(page)
        has_more = end < len(matched)
        result: dict[str, Any] = {
            "total": len(matched),
            "returned": len(page),
            "offset": offset,
            "has_more": has_more,
            "next_offset": end if has_more else None,
        }
        if compact:
            result["compact"] = True
        if folder_id is not None:
            parent = None if folder_id == "root" else folder_id
            result["folder"] = (
                {"id": None, "path": ""} if parent is None else {"id": parent, "path": paths.get(parent)}
            )
            result["subfolders"] = sorted(
                (
                    {"id": f.get("id"), "name": f.get("name"), "path": paths.get(str(f.get("id")))}
                    for f in folders
                    if f.get("parent_id") == parent
                ),
                key=lambda f: str(f["name"]).lower(),
            )
        if has_more:
            result["note"] = (
                f"{len(matched) - end} more file(s) match: call again with offset={end}."
                + ("" if compact else " compact=true returns only id, name and folder_path, so far more rows fit in one call.")
            )
        elif not matched and name_contains and name_contains.strip():
            result["note"] = nothing_contains("file name", name_contains)
        elif offset and not page and matched:
            result["note"] = f"'offset' {offset} is past the last of the {len(matched)} matching file(s)."
        if compact:
            result["files"] = [
                {"id": row["id"], "name": row["name"], "folder_path": paths.get(str(row.get("folder_id")))}
                for row in page
            ]
            return dense(result)  # type: ignore[return-value]  # a CallToolResult carrying this dict
        # The page's Sharing column: "Shared" for the files of the Shared by you list, as the page derives it.
        shared = {item.get("id") for item in (await client.get("/api/v1/shared-by-you")).get("items", [])} if page else set()
        result["files"] = [
            {
                "id": row["id"],
                "name": row["name"],
                "kind": _kind(row),
                "content_type": row["content_type"],
                "size": row["size"],
                "folder_id": row.get("folder_id"),
                "folder_path": paths.get(str(row.get("folder_id"))),
                "sharing": "Shared" if row["id"] in shared else "Only you",
                "created_at": row.get("created_at"),
                "compressed": row.get("compressed", False),
            }
            for row in page
        ]
        return result

    @mcp.tool(annotations=read_only("Get File Details"))
    async def get_file(
        file_id: Annotated[
            str, Field(description="File id from list_files or list_shared_with_me_files (file_id).")
        ],
    ) -> dict[str, Any]:
        """Get one file's metadata: name, type, size, folder, compressed flag, whether it was
        shared with you, and for PDFs the page count. Use before renaming, compressing,
        converting or deleting pages.

        Works for your own files and for files shared with you (file_id from
        list_shared_with_me_files). 'kind' follows the name and declared type; 'stored_as'
        says what the stored bytes really are (pdf, png, jpeg, ...), and an image file also
        reports image_width / image_height in pixels. The folder is given as folder_id and as
        folder_path (its path from the top, as in list_files; null for a file in no folder
        of yours). To read the document use get_pdf_text, get_file_page_image or
        get_file_content.
        """
        client = backend()
        meta = await client.get(f"/api/files/{path_id(file_id, 'File')}")
        result: dict[str, Any] = dict(meta)
        result["kind"] = _kind(meta)
        result["folder_path"] = None
        if meta.get("folder_id"):
            folders = (await client.get("/api/folders", all="1")).get("folders", [])
            result["folder_path"] = folder_paths(folders).get(str(meta["folder_id"]))
        try:
            content, _ = await client.get_bytes(f"/api/files/{path_id(file_id, 'File')}/content")
        except BackendError as exc:
            if is_pdf(meta):
                result["page_count"] = None
                result["page_count_error"] = str(exc)
            return result
        stored_as, _ = pdfread.sniff(content)
        result["stored_as"] = stored_as
        if is_pdf(meta):
            try:
                result["page_count"] = pdfgen.page_count(content)
            except ValueError as exc:
                result["page_count"] = None
                result["page_count_error"] = str(exc)
        elif stored_as in pdfread.IMAGE_KINDS:
            try:
                pix = pymupdf.Pixmap(content)
                result["image_width"], result["image_height"] = pix.width, pix.height
            except Exception:  # an undecodable image is reported by the read tools
                pass
        return result

    @mcp.tool(annotations=read_only("Get File Content"))
    async def get_file_content(
        file_id: Annotated[
            str, Field(description="File id from list_files or list_shared_with_me_files (file_id).")
        ],
        offset: Annotated[
            int, Field(ge=0, description="First byte to return (0-based). Use next_offset of the previous call to continue.")
        ] = 0,
        max_bytes: Annotated[
            int,
            Field(ge=1, le=MAX_CONTENT_CHUNK, description=f"Most bytes to return in this call (default {DEFAULT_CONTENT_CHUNK}, at most {MAX_CONTENT_CHUNK})."),
        ] = DEFAULT_CONTENT_CHUNK,
        include_saved_edits: Annotated[
            bool,
            Field(description="PDFs only: return the app's 'Save as PDF' export, i.e. the document with saved text edits and annotations baked in, instead of the stored file."),
        ] = False,
    ) -> dict[str, Any]:
        """Download a file's bytes (what the Viewer loads, or what Download gives you), base64-encoded.

        Use it when you need the file itself: to parse a PDF or an image with your own tools,
        to check a hash, or to re-upload a copy. 'content_base64' holds bytes
        offset..offset+returned_bytes of the file; 'total_size' and 'sha256' describe the whole
        file and 'stored_as' says what the bytes really are (pdf, png, jpeg, ...). When 'eof' is
        false call again with offset=next_offset and concatenate the decoded pieces. For the text
        of a PDF get_pdf_text is simpler, and get_file_page_image returns a page as a picture.
        Fill & Sign elements and agreement field values are stored beside the file, not in it.
        """
        client = backend()
        meta, content = await stored_bytes(client, file_id, with_saved_edits=include_saved_edits)
        total = len(content)
        if offset > total:
            raise ToolFailure(f"'offset' is {offset} but the file is only {total} bytes long.")
        chunk = content[offset : offset + max_bytes]
        end = offset + len(chunk)
        stored_as, detected_mime = pdfread.sniff(content)
        return {
            "file_id": file_id,
            "name": meta.get("name"),
            "content_type": meta.get("content_type"),
            "stored_as": stored_as,
            "detected_content_type": detected_mime,
            "includes_saved_edits": include_saved_edits,
            "total_size": total,
            "sha256": pdfread.sha256(content),
            "offset": offset,
            "returned_bytes": len(chunk),
            "eof": end >= total,
            "next_offset": None if end >= total else end,
            "content_base64": base64.b64encode(chunk).decode("ascii"),
        }

    @mcp.tool(annotations=read_only("Get File Page Image"))
    async def get_file_page_image(
        file_id: Annotated[
            str, Field(description="File id from list_files or list_shared_with_me_files (file_id).")
        ],
        page: Annotated[int, Field(ge=1, description="1-based page number (1 for an image file).")] = 1,
        dpi: Annotated[
            int, Field(ge=36, le=300, description="Resolution of a rendered PDF page. 110 is readable; raise it for small print.")
        ] = 110,
        include_saved_edits: Annotated[
            bool,
            Field(description="PDFs only: render the app's 'Save as PDF' export, which has saved text edits and annotations (highlights, shapes, text boxes) drawn in. In that export a text-box note is an opaque box and can cover what lies under it, so compare with the default picture before concluding something is missing."),
        ] = False,
        output: Annotated[
            Literal["image", "base64"],
            Field(description="'image' returns the picture as image content (for a model that can see). 'base64' puts the PNG/JPEG bytes in the JSON as 'image_base64' so you can save and process them yourself."),
        ] = "image",
    ) -> CallToolResult:
        """Get a page as a picture: a PDF page rendered to PNG, or an image file itself.

        Use it when get_pdf_text shows a page has no text (a scan or a photo: has_text false),
        for image files (PNG / JPG), or to see layout, stamps and signatures drawn in the page.
        The JSON part gives page, page_count, mime_type, width and height in pixels, dpi, sha256 of
        the returned image and has_text (whether the page carries a text layer). The picture
        shows the stored file, with nothing hidden. Text edits and annotations are kept beside
        the file: pass include_saved_edits to have them drawn in (get_pdf_annotations lists them
        as data). Fill & Sign elements and agreement field values are never drawn; read them with
        get_fill_sign_placements and get_agreement.
        """
        client = backend()
        meta, content = await stored_bytes(client, file_id, with_saved_edits=include_saved_edits)
        try:
            doc, stored_as = pdfread.open_document(content)
        except ValueError as exc:
            raise ToolFailure(
                f"'{meta.get('name')}' ({meta.get('content_type')}) cannot be shown as a page image: {exc}. "
                "get_file_content returns its bytes."
            ) from exc
        try:
            if not 1 <= page <= doc.page_count:
                raise ToolFailure(
                    f"'page' is {page} but '{meta.get('name')}' has {doc.page_count} page(s); pages are numbered from 1."
                )
            target = doc[page - 1]
            info: dict[str, Any] = {
                "file_id": file_id,
                "name": meta.get("name"),
                "page": page,
                "page_count": doc.page_count,
                "source": "pdf_page" if stored_as == "pdf" else "image_file",
                "includes_saved_edits": include_saved_edits,
            }
            if stored_as in ("png", "jpeg"):
                # The file already is a picture a client can show: return it untouched.
                pix = pymupdf.Pixmap(content)
                image, mime = content, f"image/{stored_as}"
                info.update(width=pix.width, height=pix.height, dpi=None, has_text=False)
            else:
                image, width, height, used = pdfread.render_page_png(target, dpi)
                mime = "image/png"
                has_text = bool(target.get_text("words")) if stored_as == "pdf" else False
                info.update(width=width, height=height, dpi=used, has_text=has_text)
        finally:
            doc.close()
        info.update(mime_type=mime, image_bytes=len(image), sha256=pdfread.sha256(image))
        encoded = base64.b64encode(image).decode("ascii")
        if output == "base64":
            info["image_base64"] = encoded
            return CallToolResult(
                content=[TextContent(type="text", text=json.dumps(info, indent=2))],
                structuredContent=info,
            )
        return CallToolResult(
            content=[
                TextContent(type="text", text=json.dumps(info, indent=2)),
                ImageContent(type="image", data=encoded, mimeType=mime),
            ],
            structuredContent=info,
        )

    @mcp.tool(annotations=write("Upload File", destructive=False))
    async def upload_file(
        name: Annotated[
            str, Field(min_length=1, max_length=512, description="File name with extension, e.g. 'scan.png'.")
        ],
        content_base64: Annotated[
            str | None, Field(description="The file's bytes, base64-encoded. Use for binary files.")
        ] = None,
        content_text: Annotated[
            str | None, Field(description="The file's content as plain text (stored UTF-8).")
        ] = None,
        folder_id: Annotated[
            str | None, Field(description="Folder to place the file in (from list_folders). Omit for root.")
        ] = None,
        content_type: Annotated[
            str | None, Field(description="MIME type. Guessed from the name when omitted.")
        ] = None,
    ) -> dict[str, Any]:
        """Upload a new file into Your Documents (same as opening/uploading a file in the UI).

        Give the content in exactly one of content_base64 (binary files; a data URL is
        accepted too) or content_text. Server-side paths are deliberately not accepted. The
        file also appears in the Recent list ("Only you", not starred). Empty files and files
        over 100 MB are rejected. Returns the new file's metadata including its id.
        """
        if (content_base64 is None) == (content_text is None):
            raise ToolFailure("Provide the content in exactly one of: content_base64, content_text.")
        if content_base64 is not None:
            try:
                content = base64.b64decode(content_base64.split(",", 1)[-1], validate=True)
            except (binascii.Error, ValueError) as exc:
                raise ToolFailure(f"'content_base64' is not valid base64: {exc}") from exc
        else:
            assert content_text is not None
            content = content_text.encode("utf-8")
        clean_name = Path(name.replace("\\", "/")).name.strip()
        if not clean_name:
            raise ToolFailure("'name' cannot be blank.")
        guessed = content_type or mimetypes.guess_type(clean_name)[0] or "application/octet-stream"
        return await upload_bytes(clean_name, content, guessed, folder_id=folder_id)

    @mcp.tool(annotations=write("Copy File", destructive=False))
    async def copy_file(
        file_id: Annotated[
            str,
            Field(description="Id of the file to copy: one shared with you (file_id from list_shared_with_me_files) or one of your own."),
        ],
    ) -> dict[str, Any]:
        """Make your own copy of a file (the Viewer's "Create a copy to modify" for a file
        someone shared with you).

        A shared file cannot be edited, filled in or sent for signature; its copy can. The copy
        is a new file in Your Documents (root folder) with the same name, type and bytes and its
        own id, and it appears in Recent ("Only you"). The original and its place in "Shared by
        others" are untouched; comments, annotations and edits are not carried over. Returns the
        copy's metadata including its id.
        """
        client = backend()
        source = await client.get(f"/api/files/{path_id(file_id, 'File')}")
        created = await client.request("POST", f"/api/files/{path_id(file_id, 'File')}/copy")
        return {**created, "copied_from": file_id, "source_was_shared_with_you": bool(source.get("shared_with_me"))}

    @mcp.tool(annotations=write("Rename File", destructive=True))
    async def rename_file(
        file_id: Annotated[str, Field(description="File id from list_files.")],
        new_name: Annotated[
            str,
            Field(
                min_length=1,
                max_length=512,
                description="The full new name including the extension, e.g. 'Q3 report.pdf'.",
            ),
        ],
    ) -> dict[str, Any]:
        """Rename a file. The name changes in Your Documents and in the Recent list.

        The new name replaces the whole name, so keep the extension (the UI does not add
        one). Blank names are rejected; names are limited to 512 characters (the UI warns
        above 260). Deleted or unknown files return "File not found." Only your own files can
        be renamed: a file somebody shared with you is theirs (copy_file gives you a copy).
        """
        if not new_name.strip():
            raise ToolFailure("'new_name' cannot be blank.")
        client = backend()
        require_own_file(await client.get(f"/api/files/{path_id(file_id, 'File')}"), "Renaming")
        return await client.request("PATCH", f"/api/files/{path_id(file_id, 'File')}", json={"name": new_name})

    @mcp.tool(annotations=write("Move File to Folder", destructive=True))
    async def move_file_to_folder(
        file_id: Annotated[str, Field(description="File id from list_files.")],
        folder_id: Annotated[
            str | None,
            Field(description="Destination folder id from list_folders, or null to move to the root."),
        ] = None,
    ) -> dict[str, Any]:
        """Move a file into a folder of Your Documents, or back to the root (folder_id null).

        The folder must be one of your folders (list_folders); an unknown folder id returns
        "Folder not found." and a deleted or unknown file returns "File not found." Only your
        own files can be moved, not a file somebody shared with you.
        """
        client = backend()
        require_own_file(await client.get(f"/api/files/{path_id(file_id, 'File')}"), "Moving")
        return await client.request("PATCH", f"/api/files/{path_id(file_id, 'File')}", json={"folder_id": folder_id})

    @mcp.tool(annotations=write("Delete File", destructive=True))
    async def delete_file(
        file_id: Annotated[str, Field(description="File id from list_files.")],
    ) -> dict[str, Any]:
        """Delete a file (the UI's Delete action in Your Documents / the Recent details rail).

        The file is soft-deleted: it disappears from every list and its Recent entry is
        removed. To only take a file out of the Recent list while keeping the file, use
        remove_recent_item instead. Only your own files can be deleted: to take a file
        somebody shared with you off your list use remove_shared_file_link.
        """
        client = backend()
        meta = await client.get(f"/api/files/{path_id(file_id, 'File')}")
        require_own_file(meta, "Deleting")
        await client.request("DELETE", f"/api/files/{path_id(file_id, 'File')}")
        # The UI also drops the Recent entry explicitly; the backend already did, so
        # this is a no-op that keeps the two flows identical.
        await client.request("DELETE", f"/api/v1/recent/{path_id(file_id, 'File')}")
        return {"deleted": True, "file_id": file_id, "name": meta.get("name")}

    @mcp.tool(annotations=write("Compress PDF", destructive=True))
    async def compress_pdf(
        file_id: Annotated[str, Field(description="Id of a PDF file from list_files.")],
    ) -> dict[str, Any]:
        """Compress a PDF (Viewer > All tools > Compress a PDF > Reduce File Size, saved over
        the same file).

        Marks the file as compressed and reduces its recorded size by 10%; the Recent
        entry's size follows. Only PDFs can be compressed, and a file that is already
        compressed cannot be compressed again (both are rejected).
        """
        client = backend()
        meta = await require_pdf(client, file_id, "Compress")
        if meta.get("compressed"):
            raise ToolFailure(f"'{meta.get('name')}' is already compressed and cannot be compressed again.")
        updated = await client.request("POST", f"/api/files/{path_id(file_id, 'File')}/compress")
        return {**updated, "previous_size": meta.get("size")}

    @mcp.tool(annotations=write("Convert Image to PDF", destructive=True))
    async def convert_image_to_pdf(
        file_id: Annotated[str, Field(description="Id of an image file (PNG/JPG/...) from list_files.")],
    ) -> dict[str, Any]:
        """Convert an image file to PDF in place (Viewer > Edit > Continue > Convert).

        The image is placed on an A4 page and the stored file becomes that PDF: same file
        id, name changed to end in .pdf, content type application/pdf, new size. The Recent
        entry is updated too (name, kind 'pdf', size). JPG and PNG are what the app converts;
        WEBP is rejected, as are files that are already PDFs, files that are not images and
        images that cannot be decoded.
        """
        client = backend()
        meta = await client.get(f"/api/files/{path_id(file_id, 'File')}")
        require_own_file(meta, "Converting")
        if is_pdf(meta):
            raise ToolFailure(f"'{meta.get('name')}' is already a PDF.")
        if not _is_image(meta):
            raise ToolFailure(
                f"'{meta.get('name')}' ({meta.get('content_type')}) is not an image; only image "
                "files can be converted with this tool."
            )
        content, _ = await client.get_bytes(f"/api/files/{path_id(file_id, 'File')}/content")
        try:
            pdf_bytes = pdfgen.image_pdf(content)
        except ValueError as exc:
            raise ToolFailure(
                f"Could not convert '{meta.get('name')}': {exc}. The app converts JPG and PNG images; "
                "other formats such as WEBP cannot be converted (the Viewer does not offer Convert for them either)."
            ) from exc
        new_name = with_pdf_ext(str(meta.get("name")))
        updated = await client.request(
            "POST",
            f"/api/files/{path_id(file_id, 'File')}/convert",
            data={"name": new_name},
            files={"file": (new_name, pdf_bytes, "application/pdf")},
        )
        return {**updated, "previous_name": meta.get("name"), "previous_content_type": meta.get("content_type")}

    @mcp.tool(annotations=write("Delete PDF Pages", destructive=True))
    async def delete_pdf_pages(
        file_id: Annotated[str, Field(description="Id of a PDF file from list_files.")],
        from_page: Annotated[int, Field(ge=1, description="First page to delete (1-based).")],
        to_page: Annotated[int, Field(ge=1, description="Last page to delete (1-based, inclusive).")],
    ) -> dict[str, Any]:
        """Delete a range of pages from a PDF (Viewer > Edit > Delete pages).

        The stored PDF is rewritten without pages from_page..to_page and its size is
        updated; saved text edits and Fill & Sign placements on later pages are shifted.
        Rejected when from_page > to_page, when to_page is beyond the page count, when the
        range covers every page, when the file is not a PDF, or when it is a file somebody
        shared with you (copy_file first). get_file reports page_count.
        """
        client = backend()
        before = await require_pdf(client, file_id, "Deleting pages", own=True)
        updated = await client.request(
            "POST", f"/api/files/{path_id(file_id, 'File')}/delete-pages", json={"from": from_page, "to": to_page}
        )
        result: dict[str, Any] = {
            **updated,
            "previous_size": before.get("size"),
            "pages_deleted": to_page - from_page + 1,
        }
        try:
            content, _ = await client.get_bytes(f"/api/files/{path_id(file_id, 'File')}/content")
            result["page_count"] = pdfgen.page_count(content)
        except (BackendError, ValueError):
            pass
        return result
