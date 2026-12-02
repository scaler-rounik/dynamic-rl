"""Document import endpoint for uploading and converting various file formats."""

from __future__ import annotations

import io
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from datetime import datetime
from xml.etree import ElementTree

import mammoth
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.config import settings
from app.api.deps import get_db
from app.models.block import Block
from app.models.comment import Comment
from app.schemas.document import DocumentCreate
from app.services import document_service
from app.utils.doc_parser import extract_doc_with_metadata
from app.utils.html_to_tiptap import html_to_tiptap_with_comments, tiptap_to_json_string
from app.utils.odt_parser import extract_odt_with_metadata

# Configure logging
logger = logging.getLogger(__name__)

router = APIRouter(prefix="/import", tags=["import"])


def _escape_html(text: str) -> str:
    """Escape HTML special characters."""
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&#39;")
    )


def _extract_docx_text_fallback(file_content: bytes) -> str:
    """Extract text from DOCX file as fallback when mammoth fails.

    DOCX files are ZIP archives containing XML. This extracts raw text
    from word/document.xml, losing formatting but preserving content.

    Args:
        file_content: Raw bytes of the DOCX file

    Returns:
        HTML string with paragraphs from the document
    """
    try:
        with zipfile.ZipFile(io.BytesIO(file_content)) as zf:
            # Read the main document XML
            with zf.open("word/document.xml") as doc_xml:
                tree = ElementTree.parse(doc_xml)
                root = tree.getroot()

        paragraphs = []
        for para in root.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p"):
            # Extract all text from this paragraph
            texts = []
            for text_elem in para.iter(
                "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t"
            ):
                if text_elem.text:
                    texts.append(text_elem.text)

            if texts:
                para_text = "".join(texts)
                paragraphs.append(f"<p>{_escape_html(para_text)}</p>")

        return "\n".join(paragraphs) if paragraphs else "<p></p>"

    except Exception as e:
        logger.error(f"DOCX text extraction fallback failed: {str(e)}")
        raise


def _convert_doc_file(file_content: bytes, filename: str) -> str:
    """Convert legacy .doc file to HTML.

    Tries multiple methods in order of preference:
    1. textutil (macOS only) - best quality
    2. antiword (Linux/Docker) - text only, loses formatting

    Args:
        file_content: Raw bytes of the .doc file
        filename: Original filename for logging

    Returns:
        HTML string of the document content

    Raises:
        Exception: If no suitable converter is available
    """
    # Write to temp file
    with tempfile.NamedTemporaryFile(suffix=".doc", delete=False) as tmp:
        tmp.write(file_content)
        tmp_path = tmp.name

    try:
        # Method 1: textutil (macOS) - produces good HTML
        if shutil.which("textutil"):
            logger.info(f"Using textutil for {filename}")
            process = subprocess.run(
                ["textutil", "-convert", "html", tmp_path, "-stdout"],
                capture_output=True,
                text=True,
                check=True,
                timeout=30,
            )
            full_html = process.stdout

            # Extract body content
            body_match = re.search(r"<body[^>]*>(.*?)</body>", full_html, re.DOTALL | re.IGNORECASE)
            if body_match:
                return body_match.group(1).strip()
            return full_html

        # Method 2: antiword (Linux) - produces plain text only
        if shutil.which("antiword"):
            logger.info(f"Using antiword for {filename} (text-only extraction)")
            process = subprocess.run(
                ["antiword", tmp_path], capture_output=True, text=True, check=True, timeout=30
            )
            text_content = process.stdout

            # Convert plain text to HTML paragraphs
            paragraphs = text_content.split("\n\n")
            html_parts = []
            for para in paragraphs:
                para = para.strip()
                if para:
                    # Replace single newlines with <br>
                    para_html = _escape_html(para).replace("\n", "<br>")
                    html_parts.append(f"<p>{para_html}</p>")

            return "\n".join(html_parts) if html_parts else "<p></p>"

        # No converter available
        raise HTTPException(
            status_code=400,
            detail=(
                "Cannot process legacy .doc files on this server. "
                "Please save your document as .docx format and try again. "
                "In Microsoft Word: File > Save As > select 'Word Document (.docx)'"
            ),
        )

    except subprocess.CalledProcessError as e:
        logger.error(f"Conversion failed for {filename}: {e.stderr}")
        raise HTTPException(
            status_code=400,
            detail="Failed to convert .doc file. The file may be corrupted or in an unsupported format.",
        ) from e
    except subprocess.TimeoutExpired as e:
        logger.error(f"Conversion timeout for {filename}")
        raise HTTPException(
            status_code=400,
            detail="Document conversion timed out. The file may be too large or complex.",
        ) from e
    finally:
        # Clean up temp file
        if os.path.exists(tmp_path):
            os.remove(tmp_path)


