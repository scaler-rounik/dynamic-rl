"""Word RL MCP Server - main entry point.

One endpoint (``/mcp``) serving every tool.  The server's only input is ``RL_BACKEND_URL``:
each tool, reads included, goes through the Word backend's HTTP routes - the ones the web UI
itself calls.  It opens no database, imports no backend code and holds no credential.

Identity: no tool lets the caller choose who acted or when.  Documents are created, comments
written and deletions recorded as the app's current user, which the server asks the backend
for (``GET /api/health/config``); timestamps are set by the backend.

What a reading tool returns by default is what the open document shows: the text and the
active comment threads beside it.  Resolved comment threads (the Comments pane) and earlier
saved versions (the Version History panel) are returned by the calls that stand for opening
those: ``list_comments(status=...)`` / ``include_resolved=true`` and
``list_document_versions`` / ``get_document_version``.
"""

from __future__ import annotations

import logging
from typing import Annotated, Any

from fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import Field

from . import ui_feature_tools
from .adapters.argument_aliases import ArgumentAliases
from .adapters.error_shaping import FriendlyArgumentErrors
from .config import settings
from .tool_profile import apply_tool_profile
from .tools import comment_tools, content_tools, document_tools, extended_tools, format_tools

# Configure logging
logging.basicConfig(
    level=getattr(logging, settings.mcp_log_level.upper(), logging.INFO),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# What a client is told at initialize.  It opens with the place of this server in the
# workspace and the workspace's own date, then says where things are read and written.
INSTRUCTIONS = (
    "This is the practice's Word; the practice workspace has eight applications, each with its own server: "
    "QuickBooks, TaxJar, Excel, WhatsApp, Zoom, Word, Acrobat, Outlook. "
    "The workspace has its own current date, which is not the terminal's clock: list_users returns it as "
    "workspace_current_time (get_document_info and the tools that create a document return it too); use it where a "
    "document states today's date. The created_at / updated_at stamps on documents and comments are set by the Word "
    "server's clock.\n\n"
    "Reading. list_documents gives ids and titles and says whether the home page lists a document under My documents "
    "or Shared with me; every document tool takes the id or the exact title as "
    "'filename' (document_id and document_name_or_id are accepted as other names for it). get_document_text returns what the open document shows: the text, block by block (struck-through "
    "text is marked ~~like this~~), and comments_beside_text, the active comment threads shown next to the text. "
    "Two things are not on the page and have their own calls, as in the app. Resolved comment threads are listed in "
    "the Comments pane: list_comments with status='resolved' or status='all' (its default, like the page, is the "
    "active threads). Earlier saved versions are in Version History: list_document_versions lists them and "
    "get_document_version reads one. get_document_structure gives the paragraph_index / table_index numbers the "
    "editing tools take and, with include_formatting, which stretch of a paragraph is bold or struck through.\n\n"
    "Writing. create_new_document starts a new document (File > New) and duplicate_document makes a copy of one; "
    "add_heading, add_paragraph, add_list and add_table append to "
    "it, the insert_*_near_text tools and insert_text place content next to existing text, insert_table, insert_link, "
    "insert_emoji and insert_symbol do what the Insert ribbon does, apply_text_formatting "
    "formats a passage, replace_text / search_and_replace change wording, add_comment_on_text puts a comment on a "
    "passage. Text is found literally inside one paragraph, list item or table cell; when nothing is found the "
    "answer says how the document words the passage. Everything is written as the app's current user (list_users); "
    "no tool takes an author or a date."
)

# Initialize FastMCP server
mcp = FastMCP(settings.mcp_server_name, instructions=INSTRUCTIONS)

DOC = "Document id (e.g. '12'; the number 12 works too) or exact document title; a trailing '.docx' is ignored. If several documents share the title the call is rejected - pass the id."
IncludeResolved = Annotated[bool, Field(description="false (default): the active threads, which the page shows beside the text. true: also the resolved threads, which only the Comments pane lists.")]
Filename = Annotated[str, Field(description=DOC)]
BlockIndex = Annotated[int, Field(description="Index of a top-level block (0-based) as listed by get_document_structure.")]
NearText = Annotated[str | None, Field(description="Text of the block to insert next to (the first paragraph, heading, list or table containing it). Omit it and target_paragraph_index to append at the end of the document.")]
NearIndex = Annotated[int | None, Field(description="Index of the top-level block to insert next to (from get_document_structure); takes precedence over target_text.")]
Position = Annotated[str, Field(description="'after' (default) or 'before' the target block.")]
FontName = Annotated[str | None, Field(description="A font from the editor's Font dropdown, e.g. 'Calibri', 'Arial', 'Times New Roman' (see list_editor_options('fonts')).")]
FontSize = Annotated[float | None, Field(description="Font size in points, 1-400.")]
Color = Annotated[str | None, Field(description="Text colour as hex ('#FF0000') or a palette colour name ('Red').")]


def _ro(title: str) -> ToolAnnotations:
    return ToolAnnotations(title=title, readOnlyHint=True)


def _write(title: str, destructive: bool = False) -> ToolAnnotations:
    return ToolAnnotations(title=title, readOnlyHint=False, destructiveHint=destructive, openWorldHint=False)


# ==========================================================================
# Documents
# ==========================================================================

@mcp.tool(annotations=_write("Create Word Document"))
async def create_document(
    filename: Annotated[str, Field(description="Title of the new document (1-512 characters). Titles carry no file extension: a trailing '.docx' is dropped.")],
    title: Annotated[str | None, Field(description="Title to use instead of filename (same rules).")] = None,
) -> str:
    """Create a new, empty Word document owned by the app's current user.

    Same result as create_new_document. The stored title is the name without '.docx'
    (returned as document_name); use the returned document_id to write to it. The result
    also carries workspace_current_time: the workspace's current date, which is the date to
    use where the document states today's date (not the terminal's clock).
    Rejects an empty title and one longer than 512 characters.
    """
    return await document_tools.create_document(filename, title)


@mcp.tool(annotations=_ro("Get Document Text"))
async def get_document_text(filename: Filename) -> str:
    """Read a document as the open page shows it: the whole text, one block per line, and the comments beside the text.

    Paragraphs and headings are one line each; list items are prefixed with '- ', '1. ' or,
    in a checklist, '[x] ' (ticked) / '[ ] ' (not ticked); a table row is one line with cells
    separated by ' | '; struck-through text is wrapped in ~~...~~; a picture is a line
    '[image: <alt text, title or address>]' ('embedded image/png' for a picture stored in the
    document itself) and a page break a line '----- page break -----';
    an emoji is its character and a link is shown by its text (addresses:
    get_document_structure with include_formatting). comments_beside_text holds
    the active comment threads - who wrote what on which passage, with replies - as the page
    shows them next to the text. The page shows neither resolved comment threads nor earlier
    versions: resolved threads are listed in the Comments pane (list_comments with
    status='resolved' or 'all'), earlier versions in Version History
    (list_document_versions, then get_document_version). Use get_document_structure for
    block indexes and formatting.
    """
    return await document_tools.get_document_text(filename)


@mcp.tool(annotations=_ro("Get Document Info"))
async def get_document_info(filename: Filename) -> str:
    """Get a document's metadata and counts: title, owner, folder, pages, blocks, tables, words (counted as the status bar counts them), the active comment threads shown beside the text, timestamps and page settings.

    created_at / updated_at are stamped by the Word server's clock; workspace_current_time is
    the workspace's current date. Resolved comment threads and saved versions are not counted
    here, as the open document does not show them: the Comments pane (list_comments with
    status='resolved' or 'all') and Version History (list_document_versions) list them.
    """
    return await document_tools.get_document_info(filename)


@mcp.tool(annotations=_ro("Get Document Outline"))
async def get_document_outline(filename: Filename) -> str:
    """List a document's headings in order with their level and paragraph_index."""
    return await document_tools.get_document_outline(filename)


@mcp.tool(annotations=_ro("List Available Documents"))
async def list_available_documents(
    directory: Annotated[str, Field(description="Ignored (documents are not stored in directories); kept for compatibility.")] = ".",
) -> str:
    """List the titles of all documents. Use list_documents to also get ids, owners and dates."""
    return await document_tools.list_available_documents(directory)


@mcp.tool(annotations=_write("Copy Document"))
async def copy_document(
    source_filename: Annotated[str, Field(description="The document to copy: " + DOC)],
    destination_filename: Annotated[str | None, Field(description="Title of the copy (1-512 characters; a trailing '.docx' is dropped). Omit it to get 'Copy of <original title>'.")] = None,
) -> str:
    """Create a copy of a document with all its pages; the original is not changed.

    The copy gets a new id (new_document_id), keeps the original's owner, folder and page
    settings, and has no comments. Same route as duplicate_document, whose default title is
    '<title> - Copy'.
    """
    return await document_tools.copy_document(source_filename, destination_filename)


# ==========================================================================
# Writing content (whole blocks)
# ==========================================================================

HeadingBold = Annotated[bool | None, Field(description="true stores a bold mark on the heading text. A heading has none of its own: the editor draws Heading 1-3 bold from the style.")]


@mcp.tool(annotations=_write("Add Heading"))
async def add_heading(
    filename: Filename,
    text: Annotated[str, Field(description="The heading text.")],
    level: Annotated[int, Field(description="Heading level 1-4 (1 = top level).")] = 1,
    font_name: FontName = None,
    font_size: FontSize = None,
    bold: HeadingBold = None,
    italic: Annotated[bool | None, Field(description="true makes the heading text italic.")] = None,
    border_bottom: Annotated[bool, Field(description="Not supported by this editor for headings; ignored (the result says so).")] = False,
) -> str:
    """Append a heading at the end of a document (in a new document it becomes the first line).

    The heading is stored as the Styles gallery stores it: a heading of that level whose
    text carries no bold mark (the editor draws Heading 1-3 bold from the style); bold=true
    stores the text itself as bold. To put a heading somewhere else use
    insert_header_near_text. Rejects levels other than 1-4, fonts that are not in the Font
    dropdown and sizes outside 1-400.
    """
    return await content_tools.add_heading(filename, text, level, font_name, font_size, bold, italic, border_bottom)


@mcp.tool(annotations=_write("Add Paragraph"))
async def add_paragraph(
    filename: Filename,
    text: Annotated[str, Field(description="The paragraph text. A line break (\\n) starts a new paragraph.")],
    style: Annotated[str | None, Field(description="Optional Styles gallery entry: Normal, No Spacing, Title, Subtitle, List Paragraph, Quote, Heading 1-4, or a character style (Emphasis, Strong, ...).")] = None,
    font_name: FontName = None,
    font_size: FontSize = None,
    bold: Annotated[bool | None, Field(description="true makes the whole paragraph bold.")] = None,
    italic: Annotated[bool | None, Field(description="true makes the whole paragraph italic.")] = None,
    color: Color = None,
) -> str:
    """Append a paragraph of text at the end of a document (in a new document it becomes the first line).

    The formatting options apply to the whole paragraph; to format part of it (bold, italic,
    strikethrough, ...) call apply_text_formatting afterwards. To put a paragraph somewhere
    else use insert_line_or_paragraph_near_text; to add text inside an existing paragraph use
    insert_text. For lists and checklists use add_list.
    """
    return await content_tools.add_paragraph(filename, text, style, font_name, font_size, bold, italic, color)


@mcp.tool(annotations=_write("Add Table"))
async def add_table(
    filename: Filename,
    rows: Annotated[int, Field(description="Number of rows, including the header row (1-100).")],
    cols: Annotated[int, Field(description="Number of columns (1-20).")],
    data: Annotated[list[list[Any]] | None, Field(description="Cell texts, one list per row (first row = header row). Rows and cells that are left out stay empty; data must fit rows x cols.")] = None,
) -> str:
    """Append a table at the end of a document; the first row is the header row.

    Returns table_index for the table tools (get_table, set_table_style,
    set_table_cell_shading, insert_table_row, format_table_cell_text, ...).
    """
    return await content_tools.add_table(filename, rows, cols, data)


@mcp.tool(annotations=_write("Add Page Break"))
async def add_page_break(filename: Filename) -> str:
    """Start a new page at the end of a document; what is added next goes on the new page."""
    return await content_tools.add_page_break(filename)


@mcp.tool(annotations=_write("Delete Paragraph", destructive=True))
async def delete_paragraph(filename: Filename, paragraph_index: BlockIndex) -> str:
    """Delete one top-level block (a paragraph, heading, whole list or whole table) by its index.

    Indexes of the blocks behind it shift down by one. Rejects an index that is out of range.
    """
    return await content_tools.delete_paragraph(filename, paragraph_index)


@mcp.tool(annotations=_write("Search and Replace", destructive=True))
async def search_and_replace(
    filename: Filename,
    find_text: Annotated[str, Field(description="Text to find (literal, case-sensitive; matched inside one paragraph, list item or table cell, also across differently formatted text).")],
    replace_text: Annotated[str, Field(description="Replacement text; an empty string deletes the found text.")],
) -> str:
    """Replace every occurrence of a text in a document (case-sensitive), as the editor's Replace All does.

    Returns the number of replacements; when nothing matched it is 0 and hint says how the
    document words the passage, if it has it. A replacement takes the format of the first
    replaced character: found text that runs over differently formatted parts (a bold label
    followed by plain text) comes back in the first format throughout, and the result
    reports it - replace only the words that change to keep the rest. replace_text does the
    same with case-insensitive and whole-word matching and can replace a single occurrence.
    """
    return await content_tools.search_and_replace(filename, find_text, replace_text)


@mcp.tool(annotations=_write("Insert Header Near Text"))
async def insert_header_near_text(
    filename: Filename,
    target_text: NearText = None,
    header_title: Annotated[str, Field(description="The heading text.")] = "",
    position: Position = "after",
    header_style: Annotated[str, Field(description="'Heading 1', 'Heading 2', 'Heading 3' or 'Heading 4'.")] = "Heading 1",
    target_paragraph_index: NearIndex = None,
    bold: HeadingBold = None,
    italic: Annotated[bool | None, Field(description="true makes the heading text italic.")] = None,
    font_name: FontName = None,
    font_size: FontSize = None,
) -> str:
    """Insert a heading before or after an existing block (found by text or by index).

    The heading is stored as the Styles gallery stores it: a heading of that level whose
    text carries no bold mark (the editor draws Heading 1-3 bold from the style); bold=true
    stores the text itself as bold, as add_heading does. Rejects a target that cannot be
    found; with no target the heading is appended.
    """
    return await content_tools.insert_header_near_text(
        filename, target_text, header_title, position, header_style, target_paragraph_index,
        bold, italic, font_name, font_size,
    )


@mcp.tool(annotations=_write("Insert List Near Text"))
async def insert_numbered_list_near_text(
    filename: Filename,
    target_text: NearText = None,
    list_items: Annotated[list[Any] | None, Field(description="The items: texts, or for a checklist objects like {'text': 'File the return', 'checked': true}.")] = None,
    position: Position = "after",
    target_paragraph_index: NearIndex = None,
    bullet_type: Annotated[str, Field(description="'bullet' (default), 'number' (numbered list) or 'checklist' (task list with checkboxes).")] = "bullet",
) -> str:
    """Insert a bulleted list, numbered list or checklist before or after an existing block.

    Same as add_list with a target. Rejects an empty list and a target that cannot be found.
    """
    return await content_tools.insert_numbered_list_near_text(
        filename, target_text, list_items, position, target_paragraph_index, bullet_type,
    )


@mcp.tool(annotations=_write("Insert Paragraph Near Text"))
async def insert_line_or_paragraph_near_text(
    filename: Filename,
    target_text: NearText = None,
    line_text: Annotated[str, Field(description="The paragraph text. A line break (\\n) starts a new paragraph.")] = "",
    position: Position = "after",
    line_style: Annotated[str | None, Field(description="Optional Styles gallery entry (Normal, Title, Subtitle, Quote, Heading 1-4, ...).")] = None,
    target_paragraph_index: NearIndex = None,
) -> str:
    """Insert a new paragraph before or after an existing block (found by text or by index).

    Rejects a target that cannot be found; with no target the paragraph is appended.
    """
    return await content_tools.insert_line_or_paragraph_near_text(
        filename, target_text, line_text, position, line_style, target_paragraph_index,
    )


@mcp.tool(annotations=_write("Replace Block Below Header", destructive=True))
async def replace_paragraph_block_below_header(
    filename: Filename,
    header_text: Annotated[str, Field(description="Text the heading contains (case-insensitive).")],
    new_paragraphs: Annotated[list[Any], Field(description="The new paragraphs: texts, or objects like {'text': ..., 'style': 'Quote'}.")],
) -> str:
    """Replace everything between a heading and the next heading with new paragraphs.

    All blocks of that section (paragraphs, lists, tables) are deleted. Rejects a heading
    that cannot be found and lists the document's headings.
    """
    return await content_tools.replace_paragraph_block_below_header(filename, header_text, new_paragraphs)


# ==========================================================================
# Formatting by position / cell / occurrence
# ==========================================================================

Flag = Annotated[bool | None, Field(description="true = apply, false = remove, omitted = leave as it is.")]


@mcp.tool(annotations=_write("Format Text", destructive=True))
async def format_text(
    filename: Filename,
    paragraph_index: BlockIndex,
    start_pos: Annotated[int, Field(description="First character to format (0-based offset in the paragraph's text).")],
    end_pos: Annotated[int, Field(description="Offset just behind the last character to format.")],
    bold: Flag = None,
    italic: Flag = None,
    underline: Flag = None,
    color: Color = None,
    font_size: FontSize = None,
    font_name: FontName = None,
) -> str:
    """Format a character range of one paragraph or heading (bold, italic, underline, colour, font).

    Use apply_text_formatting when you know the text rather than its offsets (it also does
    strikethrough, highlight, subscript and superscript). Rejects a block that is not a
    paragraph or heading and a range outside its text.
    """
    return await format_tools.format_text(
        filename, paragraph_index, start_pos, end_pos, bold, italic, underline, color, font_size, font_name,
    )


@mcp.tool(annotations=_write("Format Table Cell Text", destructive=True))
async def format_table_cell_text(
    filename: Filename,
    table_index: Annotated[int, Field(description="0-based index of the table in document order.")],
    row_index: Annotated[int, Field(description="0-based row of the cell.")],
    col_index: Annotated[int, Field(description="0-based column of the cell.")],
    text_content: Annotated[str | None, Field(description="New text for the cell (replaces what is there). Omit to keep the text and only format it.")] = None,
    bold: Flag = None,
    italic: Flag = None,
    underline: Flag = None,
    color: Color = None,
    font_size: FontSize = None,
    font_name: FontName = None,
) -> str:
    """Set the text of a table cell and/or format the text in it."""
    return await format_tools.format_table_cell_text(
        filename, table_index, row_index, col_index, text_content, bold, italic, underline, color, font_size, font_name,
    )


@mcp.tool(annotations=_write("Format All Occurrences", destructive=True))
async def format_all_occurrences(
    filename: Filename,
    text_to_format: Annotated[str, Field(description="The exact text to format (matched inside one paragraph).")],
    bold: Flag = None,
    italic: Flag = None,
    underline: Flag = None,
    color: Color = None,
    font_size: FontSize = None,
    font_name: FontName = None,
    match_case: Annotated[bool, Field(description="Match case-sensitively (default true).")] = True,
    occurrence_index: Annotated[int | None, Field(description="Format only this occurrence (0 = first); omit to format every occurrence.")] = None,
) -> str:
    """Format every occurrence of a text in a document, or one occurrence by index.

    Rejects text that is not found. For strikethrough, highlight, subscript or superscript
    use apply_text_formatting.
    """
    return await format_tools.format_all_occurrences(
        filename, text_to_format, bold, italic, underline, color, font_size, font_name, match_case, occurrence_index,
    )


# ==========================================================================
# Reading text
# ==========================================================================

@mcp.tool(annotations=_ro("Get Paragraph Text"))
async def get_paragraph_text(filename: Filename, paragraph_index: BlockIndex) -> str:
    """Get the full text of one top-level block by its index (a list or table is returned line by line)."""
    return await extended_tools.get_paragraph_text(filename, paragraph_index)


@mcp.tool(annotations=_ro("Find Text in Document"))
async def find_text_in_document(
    filename: Filename,
    text_to_find: Annotated[str, Field(description="Text to look for (literal; matched inside one paragraph, list item or table cell).")],
    match_case: Annotated[bool, Field(description="Match case-sensitively (default true).")] = True,
    whole_word: Annotated[bool, Field(description="Only match whole words.")] = False,
) -> str:
    """Find every occurrence of a text: the block it is in (paragraph_index), its character offsets and surrounding context.

    occurrence_index in the result is the number the editing tools take to pick one occurrence.
    When nothing is found, hint says why if the document has the passage in another form:
    other quotes, dashes or capitals (with the document's own wording), a passage that runs
    over two paragraphs or table cells, or a word found only inside longer words.
    """
    return await extended_tools.find_text_in_document(filename, text_to_find, match_case, whole_word)


# ==========================================================================
# Comments
# ==========================================================================

@mcp.tool(annotations=_write("Create Comment"))
async def create_comment(
    document_name_or_id: Annotated[str, Field(description=DOC)],
    newComment: Annotated[str, Field(description="The comment text (must not be empty).")],
) -> str:
    """Add a comment to a document as a whole.

    The comment is attached to the document, not to any text (it has no anchor). To comment
    on a passage - a reviewer comment on a sentence, a figure or a heading - use
    add_comment_on_text. The comment is written as the app's current user.
    """
    return await comment_tools.create_new_comment(document_name_or_id, newComment)


@mcp.tool(annotations=_write("Reply to Comment"))
async def reply_to_comment(
    comment_id: Annotated[str, Field(description="Id of the comment to reply to (see list_comments).")],
    document_name_or_id: Annotated[str, Field(description="The document the comment is in: " + DOC)],
    newComment: Annotated[str, Field(description="The reply text (must not be empty).")],
) -> str:
    """Reply to an existing comment; the reply joins that comment's thread.

    The reply is written as the app's current user. Rejects a comment id that does not exist
    or that belongs to another document.
    """
    return await comment_tools.reply_to_comment(comment_id, document_name_or_id, newComment)


@mcp.tool(annotations=_ro("Get All Comments"))
async def get_all_comments(filename: Filename, include_resolved: IncludeResolved = False) -> str:
    """Get the comment threads of a document with their replies: by default the active ones, which the page shows beside the text.

    Each comment has its author, text, is_resolved, the passage it is attached to
    (anchored_text) and where that passage is now (anchor). A resolved thread is not shown
    on the page; the Comments pane lists it - pass include_resolved=true to get those
    threads too. list_comments returns the same threads and can filter by status or text.
    """
    return await comment_tools.get_all_comments(filename, include_resolved)


@mcp.tool(annotations=_ro("Get Comments by Author"))
async def get_comments_by_author(
    filename: Filename,
    author: Annotated[str, Field(description="Name of the comment's writer (or part of it, case-insensitive) or a user id. This only filters what is returned.")],
    include_resolved: IncludeResolved = False,
) -> str:
    """Get the comments and replies a given person wrote in a document's active threads, the ones the page shows beside the text.

    include_resolved=true also searches the resolved threads, which the Comments pane lists.
    """
    return await comment_tools.get_comments_by_author(filename, author, include_resolved)


@mcp.tool(annotations=_ro("Get Comments for Paragraph"))
async def get_comments_for_paragraph(
    filename: Filename, paragraph_index: BlockIndex, include_resolved: IncludeResolved = False,
) -> str:
    """Get the comment threads attached to text inside one top-level block: the active ones, shown beside it on the page.

    include_resolved=true adds the resolved threads on that block, which the Comments pane lists.
    """
    return await comment_tools.get_comments_for_paragraph(filename, paragraph_index, include_resolved)


ORIGINAL_TOOL_NAMES: frozenset[str] = frozenset({
    "create_document", "get_document_text", "get_document_info", "get_document_outline",
    "list_available_documents", "copy_document", "add_heading", "add_paragraph", "add_table",
    "add_page_break", "delete_paragraph", "search_and_replace", "insert_header_near_text",
    "insert_numbered_list_near_text", "insert_line_or_paragraph_near_text",
    "replace_paragraph_block_below_header", "format_text", "format_table_cell_text",
    "format_all_occurrences", "get_paragraph_text", "find_text_in_document", "create_comment",
    "reply_to_comment", "get_all_comments", "get_comments_by_author", "get_comments_for_paragraph",
})

# ==========================================================================
# UI-feature tools (registered from ui_feature_tools.py)
# ==========================================================================

ui_feature_tools.register(mcp)
# Argument mistakes come back as one readable sentence instead of a pydantic dump.
mcp.add_middleware(FriendlyArgumentErrors(ORIGINAL_TOOL_NAMES | ui_feature_tools.UI_FEATURE_TOOL_NAMES))
# An argument given under its other known name (document_id for filename, replace_text for
# replace_with, ...) or a numeric id is put right before the tool's arguments are validated.
mcp.add_middleware(ArgumentAliases())

# ==========================================================================
# Tool profile (MCP_TOOL_PROFILE) - the one place it is applied
# ==========================================================================
# Every tool is registered above.  Unset, empty or 'full' leaves the server as it is; 'tasks'
# limits tools/list and tools/call to src/profiles/tasks.json; any other value stops here.
ACTIVE_TOOL_PROFILE: str = apply_tool_profile(
    mcp, ORIGINAL_TOOL_NAMES | ui_feature_tools.UI_FEATURE_TOOL_NAMES, settings.mcp_tool_profile
)


def run_server() -> None:
    """Start the MCP server."""
    logger.info(f"Starting {settings.mcp_server_name}")
    logger.info(f"Backend URL: {settings.rl_backend_url}")
    logger.info(f"Transport: {settings.mcp_transport}")
    logger.info(f"Tool profile: {ACTIVE_TOOL_PROFILE}")

    if settings.mcp_transport == "stdio":
        mcp.run(transport="stdio")
    elif settings.mcp_transport == "streamable-http":
        logger.info(f"Server running on http://{settings.mcp_host}:{settings.mcp_port}{settings.mcp_path}")
        mcp.run(
            transport="streamable-http",
            host=settings.mcp_host,
            port=settings.mcp_port,
            path=settings.mcp_path
        )
    else:
        logger.error(f"Unsupported transport: {settings.mcp_transport}")
        raise ValueError(f"Unsupported transport: {settings.mcp_transport}")


if __name__ == "__main__":
    run_server()
