"""Registration of the tools that cover the editor UI's feature list.

``server.py`` registers the original 26 tools; :func:`register` adds the tools below to the
same FastMCP instance (same endpoint, one ``tools/list``).  Each of them performs one thing a
user does in the Word UI and goes through the backend route the UI calls for it, so the stored
state is the state the UI would have produced.  No tool takes the acting user or a timestamp
as input: the backend's current user and clock are used.

Conventions shared by these tools
---------------------------------
* ``filename`` - a document id (``"12"``) or its exact title (a trailing ``.docx`` is ignored).
  A title shared by several documents is rejected with the candidate ids; nothing is ever
  applied to more than one document.
* ``paragraph_index`` - index of a top-level block as numbered by ``get_document_structure``
  (the same numbering ``get_paragraph_text`` / ``find_text_in_document`` use).
* ``target_text`` - text contained in the paragraph to act on; finds paragraphs anywhere,
  including inside list items and table cells.
* Success returns a JSON object with ``"success": true``; failures are MCP tool errors whose
  message names the argument and the reason.
"""

from __future__ import annotations

from typing import Annotated

from fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import Field

from .tools import (
    comment_admin_tools,
    content_tools,
    document_admin_tools,
    insert_tools,
    layout_tools,
    list_tools,
    paragraph_tools,
    replace_tools,
    structure_tools,
    table_tools,
    text_format_tools,
    version_tools,
)

# ---------------------------------------------------------------------------
# shared parameter descriptions
# ---------------------------------------------------------------------------

Filename = Annotated[
    str,
    Field(description="Document id (e.g. '12'; the number 12 works too) or exact document title; a trailing "
                      "'.docx' is ignored. If several documents share the title the call is rejected - pass the id."),
]
ParagraphIndex = Annotated[
    int | None,
    Field(description="Index of a top-level block (0-based) as listed by get_document_structure. "
                      "Selects every paragraph inside that block."),
]
TargetText = Annotated[
    str | None,
    Field(description="Text the paragraph contains; the first paragraph (or heading) containing it is used, "
                      "including paragraphs inside list items and table cells. Combine with paragraph_index "
                      "to search only inside that block."),
]
TableIndex = Annotated[int, Field(description="0-based index of the table in document order (see get_table / get_document_structure).")]
CursorTarget = Annotated[
    str | None,
    Field(description="Existing document text to place the cursor next to (matched inside one paragraph, "
                      "case-sensitive first). Omit it and paragraph_index to use the end of the document."),
]
CursorPosition = Annotated[
    str,
    Field(description="'after' (default) or 'before': which side of target_text the cursor is on; with only "
                      "paragraph_index it means the end / start of that block."),
]
OccurrenceIndex = Annotated[int, Field(description="Which occurrence of the text to use when it occurs more than once (0 = first).")]
CommentId = Annotated[int, Field(description="Id of the comment or reply (see list_comments).")]


def _ro(title: str) -> ToolAnnotations:
    return ToolAnnotations(title=title, readOnlyHint=True)


def _write(title: str, destructive: bool) -> ToolAnnotations:
    return ToolAnnotations(title=title, readOnlyHint=False, destructiveHint=destructive, openWorldHint=False)