def _convert_markdown_to_html(markdown_text: str) -> str:
    """Convert Markdown text to basic HTML.

    This is a simple converter for common Markdown patterns.
    For full Markdown support, consider using a library like markdown or mistune.
    """
    lines = markdown_text.split("\n")
    html_parts = []
    in_code_block = False
    code_block_content: list[str] = []
    in_list = False
    list_items: list[str] = []

    for line in lines:
        # Code blocks
        if line.startswith("```"):
            if in_code_block:
                # End code block
                html_parts.append(f"<pre><code>{''.join(code_block_content)}</code></pre>")
                code_block_content = []
                in_code_block = False
            else:
                # Start code block
                in_code_block = True
            continue

        if in_code_block:
            code_block_content.append(_escape_html(line) + "\n")
            continue

        # Close list if we hit a non-list line
        if in_list and not line.strip().startswith(
            ("-", "*", "1.", "2.", "3.", "4.", "5.", "6.", "7.", "8.", "9.")
        ):
            html_parts.append("<ul>" + "".join(list_items) + "</ul>")
            list_items = []
            in_list = False

        # Headers
        if line.startswith("######"):
            html_parts.append(f"<h6>{_escape_html(line[6:].strip())}</h6>")
        elif line.startswith("#####"):
            html_parts.append(f"<h5>{_escape_html(line[5:].strip())}</h5>")
        elif line.startswith("####"):
            html_parts.append(f"<h4>{_escape_html(line[4:].strip())}</h4>")
        elif line.startswith("###"):
            html_parts.append(f"<h3>{_escape_html(line[3:].strip())}</h3>")
        elif line.startswith("##"):
            html_parts.append(f"<h2>{_escape_html(line[2:].strip())}</h2>")
        elif line.startswith("#"):
            html_parts.append(f"<h1>{_escape_html(line[1:].strip())}</h1>")

        # Horizontal rule
        elif line.strip() in ("---", "***", "___"):
            html_parts.append("<hr>")

        # Unordered list items
        elif (
            line.strip().startswith(("-", "*")) and len(line.strip()) > 1 and line.strip()[1] == " "
        ):
            in_list = True
            item_text = line.strip()[2:].strip()
            list_items.append(f"<li>{_escape_html(item_text)}</li>")

        # Empty line
        elif not line.strip():
            if in_list:
                html_parts.append("<ul>" + "".join(list_items) + "</ul>")
                list_items = []
                in_list = False

        # Regular paragraph
        elif line.strip():
            text = _escape_html(line)
            # Bold
            text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
            text = re.sub(r"__(.+?)__", r"<strong>\1</strong>", text)
            # Italic
            text = re.sub(r"\*(.+?)\*", r"<em>\1</em>", text)
            text = re.sub(r"_(.+?)_", r"<em>\1</em>", text)
            # Inline code
            text = re.sub(r"`(.+?)`", r"<code>\1</code>", text)
            # Links
            text = re.sub(r"\[(.+?)\]\((.+?)\)", r'<a href="\2">\1</a>', text)

            html_parts.append(f"<p>{text}</p>")

    # Close any remaining list
    if in_list and list_items:
        html_parts.append("<ul>" + "".join(list_items) + "</ul>")

    # Close any remaining code block
    if in_code_block and code_block_content:
        html_parts.append(f"<pre><code>{''.join(code_block_content)}</code></pre>")

    return "\n".join(html_parts) if html_parts else "<p></p>"