def register(mcp: FastMCP) -> None:
    """Register the UI-feature tools on *mcp*."""

    # ======================================================================
    # Discovery / read tools
    # ======================================================================

    @mcp.tool(annotations=_ro("List Documents"))
    async def list_documents(
        title_contains: Annotated[str | None, Field(description="Only documents whose title contains this text (case-insensitive).")] = None,
        owner_id: Annotated[int | None, Field(description="Only documents owned by this user id.")] = None,
        include_deleted: Annotated[bool, Field(description="Also list soft-deleted documents.")] = False,
        section: Annotated[str, Field(description="'all' (default), 'mine' (the home page's My documents: owned by the current user) or 'shared' (its Shared tab: documents another user shared with the current user).")] = "all",
    ) -> str:
        """List documents with their ids, titles, owners, where the home page lists them, folders and timestamps.

        Use this to find the id of a document before reading or editing it
        (list_available_documents only returns titles). listed_under is 'My documents' for the
        current user's own documents and 'Shared with me' for documents others shared with
        them (the home page's Shared tab). Deleted documents are hidden unless include_deleted
        is true.
        """
        return await document_admin_tools.list_documents(title_contains, owner_id, include_deleted, section)

    @mcp.tool(annotations=_ro("List Users"))
    async def list_users() -> str:
        """List the app's users (id, name, email), which one is the current user, and the workspace's current date and time.

        Everything written through these tools is written as the current user. Use the ids to
        @mention people in a comment (mentioned_user_ids) or to read who wrote or owns something.
        workspace_current_time is today in the workspace - the date to use where a document
        states today's date; it is not the terminal's clock. created_at / updated_at stamps are
        set by the Word server's clock.
        """
        return await document_admin_tools.list_users()

    @mcp.tool(annotations=_ro("Get Document Structure"))
    async def get_document_structure(
        filename: Filename,
        include_formatting: Annotated[bool, Field(description="Also report non-default paragraph attributes and the marks used in each block and list item (bold, italic, strike, ...). 'marks' lists every mark used somewhere in the block; where parts of it are formatted differently, 'runs' lists each stretch of text with its own marks.")] = False,
        full_text: Annotated[bool, Field(description="Return each block's complete text. By default long text is clipped (paragraphs at 160 characters, list items at 100) and ends with '...'.")] = False,
    ) -> str:
        """Outline every top-level block of a document: paragraph_index, page, type and text.

        Lists show their items (with checked state for checklists), tables their table_index
        and size, images their source. Call this first to get the paragraph_index / table_index
        values the editing tools take. Text is a clipped preview unless full_text is true; to
        read the document use get_document_text. With include_formatting, 'runs' tells which
        stretch of a paragraph or list item is bold or struck through (text inside table cells:
        get_paragraph_formatting). A block with an active comment beside it carries
        open_comment_ids (read the comments with get_document_text or list_comments).
        """
        return await structure_tools.get_document_structure(filename, include_formatting, full_text)

    @mcp.tool(annotations=_ro("Get Paragraph Formatting"))
    async def get_paragraph_formatting(
        filename: Filename,
        paragraph_index: Annotated[int, Field(description="Index of the top-level block (0-based, from get_document_structure).")],
        compact: Annotated[bool, Field(description="false (default): the stored JSON of the block, every attribute included. true: the same block as text, marks, differently formatted runs and the attributes that are not the editor's defaults - much shorter for a table or a long list.")] = False,
    ) -> str:
        """Return the stored TipTap JSON of one block: its attributes and every text run with its marks.

        Use this to verify formatting (bold, colour, alignment, list or table structure) before
        or after an edit. The stored JSON of a table runs to tens of thousands of characters
        (the result says so in 'note'); compact=true returns the same block - every cell, its
        text, marks and runs - without the attributes the editor fills in by default.
        """
        return await structure_tools.get_paragraph_formatting(filename, paragraph_index, compact)

    @mcp.tool(annotations=_ro("Get Table"))
    async def get_table(filename: Filename, table_index: TableIndex = 0) -> str:
        """Read a table: size, style, and each cell's row_index / col_index, text, header flag and shading.

        Use this before changing a table's style, shading cells or inserting / deleting rows and
        columns, to get the row and column indexes those tools take.
        """
        return await table_tools.get_table(filename, table_index)

    @mcp.tool(annotations=_ro("Get Document Page Settings"))
    async def get_document_settings(filename: Filename) -> str:
        """Read a document's page layout: page size, margins, orientation, page colour, page border and line numbering."""
        return await layout_tools.get_document_settings(filename)

    @mcp.tool(annotations=_ro("List Comments"))
    async def list_comments(
        filename: Filename,
        status: Annotated[str, Field(description="'open' (default): the active threads, which the page shows beside the text. 'resolved': the resolved threads, as the Comments pane lists them with its 'Resolved only' filter. 'all': both, as the Comments pane lists them without a filter.")] = "open",
        text_contains: Annotated[str | None, Field(description="Only threads whose comment text, reply text or anchored document text contains this (case-insensitive).")] = None,
    ) -> str:
        """List a document's comment threads: ids, authors, text, resolved state, the document text each comment is attached to, and replies.

        By default the active threads are listed - the ones the page shows beside the text. A
        resolved thread is not shown on the page; the Comments pane lists it: pass
        status='resolved' for the resolved threads or status='all' for every thread.
        Each thread has anchored_text (the passage it was put on) and anchor (page,
        paragraph_index and from / to of that passage now; matches_anchored_text is false when
        the text was edited after the comment was made). Use the comment_id with
        reply_to_comment, edit_comment, resolve_comment, unresolve_comment and delete_comment.
        """
        return await comment_admin_tools.list_comments(filename, status, text_contains)

    @mcp.tool(annotations=_ro("List Bookmarks"))
    async def list_bookmarks(filename: Filename) -> str:
        """List the bookmarks stored in a document's text (id, name, block and bookmarked text)."""
        return await insert_tools.list_bookmarks(filename)

    @mcp.tool(annotations=_ro("List Stock Images"))
    async def list_stock_images(
        group: Annotated[str | None, Field(description="Dialog tab to list: 'stock-images', 'cutout-people' or 'stickers'.")] = None,
        search: Annotated[str | None, Field(description="Only images whose title contains this text (case-insensitive).")] = None,
        limit: Annotated[int, Field(description="How many images to return in one call (1-200, default 50).")] = 50,
        offset: Annotated[int, Field(description="How many matching images to skip (0 = from the first); pass the next_offset of the previous result to get the following ones.")] = 0,
    ) -> str:
        """List the images of the editor's Stock Images dialog (id, title, group, url), 50 at a time.

        Use this to choose the image for insert_stock_image. The result gives total (all
        matching images), has_more and next_offset - pass offset=next_offset for the following
        ones, or narrow the list with search / group.
        """
        return await insert_tools.list_stock_images(group, search, limit, offset)

    @mcp.tool(annotations=_ro("List Editor Options"))
    async def list_editor_options(
        option_type: Annotated[str, Field(description="One of: fonts, font_sizes, theme_colors, standard_colors, highlight_colors, "
                                                      "cell_shading_colors, table_styles, symbols, emojis, bullets, numbering, checklist_styles, "
                                                      "text_styles, page_sizes, margin_presets, borders.")],
    ) -> str:
        """List the fixed choices a ribbon control of the editor offers (fonts, colours, table styles, symbols, emojis, ...).

        Use this when a formatting tool rejects a value or you need the exact names it accepts.
        """
        return await structure_tools.list_editor_options(option_type)

    @mcp.tool(annotations=_ro("List Document Versions"))
    async def list_document_versions(filename: Filename) -> str:
        """List a document's saved versions, as the Version History panel (File > Version History) lists them: number, description, who saved it and when, auto-save or not.

        The open document shows nothing of its earlier versions; this is the call that opens
        the panel. Each saved version holds the document's content at that moment; read one
        with get_document_version, for example to see what an earlier draft said. The current
        content is not a version (use get_document_text).
        """
        return await version_tools.list_document_versions(filename)

    @mcp.tool(annotations=_ro("Get Document Version"))
    async def get_document_version(
        filename: Filename,
        version_number: Annotated[int, Field(description="The version to read (version_number from list_document_versions).")],
    ) -> str:
        """Read the text of one saved version of a document (selecting it in the Version History panel), in the same form as get_document_text.

        Use it to compare an earlier version with the current text. Rejects a version number
        the document does not have and lists the ones it has.
        """
        return await version_tools.get_document_version(filename, version_number)

    # ======================================================================
    # Document management (File menu)
    # ======================================================================

    @mcp.tool(annotations=_write("Create New Document", destructive=False))
    async def create_new_document(
        title: Annotated[str, Field(description="Document title (1-512 characters), stored exactly as given. The File > New default is 'Untitled Document'.")] = "Untitled Document",
    ) -> str:
        """Create a new blank document, exactly as File > New does.

        The document belongs to the app's current user. Returns document_id; write to it with
        add_heading, add_paragraph, add_list, add_table and the formatting tools. Rejects an
        empty title and one longer than 512 characters.
        """
        return await document_admin_tools.create_new_document(title)

    @mcp.tool(annotations=_write("Rename Document", destructive=True))
    async def rename_document(
        filename: Filename,
        new_title: Annotated[str, Field(description="The new title (1-512 characters; surrounding spaces are trimmed).")],
    ) -> str:
        """Rename a document (the title shown in the document header and document list).

        Rejects an empty title or one longer than 512 characters. Renaming to the current title
        changes nothing.
        """
        return await document_admin_tools.rename_document(filename, new_title)

    @mcp.tool(annotations=_write("Duplicate Document", destructive=False))
    async def duplicate_document(
        filename: Filename,
        new_title: Annotated[str | None, Field(description="Title of the copy (1-512 characters; surrounding spaces are trimmed). Omit it to get the name the editor's dialog proposes: '<original title> - Copy'.")] = None,
    ) -> str:
        """Create a copy of a document with all its pages, as File > Create a Copy > Create a copy online does.

        The copy keeps the owner, folder, page settings and content of the original and gets a
        new id (returned as document_id); comments are not copied and the original is not
        changed. The default title is the editor's '<title> - Copy'. Rejects an empty title or
        one longer than 512 characters.
        """
        return await document_admin_tools.duplicate_document(filename, new_title)

    @mcp.tool(annotations=_write("Delete Document", destructive=True))
    async def delete_document(
        filename: Filename,
    ) -> str:
        """Soft-delete a document, as File > Delete does.

        The document disappears from document lists but its content is kept; the deletion is
        recorded for the app's current user. Deleting an already deleted document changes
        nothing.
        """
        return await document_admin_tools.delete_document(filename)

    # ======================================================================
    # Text formatting (Home ribbon, Font group)
    # ======================================================================

    @mcp.tool(annotations=_write("Apply Text Formatting", destructive=True))
    async def apply_text_formatting(
        filename: Filename,
        text: Annotated[str | None, Field(description="The exact text to format (the 'selection'); matched inside one paragraph, across differently formatted runs. Omit to format the whole block given by paragraph_index.")] = None,
        paragraph_index: Annotated[int | None, Field(description="Limit the search to this top-level block, or (without text) format all of its text.")] = None,
        occurrence_index: Annotated[int | None, Field(description="Format only this occurrence of text (0 = first). Omit to format every occurrence.")] = None,
        match_case: Annotated[bool, Field(description="Match text case-sensitively (default true).")] = True,
        bold: Annotated[bool | None, Field(description="true = make bold, false = remove bold.")] = None,
        italic: Annotated[bool | None, Field(description="true = make italic, false = remove italic.")] = None,
        underline: Annotated[bool | None, Field(description="true = underline, false = remove underline.")] = None,
        strikethrough: Annotated[bool | None, Field(description="true = strike through, false = remove strikethrough.")] = None,
        subscript: Annotated[bool | None, Field(description="true = subscript (also removes superscript), false = remove subscript.")] = None,
        superscript: Annotated[bool | None, Field(description="true = superscript (also removes subscript), false = remove superscript.")] = None,
        font_color: Annotated[str | None, Field(description="Text colour as hex ('#FF0000') or a palette colour name ('Red'); 'automatic' removes the colour.")] = None,
        highlight_color: Annotated[str | None, Field(description="One of the 15 highlight colours, as hex or name: #FFFF00 Yellow, #00FF00 Green, #00FFFF Cyan, #FF00FF Magenta, #0000FF Blue, #FF0000 Red, #000080 Dark Blue, #008080 Dark Cyan, #008000 Dark Green, #800080 Dark Magenta, #800000 Dark Red, #808000 Dark Yellow, #808080 Grey, #C0C0C0 Light Grey, #000000 Black; 'none' removes the highlight.")] = None,
        font_family: Annotated[str | None, Field(description="A font from the editor's Font dropdown, e.g. 'Calibri', 'Arial', 'Times New Roman', 'Inter', 'Roboto' (see list_editor_options('fonts')).")] = None,
        font_size: Annotated[float | str | None, Field(description="Font size in points, 1-400 (presets: 8, 9, 10, 11, 12, 14, 16, 18, 20, 24, 26, 28, 36, 48, 72).")] = None,
    ) -> str:
        """Format selected text: bold, italic, underline, strikethrough, subscript, superscript, font colour, highlight, font family, font size.

        This is the Home ribbon's Font group. Give the text to format (and optionally which
        occurrence or block) plus at least one formatting option; several options can be combined
        in one call. Works on text in paragraphs, headings, list items and table cells.
        Rejects: text that is not found, a highlight colour outside the 15 offered, a font that is
        not in the Font dropdown, a font size outside 1-400, subscript and superscript together.
        """
        return await text_format_tools.apply_text_formatting(
            filename, text, paragraph_index, occurrence_index, match_case, bold, italic, underline,
            strikethrough, subscript, superscript, font_color, highlight_color, font_family, font_size,
        )

    # ======================================================================
    # Paragraph formatting (Home ribbon, Paragraph group) and Styles
    # ======================================================================

    @mcp.tool(annotations=_write("Set Paragraph Alignment", destructive=True))
    async def set_paragraph_alignment(
        filename: Filename,
        alignment: Annotated[str, Field(description="'left', 'center', 'right' or 'justify'.")],
        paragraph_index: ParagraphIndex = None,
        target_text: TargetText = None,
    ) -> str:
        """Set the horizontal alignment of a paragraph or heading (Align Left / Center / Right / Justify).

        Identify the paragraph with paragraph_index or target_text (at least one is required).
        """
        return await paragraph_tools.set_paragraph_alignment(filename, alignment, paragraph_index, target_text)

    @mcp.tool(annotations=_write("Set Paragraph Shading", destructive=True))
    async def set_paragraph_shading(
        filename: Filename,
        color: Annotated[str, Field(description="Background colour as hex ('#FFFF00') or a palette colour name ('Yellow'); 'none' removes the shading.")],
        paragraph_index: ParagraphIndex = None,
        target_text: TargetText = None,
    ) -> str:
        """Shade a whole paragraph or heading with a background colour (Paragraph Shading).

        This colours the paragraph block, not individual words - use apply_text_formatting's
        highlight_color for a text highlight. Identify the paragraph with paragraph_index or
        target_text.
        """
        return await paragraph_tools.set_paragraph_shading(filename, color, paragraph_index, target_text)

    @mcp.tool(annotations=_write("Set Line Spacing", destructive=True))
    async def set_line_spacing(
        filename: Filename,
        line_spacing: Annotated[float | None, Field(description="Line spacing multiple, 1-132. Ribbon presets: 1, 1.15, 1.5, 2, 2.5, 3.")] = None,
        space_before_pt: Annotated[float | None, Field(description="Space before the paragraph in points, 0-1584 ('Add Space Before Paragraph' = 8, remove = 0).")] = None,
        space_after_pt: Annotated[float | None, Field(description="Space after the paragraph in points, 0-1584 ('Add Space After Paragraph' = 8, remove = 0).")] = None,
        paragraph_index: ParagraphIndex = None,
        target_text: TargetText = None,
    ) -> str:
        """Set a paragraph's line spacing and/or the space before / after it (Line Spacing menu).

        Pass at least one of line_spacing, space_before_pt, space_after_pt, and identify the
        paragraph with paragraph_index or target_text. Applies to paragraphs only: headings do
        not store line spacing in this editor and are rejected.
        """
        return await paragraph_tools.set_line_spacing(
            filename, line_spacing, space_before_pt, space_after_pt, paragraph_index, target_text
        )

    @mcp.tool(annotations=_write("Set Paragraph Borders", destructive=True))
    async def set_paragraph_borders(
        filename: Filename,
        position: Annotated[str, Field(description="'outside' or 'all' (all four sides), 'top', 'bottom', 'left', 'right' (only that side), 'none' (remove). 'inside', 'inside vertical' and 'inside horizontal' are accepted but do not change a paragraph's sides.")],
        weight_pt: Annotated[float | None, Field(description="Border weight in points: 0.25, 0.5, 0.75, 1, 1.5, 2.25, 3, 4.5 or 6. Omit to keep the current weight (default 0.5).")] = None,
        line_style: Annotated[str | None, Field(description="'solid', 'dashed', 'dotted' or 'double'. Omit to keep the current style.")] = None,
        color: Annotated[str | None, Field(description="Border colour as hex or palette colour name. Omit to keep the current colour (default black).")] = None,
        padding_pt: Annotated[float | None, Field(description="Space between text and border, a whole number of points 0-10.")] = None,
        paragraph_index: ParagraphIndex = None,
        target_text: TargetText = None,
    ) -> str:
        """Put borders around a paragraph, or remove them (Borders menu of the Home ribbon).

        Choosing a single side replaces any other sides, as in the editor. Identify the paragraph
        with paragraph_index or target_text. Applies to paragraphs only (headings are rejected).
        """
        return await paragraph_tools.set_paragraph_borders(
            filename, position, weight_pt, line_style, color, padding_pt, paragraph_index, target_text
        )

    @mcp.tool(annotations=_write("Apply Text Style", destructive=True))
    async def apply_text_style(
        filename: Filename,
        style: Annotated[str, Field(description="A Styles gallery entry: Normal, No Spacing, Title, Subtitle, List Paragraph, Heading 1, Heading 2, Heading 3, Heading 4, Quote (block styles) or Emphasis, Strong, Subtle Reference, Intense Reference, Book Title (character styles).")],
        paragraph_index: ParagraphIndex = None,
        target_text: Annotated[str | None, Field(description="For block styles: text the paragraph contains. For character styles: the exact text to style.")] = None,
        occurrence_index: Annotated[int | None, Field(description="Character styles only: style just this occurrence of target_text (0 = first); omit for every occurrence.")] = None,
    ) -> str:
        """Apply a style from the Styles gallery to a paragraph or to selected text.

        Block styles change the paragraph itself: Heading 1-4 turn it into a heading of that
        level, Normal / No Spacing / Title / Subtitle / List Paragraph turn it into a paragraph
        with that style, Quote wraps it in a block quote. Character styles (Emphasis, Strong,
        Subtle Reference, Intense Reference, Book Title) mark the given text. Identify the target
        with paragraph_index and/or target_text. Rejects unknown styles and block styles on a
        paragraph that sits inside a list item.
        """
        return await paragraph_tools.apply_text_style(filename, style, paragraph_index, target_text, occurrence_index)

    @mcp.tool(annotations=_write("Set Line Number Suppression", destructive=True))
    async def set_line_number_suppression(
        filename: Filename,
        suppress: Annotated[bool, Field(description="true hides the line number for the paragraph, false shows it again.")] = True,
        paragraph_index: ParagraphIndex = None,
        target_text: TargetText = None,
    ) -> str:
        """Hide (or show) line numbers for one paragraph ('Suppress for Current Paragraph' in Layout > Line Numbers).

        Only has a visible effect while line numbering is on (see set_line_numbering).
        """
        return await paragraph_tools.set_line_number_suppression(filename, suppress, paragraph_index, target_text)

    # ======================================================================
    # Lists
    # ======================================================================

    @mcp.tool(annotations=_write("Convert To List", destructive=True))
    async def convert_to_list(
        filename: Filename,
        list_type: Annotated[str, Field(description="'bullet', 'numbered', 'checklist', or 'none' to remove list formatting.")],
        paragraph_index: Annotated[int | None, Field(description="Top-level block to convert (a paragraph, heading or existing list).")] = None,
        end_paragraph_index: Annotated[int | None, Field(description="Last block of a range starting at paragraph_index (inclusive); the blocks become one list. Must be on the same page.")] = None,
        target_text: Annotated[str | None, Field(description="Text of the single paragraph or list item to convert.")] = None,
        bullet_char: Annotated[str | None, Field(description="Bullet lists: bullet character or Bullet Library name (default '•'). Library: • o ▪ ▫ ★ → + − ♦ ◇ ❖ ➢ ☺ ☹ ✓ ✗ ❑; any single character is allowed.")] = None,
        bullet_font: Annotated[str | None, Field(description="Bullet lists: font for a custom bullet character (Define New Bullet).")] = None,
        numbering_type: Annotated[str | None, Field(description="Numbered lists: 'decimal' (1 2 3), 'lower-alpha' (a b c), 'upper-alpha' (A B C), 'lower-roman' (i ii iii) or 'upper-roman' (I II III). Default decimal.")] = None,
        numbering_suffix: Annotated[str | None, Field(description="Numbered lists: 'period' (1.), 'paren' (1)) or 'both-paren' ((1)). Default period.")] = None,
        checklist_style: Annotated[str | None, Field(description="Checklists: 'default', 'hollow-square', 'filled-square', 'check-mark', 'cross-mark' or 'arrow'.")] = None,
    ) -> str:
        """Turn paragraphs into a bulleted list, numbered list or checklist, change a list's type or style, or remove list formatting.

        Each selected paragraph becomes one list item (a heading is turned into a plain
        paragraph first, as in the editor). Select with paragraph_index (optionally a range via
        end_paragraph_index) or target_text. On text that already is in a list of the requested
        type only the style options are applied. Rejects blocks that are not paragraphs,
        headings or lists, and style options that do not belong to the requested list type.
        """
        return await list_tools.convert_to_list(
            filename, list_type, paragraph_index, end_paragraph_index, target_text,
            bullet_char, bullet_font, numbering_type, numbering_suffix, checklist_style,
        )

    @mcp.tool(annotations=_write("Set Checklist Item Checked", destructive=True))
    async def set_checklist_item_checked(
        filename: Filename,
        item_text: Annotated[str, Field(description="Text the checklist item contains (case-insensitive).")],
        checked: Annotated[bool, Field(description="true ticks the item, false unticks it.")] = True,
        occurrence_index: OccurrenceIndex = 0,
    ) -> str:
        """Tick or untick one item of a checklist (task list), like clicking its checkbox in the editor.

        The item is found by text it contains (get_document_structure lists checklist items with
        their checked state). Rejects text that matches no checklist item and an occurrence_index
        beyond the number of matching items.
        """
        return await list_tools.set_checklist_item_checked(filename, item_text, checked, occurrence_index)

    # ======================================================================
    # Tables (Table Design / Table Layout ribbons)
    # ======================================================================

    @mcp.tool(annotations=_write("Set Table Style", destructive=True))
    async def set_table_style(
        filename: Filename,
        table_index: TableIndex = 0,
        style: Annotated[str | None, Field(description="Style id or gallery name: plain-table-1 (Table Grid), plain-table-2 (Table Grid Light), plain-table-3..7 (Plain Table 1-5), grid-table-1..7 (Grid Table 1 Light ... 7 Colorful - Accent 1), list-table-1..7 (List Table 1 Light ... 7 Colorful - Accent 1). Omit to keep the current style.")] = None,
        accent_color: Annotated[str | None, Field(description="Table Color, one of: Black #000000, Blue #156082, Orange #ED7D31, Green #70AD47, Light Blue #5B9BD5, Purple #C239B3, Light Green #92D050 (hex or name); 'none' clears it.")] = None,
        header_row: Annotated[bool | None, Field(description="Table Style Option 'Header Row'.")] = None,
        total_row: Annotated[bool | None, Field(description="Table Style Option 'Total Row'.")] = None,
        first_column: Annotated[bool | None, Field(description="Table Style Option 'First Column'.")] = None,
        last_column: Annotated[bool | None, Field(description="Table Style Option 'Last Column'.")] = None,
        banded_rows: Annotated[bool | None, Field(description="Table Style Option 'Banded Rows'.")] = None,
        banded_columns: Annotated[bool | None, Field(description="Table Style Option 'Banded Columns'.")] = None,
    ) -> str:
        """Apply a Table Styles gallery style, a Table Color accent and/or table style options to a table.

        Pass at least one of style, accent_color or an option. Options that are not given keep
        their current state. Rejects a style that is not in the gallery and an accent colour
        other than the 7 offered. (Table Grid and Table Grid Light ignore the style options.)
        """
        return await table_tools.set_table_style(
            filename, table_index, style, accent_color, header_row, total_row,
            first_column, last_column, banded_rows, banded_columns,
        )

    @mcp.tool(annotations=_write("Set Table Cell Shading", destructive=True))
    async def set_table_cell_shading(
        filename: Filename,
        color: Annotated[str, Field(description="Shading colour as hex ('#FFC000') or a standard colour name ('Orange'); 'none' removes the shading.")],
        table_index: TableIndex = 0,
        row_index: Annotated[int, Field(description="0-based row of the cell (first cell of a range).")] = 0,
        col_index: Annotated[int, Field(description="0-based column of the cell (first cell of a range).")] = 0,
        end_row_index: Annotated[int | None, Field(description="Last row of a rectangular range (inclusive). Defaults to row_index.")] = None,
        end_col_index: Annotated[int | None, Field(description="Last column of a rectangular range (inclusive). Defaults to col_index.")] = None,
    ) -> str:
        """Shade one table cell or a rectangular range of cells with a background colour (Cell Shading)."""
        return await table_tools.set_table_cell_shading(
            filename, color, table_index, row_index, col_index, end_row_index, end_col_index
        )

    @mcp.tool(annotations=_write("Insert Table Row", destructive=False))
    async def insert_table_row(
        filename: Filename,
        table_index: TableIndex = 0,
        row_index: Annotated[int, Field(description="0-based index of the reference row (the row the cursor would be in).")] = 0,
        position: Annotated[str, Field(description="'below' (default) or 'above' the reference row.")] = "below",
    ) -> str:
        """Insert an empty row above or below a row of a table (Insert Above / Insert Below)."""
        return await table_tools.insert_table_row(filename, table_index, row_index, position)

    @mcp.tool(annotations=_write("Insert Table Column", destructive=False))
    async def insert_table_column(
        filename: Filename,
        table_index: TableIndex = 0,
        col_index: Annotated[int, Field(description="0-based index of the reference column (the column the cursor would be in).")] = 0,
        position: Annotated[str, Field(description="'right' (default) or 'left' of the reference column.")] = "right",
    ) -> str:
        """Insert an empty column to the left or right of a column of a table (Insert Left / Insert Right)."""
        return await table_tools.insert_table_column(filename, table_index, col_index, position)

    @mcp.tool(annotations=_write("Delete Table Row", destructive=True))
    async def delete_table_row(
        filename: Filename,
        table_index: TableIndex = 0,
        row_index: Annotated[int, Field(description="0-based index of the row to delete.")] = 0,
    ) -> str:
        """Delete one row of a table, including its cell contents (Delete > Delete Rows).

        The only row of a table cannot be deleted.
        """
        return await table_tools.delete_table_row(filename, table_index, row_index)

    @mcp.tool(annotations=_write("Delete Table Column", destructive=True))
    async def delete_table_column(
        filename: Filename,
        table_index: TableIndex = 0,
        col_index: Annotated[int, Field(description="0-based index of the column to delete.")] = 0,
    ) -> str:
        """Delete one column of a table, including its cell contents (Delete > Delete Columns).

        The only column of a table cannot be deleted.
        """
        return await table_tools.delete_table_column(filename, table_index, col_index)

    # ======================================================================
    # Insert ribbon and typing
    # ======================================================================

    @mcp.tool(annotations=_write("Insert Table", destructive=False))
    async def insert_table(
        filename: Filename,
        rows: Annotated[int, Field(description="Number of rows, 1-100 (the grid picker offers up to 8, the Insert Table dialog up to 100).")],
        cols: Annotated[int, Field(description="Number of columns, 1-63 (the grid picker offers up to 10, the Insert Table dialog up to 63).")],
        target_text: CursorTarget = None,
        position: CursorPosition = "after",
        occurrence_index: OccurrenceIndex = 0,
        paragraph_index: Annotated[int | None, Field(description="Limit the text search to this top-level block, or (without target_text) put the cursor at the start / end of this block; for a table, list or picture the new table goes before / after it.")] = None,
    ) -> str:
        """Insert an empty table of rows x columns at a cursor position, as Insert > Table does (grid picker or Insert Table dialog).

        As in the editor every cell is a plain cell (no header row) holding an empty paragraph.
        The cursor at the end of a block puts the table after it, at its start before it, in
        the middle of a paragraph splits the paragraph there, and in an empty paragraph the
        table takes its place; with no target the table goes to the end of the document; a
        cursor inside a list item or table cell puts it before / after that list or table. A
        table that ends a page is followed by an empty paragraph, as the editor keeps one.
        Returns table_index; fill cells with format_table_cell_text, style the table with
        set_table_style. add_table instead appends a table with a header row and cell texts.
        """
        return await insert_tools.insert_table(filename, rows, cols, target_text, position, occurrence_index, paragraph_index)

    @mcp.tool(annotations=_write("Insert Link", destructive=True))
    async def insert_link(
        filename: Filename,
        url: Annotated[str, Field(description="The address. Without a protocol 'https://' is put in front, as the Link dialog does.")],
        display_text: Annotated[str | None, Field(description="Text to display for the link (the dialog's 'Text to display'). Defaults to selected_text, or to the address.")] = None,
        selected_text: Annotated[str | None, Field(description="Existing text to turn into the link (like selecting it before clicking Link). Omit it to insert the link at the cursor given by target_text / position.")] = None,
        as_hyperlink: Annotated[bool, Field(description="false (default): the Link dialog's result, an inline link preview (it replaces selected_text). true: selected_text keeps its wording and becomes a hyperlink, as picking a recent link from the Link dropdown does with text selected; needs selected_text.")] = False,
        target_text: CursorTarget = None,
        position: CursorPosition = "after",
        occurrence_index: OccurrenceIndex = 0,
        paragraph_index: Annotated[int | None, Field(description="Limit the text search to this top-level block, or (without any text) put the cursor at the start / end of this block.")] = None,
    ) -> str:
        """Insert a hyperlink, as Insert > Link does: an inline link preview showing display_text, at the cursor or in place of selected text.

        The Link dialog stores an inlineLinkPreview node (url, displayText); the page shows its
        display text with a preview of the address. With as_hyperlink=true the selected text
        itself becomes a hyperlink (a link mark). get_document_text shows a link by its text;
        get_document_structure(include_formatting=true) lists the addresses (link_previews,
        'link=' marks). Rejects an empty url and text that is not found.
        """
        return await insert_tools.insert_link(
            filename, url, display_text, selected_text, as_hyperlink, target_text, position, occurrence_index, paragraph_index
        )

    @mcp.tool(annotations=_write("Insert Emoji", destructive=False))
    async def insert_emoji(
        filename: Filename,
        emoji: Annotated[str, Field(description="An emoji of the Emoji picker, as the character or its name. Dropdown: 😀 😃 😄 🤣 😊 😁 😅 😂 😇 🙂 😉 😌 😍 😘 😗 😙 😚 😋 🤗 🤔 😐 😑 😶 🙄 😏 (names such as 'grinning', 'smile', 'thumbsup' or the tooltip 'grinning face'; more: list_editor_options('emojis')).")],
        target_text: CursorTarget = None,
        position: CursorPosition = "after",
        occurrence_index: OccurrenceIndex = 0,
        paragraph_index: Annotated[int | None, Field(description="Limit the text search to this top-level block, or (without target_text) use the start / end of this block.")] = None,
    ) -> str:
        """Insert an emoji from the Emoji picker at a cursor position (Insert > Emoji, including More Emojis).

        As in the editor the emoji is stored as an emoji node (the character and its name)
        followed by one space. Rejects emojis the picker does not offer - use insert_text for
        other characters.
        """
        return await insert_tools.insert_emoji(filename, emoji, target_text, position, occurrence_index, paragraph_index)

    @mcp.tool(annotations=_write("Insert Stock Image", destructive=False))
    async def insert_stock_image(
        filename: Filename,
        image: Annotated[str, Field(description="Stock image id, url or exact title from list_stock_images.")],
        paragraph_index: Annotated[int | None, Field(description="Top-level block to insert the picture next to. Omit it and target_text to append at the end of the document.")] = None,
        target_text: Annotated[str | None, Field(description="Text of the paragraph to insert the picture next to.")] = None,
        position: Annotated[str, Field(description="'after' (default) or 'before' the chosen block.")] = "after",
    ) -> str:
        """Insert a picture from the Stock Images dialog into a document (Insert > Picture > Stock Images).

        The picture is placed as its own block, followed by an empty paragraph, as the editor
        does; an empty target paragraph is replaced by it. Rejects images that are not in the
        stock catalogue.
        """
        return await insert_tools.insert_stock_image(filename, image, paragraph_index, target_text, position)

    @mcp.tool(annotations=_write("Insert Bookmark", destructive=False))
    async def insert_bookmark(
        filename: Filename,
        selected_text: Annotated[str | None, Field(description="Bookmark this existing text (like creating a bookmark with text selected).")] = None,
        target_text: CursorTarget = None,
        position: CursorPosition = "after",
        occurrence_index: OccurrenceIndex = 0,
        paragraph_index: Annotated[int | None, Field(description="Limit the text search to this top-level block, or (without any text) place the bookmark at the start / end of this block.")] = None,
    ) -> str:
        """Create a bookmark in a document (Insert > Bookmarks > New Bookmark).

        The bookmark is named automatically (Bookmark1, Bookmark2, ...), as in the editor - a
        custom name cannot be given. With selected_text the bookmark covers that text; otherwise
        it is placed at the cursor position described by target_text / position / paragraph_index
        (default: the end of the document).
        """
        return await insert_tools.insert_bookmark(
            filename, selected_text, target_text, position, occurrence_index, paragraph_index
        )

    @mcp.tool(annotations=_write("Insert Symbol", destructive=False))
    async def insert_symbol(
        filename: Filename,
        symbol: Annotated[str, Field(description="A symbol of the picker, as the character or its name. Quick grid: • € £ ¥ © ® ™ ± ≠ ≤ ≥ ÷ × ∞ µ α β π Ω Σ ° ∆ ☺ ♥ ₹ (more: list_editor_options('symbols')).")],
        target_text: CursorTarget = None,
        position: CursorPosition = "after",
        occurrence_index: OccurrenceIndex = 0,
        paragraph_index: Annotated[int | None, Field(description="Limit the text search to this top-level block, or (without target_text) use the start / end of this block.")] = None,
    ) -> str:
        """Insert a special character from the Symbol picker at a cursor position (Insert > Symbol).

        As in the editor, the symbol is followed by one space. Rejects characters that are not in
        the symbol picker - use insert_text for arbitrary text.
        """
        return await insert_tools.insert_symbol(filename, symbol, target_text, position, occurrence_index, paragraph_index)

    @mcp.tool(annotations=_write("Insert Text", destructive=False))
    async def insert_text(
        filename: Filename,
        text: Annotated[str, Field(description="The text to type. A line break (\\n) starts a new paragraph (or a new list item inside a list), like pressing Enter.")],
        target_text: CursorTarget = None,
        position: CursorPosition = "after",
        occurrence_index: OccurrenceIndex = 0,
        paragraph_index: Annotated[int | None, Field(description="Limit the text search to this top-level block, or (without target_text) type at the start / end of this block.")] = None,
    ) -> str:
        """Type text at a cursor position inside existing content, the way typing in the editor does.

        The typed text takes the formatting at the cursor, as in the editor: typed right
        after bold or struck-through text it is bold or struck through too. The result lists the
        marks it received (marks); change them with apply_text_formatting on the inserted text.
        Use this to add words inside or at the end of an existing paragraph, list item or table
        cell; with no target it types at the end of the document. To add a whole new paragraph
        or heading use add_paragraph / add_heading / insert_line_or_paragraph_near_text instead.
        """
        return await insert_tools.insert_text(filename, text, target_text, position, occurrence_index, paragraph_index)

    @mcp.tool(annotations=_write("Add List", destructive=False))
    async def add_list(
        filename: Filename,
        items: Annotated[list, Field(description="The list items in order: texts, or for a checklist objects like {'text': 'File the return', 'checked': true}.")],
        list_type: Annotated[str, Field(description="'bullet' (default), 'numbered' or 'checklist' (a task list with a checkbox per item).")] = "bullet",
        checked_items: Annotated[list[int] | None, Field(description="Checklists only: numbers of the items to tick (0 = first item). The others stay unticked.")] = None,
        target_text: Annotated[str | None, Field(description="Text of the block to insert the list next to. Omit it and target_paragraph_index to append the list at the end of the document.")] = None,
        target_paragraph_index: Annotated[int | None, Field(description="Index of the top-level block to insert the list next to (from get_document_structure).")] = None,
        position: Annotated[str, Field(description="'after' (default) or 'before' the target block.")] = "after",
    ) -> str:
        """Add a bulleted list, a numbered list or a checklist (task list) with the given items.

        Use this for a new list; a checklist stores each item with its ticked / unticked state,
        which set_checklist_item_checked changes later. To turn existing paragraphs into a list
        use convert_to_list. Rejects an empty list, ticks on a list that is not a checklist and
        a target that cannot be found.
        """
        return await content_tools.add_list(
            filename, items, list_type, checked_items, target_text, target_paragraph_index, position
        )

    # ======================================================================
    # Find and Replace
    # ======================================================================

    @mcp.tool(annotations=_write("Replace Text", destructive=True))
    async def replace_text(
        filename: Filename,
        find_text: Annotated[str, Field(description="Text to find (literal, not a pattern; matched inside one paragraph, list item or table cell, also across differently formatted text).")],
        replace_with: Annotated[str, Field(description="Replacement text; an empty string deletes the found text.")],
        match_case: Annotated[bool, Field(description="'Match case' option. Default false (case-insensitive), as in the editor.")] = False,
        whole_word: Annotated[bool, Field(description="'Find whole words only' option. Default false.")] = False,
        replace_all: Annotated[bool, Field(description="true (default) = Replace All; false = replace a single occurrence.")] = True,
        occurrence_index: Annotated[int, Field(description="With replace_all=false: which occurrence to replace (0 = first, in document order).")] = 0,
    ) -> str:
        """Find text and replace it, with the editor's Replace options (match case, whole words, one or all).

        search_and_replace does the same case-sensitively for every occurrence; this tool adds
        case-insensitive and whole-word matching and replacing a single occurrence. A
        replacement takes the format of the first replaced character: found text that runs over
        differently formatted parts (a bold label followed by plain text) comes back in the
        first format throughout, and the result reports it - replace only the words that change
        to keep the rest. Rejects an empty find_text; when nothing matches the call is an error
        whose text says how the document words the passage, if it has it.
        """
        return await replace_tools.replace_text(
            filename, find_text, replace_with, match_case, whole_word, replace_all, occurrence_index
        )

    # ======================================================================
    # Page layout (Layout ribbon)
    # ======================================================================

    @mcp.tool(annotations=_write("Set Page Margins", destructive=True))
    async def set_page_margins(
        filename: Filename,
        preset: Annotated[str | None, Field(description="'Normal' (1\" all round), 'Narrow' (0.5\" all round), 'Moderate' (1\" top/bottom, 0.75\" left/right), 'Wide' (1\" top/bottom, 2\" left/right) or 'Office 2003 Default' (1\" top/bottom, 1.25\" left/right).")] = None,
        top: Annotated[float | str | None, Field(description="Custom top margin in inches (0-22).")] = None,
        bottom: Annotated[float | str | None, Field(description="Custom bottom margin in inches (0-22).")] = None,
        left: Annotated[float | str | None, Field(description="Custom left margin in inches (0-22).")] = None,
        right: Annotated[float | str | None, Field(description="Custom right margin in inches (0-22).")] = None,
    ) -> str:
        """Set a document's page margins from a preset or as custom values (Layout > Margins).

        Pass either preset or one or more custom margins; custom sides that are omitted keep
        their current value. Custom margins are rejected when they leave less than 0.5 inch of
        content width or height on the page.
        """
        return await layout_tools.set_page_margins(filename, preset, top, bottom, left, right)

    @mcp.tool(annotations=_write("Set Page Orientation", destructive=True))
    async def set_page_orientation(
        filename: Filename,
        orientation: Annotated[str, Field(description="'portrait' or 'landscape'.")],
    ) -> str:
        """Set a document's page orientation to portrait or landscape (Layout > Orientation)."""
        return await layout_tools.set_page_orientation(filename, orientation)

    @mcp.tool(annotations=_write("Set Page Size", destructive=True))
    async def set_page_size(
        filename: Filename,
        size: Annotated[str | None, Field(description="Preset: 'Letter' (8.5\" x 11\"), 'Legal' (8.5\" x 14\"), 'Executive' (7.25\" x 10.5\"), 'A4' or 'A5'.")] = None,
        width_in: Annotated[float | None, Field(description="Custom page width in inches (1-10); needs height_in.")] = None,
        height_in: Annotated[float | None, Field(description="Custom page height in inches (1-10); needs width_in.")] = None,
    ) -> str:
        """Set a document's page size from a preset or as a custom size (Layout > Size).

        Pass either size or both width_in and height_in (stored as page size 'Custom').
        """
        return await layout_tools.set_page_size(filename, size, width_in, height_in)

    @mcp.tool(annotations=_write("Set Page Color", destructive=True))
    async def set_page_color(
        filename: Filename,
        color: Annotated[str, Field(description="Page background as hex ('#FFF2CC') or palette colour name; 'none' or 'white' removes the page colour.")],
    ) -> str:
        """Set the background colour of a document's pages (Layout > Page Color)."""
        return await layout_tools.set_page_color(filename, color)

    @mcp.tool(annotations=_write("Set Page Border", destructive=True))
    async def set_page_border(
        filename: Filename,
        placement: Annotated[str | None, Field(description="'Box' (all 4 sides), 'Top', 'Bottom', 'Left', 'Right' or 'None' (no border).")] = None,
        weight: Annotated[float | str | None, Field(description="Border weight: 0.25, 0.5, 0.75, 1, 1.5, 2.25, 3, 4.5 or 6 (points).")] = None,
        line_style: Annotated[str | None, Field(description="'solid', 'dashed' or 'dotted'.")] = None,
        color: Annotated[str | None, Field(description="Border colour as hex or palette colour name.")] = None,
    ) -> str:
        """Configure the page border of a document: placement, weight, line style and colour (Layout > Page Borders).

        Pass any combination; properties that are not given keep their value, except that
        choosing a placement resets the line style to solid unless line_style is given in the
        same call (the editor does the same).
        """
        return await layout_tools.set_page_border(filename, placement, weight, line_style, color)

    @mcp.tool(annotations=_write("Set Line Numbering", destructive=True))
    async def set_line_numbering(
        filename: Filename,
        mode: Annotated[str, Field(description="'None', 'Continuous' or 'RestartEachPage'.")],
    ) -> str:
        """Set a document's line numbering mode (Layout > Line Numbers).

        To hide the number of a single paragraph use set_line_number_suppression.
        """
        return await layout_tools.set_line_numbering(filename, mode)

    # ======================================================================
    # Comments
    # ======================================================================

    @mcp.tool(annotations=_write("Add Comment On Text", destructive=False))
    async def add_comment_on_text(
        filename: Filename,
        comment: Annotated[str, Field(description="The comment text (must not be empty).")],
        selected_text: Annotated[str | None, Field(description="The passage to attach the comment to, as it reads in the document (it must lie inside one paragraph, heading, list item or table cell). Omit it and pass paragraph_index to attach the comment to that block's whole text.")] = None,
        occurrence_index: OccurrenceIndex = 0,
        match_case: Annotated[bool, Field(description="Match selected_text case-sensitively (default true).")] = True,
        mentioned_user_ids: Annotated[list[int] | None, Field(description="User ids to record as @mentions of this comment (the people it is addressed to; see list_users).")] = None,
        paragraph_index: Annotated[int | None, Field(description="Top-level block (from get_document_structure) to look for selected_text in, or - without selected_text - the block whose text the comment is attached to.")] = None,
    ) -> str:
        """Add a comment attached to a passage of the document, as commenting on a text selection in the editor does.

        This is the tool for a reviewer comment on a sentence, figure or heading: the comment
        is stored with the range of the selected text (page, from, to) that the editor uses to
        show it next to that passage. create_comment, by contrast, attaches nothing. The
        comment is written as the app's current user. Comment after the text is final: the
        range is not moved when the text in front of it is edited later. Rejects text that is
        not found, an empty comment and unknown mentioned users.
        """
        return await comment_admin_tools.add_comment_on_text(
            filename, selected_text, comment, occurrence_index, match_case, mentioned_user_ids, paragraph_index
        )

    @mcp.tool(annotations=_write("Edit Comment", destructive=True))
    async def edit_comment(
        comment_id: CommentId,
        new_content: Annotated[str, Field(description="The new comment text (must not be empty).")],
    ) -> str:
        """Change the text of an existing comment or reply (find its id with list_comments).

        Rejects an empty text and a comment id that does not exist.
        """
        return await comment_admin_tools.edit_comment(comment_id, new_content)

    @mcp.tool(annotations=_write("Resolve Comment", destructive=True))
    async def resolve_comment(comment_id: CommentId) -> str:
        """Mark a comment as resolved.

        Resolving a thread's first comment also marks its replies as resolved (the backend does
        this); the result lists them.
        """
        return await comment_admin_tools.resolve_comment(comment_id)

    @mcp.tool(annotations=_write("Unresolve Comment", destructive=True))
    async def unresolve_comment(comment_id: CommentId) -> str:
        """Re-open a resolved comment (only that comment; its replies keep their state)."""
        return await comment_admin_tools.unresolve_comment(comment_id)

    @mcp.tool(annotations=_write("Delete Comment", destructive=True))
    async def delete_comment(comment_id: CommentId) -> str:
        """Permanently delete a comment; deleting a thread's first comment also deletes all its replies."""
        return await comment_admin_tools.delete_comment(comment_id)


# Names of the tools registered by :func:`register` (used by the error-shaping middleware).
UI_FEATURE_TOOL_NAMES: frozenset[str] = frozenset({
    "list_documents", "list_users", "get_document_structure", "get_paragraph_formatting", "get_table",
    "get_document_settings", "list_comments", "list_bookmarks", "list_stock_images", "list_editor_options",
    "list_document_versions", "get_document_version", "add_list",
    "create_new_document", "rename_document", "duplicate_document", "delete_document",
    "apply_text_formatting",
    "set_paragraph_alignment", "set_paragraph_shading", "set_line_spacing", "set_paragraph_borders",
    "apply_text_style", "set_line_number_suppression",
    "convert_to_list", "set_checklist_item_checked",
    "set_table_style", "set_table_cell_shading", "insert_table_row", "insert_table_column",
    "delete_table_row", "delete_table_column",
    "insert_table", "insert_link", "insert_emoji",
    "insert_stock_image", "insert_bookmark", "insert_symbol", "insert_text",
    "replace_text",
    "set_page_margins", "set_page_orientation", "set_page_size", "set_page_color", "set_page_border",
    "set_line_numbering",
    "add_comment_on_text", "edit_comment", "resolve_comment", "unresolve_comment", "delete_comment",
})