@router.post("", status_code=201)
async def import_document(file: UploadFile = File(...), db: Session = Depends(get_db)):
    """Import a document from a file.

    Supports:
    - .docx (Microsoft Word 2007+) - full formatting support via mammoth
    - .odt (OpenDocument Text) - full formatting support with tables, lists, bookmarks, comments
    - .doc (Legacy Word) - full formatting support with tables, lists, bookmarks, comments
    - .txt (Plain text)
    - .md (Markdown) - basic conversion to HTML
    - .html/.htm (HTML) - direct import

    Returns:
        Document ID and title for navigation to editor
    """
    html_content = ""
    odt_comments: list[dict] = []  # Comments extracted from ODT/DOC files
    filename = file.filename or "Untitled"
    title = filename.rsplit(".", 1)[0] if "." in filename else filename
    extension = filename.split(".")[-1].lower() if "." in filename else ""

    logger.info(f"Importing file: {filename} (extension: {extension})")

    try:
        file_content = await file.read()

        # Process based on file extension
        if extension == "docx":
            # DOCX - Use mammoth for high-quality conversion
            try:
                result = mammoth.convert_to_html(io.BytesIO(file_content))
                html_content = result.value

                if result.messages:
                    logger.warning(f"Mammoth warnings for {filename}: {result.messages}")
            except (KeyError, ValueError) as e:
                # Handle mammoth errors with malformed styles (e.g., 'parentstylename' is not in list)
                logger.warning(
                    f"Mammoth style error for {filename}: {str(e)}, trying style_map fallback"
                )
                try:
                    # Retry with style_map to ignore problematic styles
                    result = mammoth.convert_to_html(
                        io.BytesIO(file_content), style_map="p => p:fresh\nb => b\ni => i\nu => u"
                    )
                    html_content = result.value
                except Exception as retry_e:
                    # Final fallback: extract raw text from DOCX XML
                    logger.warning(
                        f"Mammoth retry failed for {filename}: {str(retry_e)}, using text extraction fallback"
                    )
                    try:
                        html_content = _extract_docx_text_fallback(file_content)
                        logger.info(
                            f"Successfully extracted text from {filename} using fallback method"
                        )
                    except Exception as fallback_e:
                        logger.error(
                            f"All DOCX extraction methods failed for {filename}: {str(fallback_e)}"
                        )
                        raise HTTPException(
                            status_code=400,
                            detail=(
                                "This document contains style definitions that cannot be processed. "
                                "Please try saving the document with a different name in Word "
                                "(File > Save As) to reset the styles, then upload again."
                            ),
                        ) from fallback_e

        elif extension == "odt":
            # ODT - Use comprehensive ODT parser with metadata extraction
            odt_result = extract_odt_with_metadata(file_content)
            html_content = odt_result["html"]
            odt_comments = odt_result.get("comments", [])

        elif extension == "doc":
            # Legacy DOC - Use comprehensive DOC parser with metadata extraction
            try:
                doc_result = extract_doc_with_metadata(file_content)
                html_content = doc_result["html"]
                # Merge any DOC comments into odt_comments for unified handling
                doc_comments = doc_result.get("comments", [])
                if doc_comments:
                    odt_comments.extend(doc_comments)
                logger.info(f"Successfully parsed {filename} using DOC parser")
            except Exception as doc_err:
                # Fallback to external converters if binary parsing fails
                logger.warning(
                    f"DOC parser failed for {filename}: {str(doc_err)}, falling back to external converters"
                )
                html_content = _convert_doc_file(file_content, filename)

        elif extension == "md":
            # Markdown - Convert to HTML
            text_content = file_content.decode("utf-8")
            html_content = _convert_markdown_to_html(text_content)

        elif extension in ("html", "htm"):
            # HTML - Direct import
            html_content = file_content.decode("utf-8")

            # Extract body if present
            body_match = re.search(
                r"<body[^>]*>(.*?)</body>", html_content, re.DOTALL | re.IGNORECASE
            )
            if body_match:
                html_content = body_match.group(1).strip()

        else:
            # Plain text or unknown - treat as text
            try:
                text_content = file_content.decode("utf-8")
            except UnicodeDecodeError:
                text_content = file_content.decode("latin-1")

            # Convert to paragraphs
            paragraphs = text_content.split("\n\n")
            html_parts = []
            for para in paragraphs:
                para = para.strip()
                if para:
                    para_html = _escape_html(para).replace("\n", "<br>")
                    html_parts.append(f"<p>{para_html}</p>")

            html_content = "\n".join(html_parts) if html_parts else "<p></p>"

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error processing file {filename}: {str(e)}", exc_info=True)
        raise HTTPException(status_code=400, detail=f"Failed to process file: {str(e)}") from e

    # Convert HTML to TipTap JSON format
    comment_positions: dict = {}  # For ODT/DOC files with comments
    try:
        if extension in ("odt", "doc") and odt_comments:
            # Use position-tracking converter for files with comments
            tiptap_content, comment_positions = html_to_tiptap_with_comments(html_content)
            tiptap_json = json.dumps(tiptap_content)
        else:
            tiptap_json = tiptap_to_json_string(html_content)
    except Exception as e:
        logger.error(f"Error converting HTML to TipTap for {filename}: {str(e)}", exc_info=True)
        # Fallback to simple paragraph
        tiptap_json = '{"type":"doc","content":[{"type":"paragraph","content":[{"type":"text","text":"Content could not be converted. Please try a different file format."}]}]}'

    # Create document
    doc_data = DocumentCreate(  # type: ignore[call-arg]
        title=title,
        owner_id=settings.default_user_id,  # the acting user (config.yaml login.user_id)
    )

    document = document_service.create_document(db, doc_data)
    logger.info(f"Created document {document.id}: {document.title}")

    # Create the initial block with the content
    block = Block(
        document_id=document.id,
        block_type="page",
        block_index=0,
        page_number=1,
        content=tiptap_json,
        is_deleted=False,
    )
    db.add(block)
    db.commit()

    logger.info(
        f"Created block for document {document.id} with {len(tiptap_json)} bytes of content"
    )

    # Create comments from ODT annotations if present
    comments_created = 0
    if odt_comments:
        for odt_comment in odt_comments:
            try:
                comment_id = odt_comment.get("id", "")

                # Parse the date from ISO format
                comment_date = None
                if odt_comment.get("date"):
                    try:
                        comment_date = datetime.fromisoformat(odt_comment["date"].replace("Z", "+00:00"))
                    except (ValueError, AttributeError):
                        comment_date = datetime.utcnow()
                else:
                    comment_date = datetime.utcnow()

                # Get position data from the tracked positions
                pos_info = comment_positions.get(comment_id, {})
                start_pos = pos_info.get("start", 0)
                end_pos = pos_info.get("end", start_pos)

                # Create position_data JSON with proper start/end for frontend
                position_data = json.dumps({
                    "start": start_pos,
                    "end": end_pos,
                    "from": start_pos,
                    "to": end_pos,
                    "selectedText": pos_info.get("selectedText", ""),
                    "odt_comment_id": comment_id,
                    "odt_author": odt_comment.get("author", "Unknown"),
                })

                # Create comment record
                comment = Comment(
                    document_id=document.id,
                    user_id=settings.default_user_id,  # the acting user (config.yaml login.user_id)
                    content=odt_comment.get("content", ""),
                    position_data=position_data,
                    block_id=block.id,
                    is_resolved=False,
                    created_at=comment_date,
                    updated_at=comment_date,
                )
                db.add(comment)
                comments_created += 1
            except Exception as comment_error:
                logger.warning(f"Failed to create comment from ODT: {comment_error}")

        if comments_created > 0:
            db.commit()
            logger.info(f"Created {comments_created} comments for document {document.id}")

    return {"id": document.id, "title": document.title}
