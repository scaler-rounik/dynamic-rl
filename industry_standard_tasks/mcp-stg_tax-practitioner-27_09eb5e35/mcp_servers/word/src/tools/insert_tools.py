"""Insert ribbon tools and typing: tables, stock images, links, bookmarks, emoji, symbols, text.

All of them edit page content the way the editor command does and save it with
``PATCH /api/blocks/{id}``:

* Table (grid / Insert Table dialog) -> ``insertTable({rows, cols, withHeaderRow: false})``
* Picture > Stock Images -> ``insertContent([{type:'image', attrs:{src}}, {type:'paragraph'}])``
* Link dialog -> ``setInlineLinkPreview(url, displayText)``: an ``inlineLinkPreview`` node at the
  cursor or in place of the selected text; a recent link on selected text -> ``setLink({href})``
* Bookmarks > New Bookmark -> ``setBookmark()``: a ``bookmark`` mark ``{id: 'bookmark-<ms>',
  name: 'Bookmark<N>'}`` on the selection, or on an inserted zero-width space at the cursor
* Emoji -> ``insertContent({type:'emoji', attrs:{emoji, name}})`` then ``insertContent(' ')``
* Symbol -> ``insertContent(symbol + ' ')``
* typing -> ``insertText`` at the cursor (new lines split the paragraph, as Enter does)

"Cursor" arguments shared by the inline tools: ``target_text`` + ``position`` ('before' /
'after' that text, ``occurrence_index`` picks which occurrence), or ``paragraph_index`` +
``position`` ('before' = start of that block, 'after' = its end).  With neither, the cursor is
at the end of the document.
"""

from __future__ import annotations

import copy
import logging
import time
from typing import Any

from ..adapters import pm_blocks as B
from ..adapters import pm_build as PB
from ..adapters import pm_schema as S
from ..adapters import pm_text as T
from ..adapters import ui_catalog as ui
from ..adapters.doc_session import changed_blocks, describe, ok, open_document, save_document, tool_errors
from ..adapters.pm_blocks import DocumentView, NodeRef
from ..adapters.pm_search import not_found_hint
from ..client.backend_api import BackendAPI

logger = logging.getLogger(__name__)

ZERO_WIDTH_SPACE = "​"
# Insert > Table > Insert Table... dialog (InsertTableDialog.tsx): rows 1-100, columns 1-63;
# the grid picker offers up to 8 x 10
INSERT_TABLE_MAX_ROWS = 100
INSERT_TABLE_MAX_COLS = 63


def _position_after(position: str) -> bool:
    key = (position or "").strip().lower()
    if key in ("after", "end"):
        return True
    if key in ("before", "start"):
        return False
    raise ValueError(f"position={position!r} must be 'before' or 'after'")


def _pick(matches: list[Any], occurrence_index: int, what: str) -> Any:
    if isinstance(occurrence_index, bool) or not isinstance(occurrence_index, int) or not (0 <= occurrence_index < len(matches)):
        raise ValueError(
            f"occurrence_index={occurrence_index!r} is out of range: {what} occurs {len(matches)} time(s) "
            f"(valid 0-{len(matches) - 1})"
        )
    return matches[occurrence_index]


def _find(view: DocumentView, text: str, paragraph_index: int | None, argument: str) -> list[tuple[NodeRef, int, int]]:
    matches = view.find_occurrences(text, match_case=True, paragraph_index=paragraph_index)
    if not matches:
        matches = view.find_occurrences(text, match_case=False, paragraph_index=paragraph_index)
    if not matches:
        scope = f" in block {paragraph_index}" if paragraph_index is not None else ""
        raise ValueError(
            f"{argument}={text!r} was not found{scope}. Text is matched within one paragraph at a time; "
            "use find_text_in_document to check the wording."
            + not_found_hint(view, text, match_case=False, paragraph_index=paragraph_index)
        )
    return matches


def resolve_cursor(
    view: DocumentView,
    target_text: str | None,
    position: str,
    occurrence_index: int,
    paragraph_index: int | None,
) -> tuple[NodeRef, int, str]:
    """Return ``(textblock, visible-text offset, bias)`` for the cursor arguments."""
    after = _position_after(position)
    if target_text:
        ref, start, end = _pick(_find(view, target_text, paragraph_index, "target_text"), occurrence_index, "target_text")
        return (ref, end, "end") if after else (ref, start, "start")
    if paragraph_index is not None:
        blocks = view.select_textblocks(paragraph_index=paragraph_index)
        ref = blocks[-1] if after else blocks[0]
    else:
        # End of the document.  When the last block is not a paragraph or heading (a table, a
        # list, a picture) the editor keeps an empty paragraph behind it to type into
        # (StarterKit's trailing node); add that paragraph and put the cursor there.
        tops = view.top_level()
        if not tops or not S.is_textblock(tops[-1].node):
            view.pages[-1].content.append(S.new_paragraph())
            tops = view.top_level()
        ref = tops[-1]
        after = True
    if after:
        # the very end of the block, behind any trailing inline atoms
        return ref, len(T.visible_text(ref.node)), "start"
    return ref, 0, "end"


def _cursor_report(ref: NodeRef, offset: int) -> dict[str, Any]:
    text = T.visible_text(ref.node)
    return {
        "paragraph_index": ref.top_index,
        "block_type": ref.type,
        "paragraph_text": text if len(text) <= 120 else text[:117] + "...",
    }


# ---------------------------------------------------------------------------
# typing / symbols
# ---------------------------------------------------------------------------

def _split_blocks(ref: NodeRef, offset: int, bias: str, lines: list[str]) -> None:
    """Type *lines* at the cursor, pressing Enter between them.

    Mirrors ``splitBlock`` / ``splitListItem``: at the end of a block the new blocks are
    default paragraphs that keep the attributes both types share; in the middle of a block
    the pieces keep the block's type and attributes.  In a list item each new line becomes
    a new item.
    """
    block = ref.node
    marks = T.marks_at(block, offset, bias)
    index = T.split_at(block, offset, bias)
    children = block.get("content") or []
    head, tail = children[:index], children[index:]
    at_end = not tail

    def make(content: list[dict[str, Any]]) -> dict[str, Any]:
        if at_end or block.get("type") == "paragraph":
            node: dict[str, Any] = {"type": "paragraph", "attrs": S.with_defaults("paragraph", block.get("attrs"))}
        else:
            node = {"type": block.get("type"), "attrs": copy.deepcopy(block.get("attrs") or {})}
        if content:
            node["content"] = content
        T.normalize(node)
        return node

    block["content"] = head + ([S.new_text(lines[0], marks)] if lines[0] else [])
    T.normalize(block)
    new_blocks: list[dict[str, Any]] = []
    for position, line in enumerate(lines[1:], start=1):
        content = [S.new_text(line, marks)] if line else []
        if position == len(lines) - 1:
            content = content + tail
        new_blocks.append(make(content))

    item = ref.parent if ref.parent is not None and ref.parent.type in S.ITEM_TYPES and ref.index == 0 else None
    if item is None:
        ref.container[ref.index + 1:ref.index + 1] = new_blocks
        return
    # splitListItem: each new line is a new item; what followed the paragraph moves to the last one
    trailing = item.node.get("content", [])[1:]
    item.node["content"] = item.node.get("content", [])[:1]
    new_items = []
    for new_block in new_blocks:
        attrs = copy.deepcopy(item.node.get("attrs") or {})
        if item.type == "taskItem":
            attrs["checked"] = False  # `checked` is not kept on split
        new_items.append({"type": item.type, "attrs": attrs, "content": [new_block]})
    if new_items and trailing:
        new_items[-1]["content"].extend(trailing)
    item.container[item.index + 1:item.index + 1] = new_items


def _mark_label(mark: dict[str, Any]) -> str:
    """Name of a mark as the formatting tools call it."""
    names = {"strike": "strikethrough"}
    return names.get(mark.get("type", ""), mark.get("type", ""))


async def _type_at_cursor(
    filename: str,
    text: str,
    target_text: str | None,
    position: str,
    occurrence_index: int,
    paragraph_index: int | None,
    message: str,
    extra: dict[str, Any],
) -> str:
    async with BackendAPI() as api:
        _document, view = await open_document(api, filename)
        ref, offset, bias = resolve_cursor(view, target_text, position, occurrence_index, paragraph_index)
        if ref.type in S.NODE_DEFAULTS:
            # e.g. the bare ``{"type": "paragraph"}`` of an empty page: the editor saves the
            # paragraph it typed into with its full attribute set
            S.ensure_attrs(ref.node)
        # typed text takes the formatting at the cursor (as in the editor); say which, so that
        # text typed next to struck-through or bold text is not formatted by surprise
        inherited = sorted({_mark_label(mark) for mark in T.marks_at(ref.node, offset, bias)})
        if ref.type == "codeBlock" or "\n" not in text:
            T.insert_text(ref.node, offset, text, bias=bias)
        else:
            _split_blocks(ref, offset, bias, text.split("\n"))
        report = _cursor_report(ref, offset)
        saved = await save_document(api, view)
    if inherited:
        extra = {**extra, "note": (
            "The inserted text took the formatting at the cursor: " + ", ".join(inherited) + ". "
            "To change it, call apply_text_formatting on the inserted text (e.g. strikethrough=false)."
        )}
    return ok(message, **changed_blocks(view, saved), inserted_text=text, marks=inherited, at=report, **extra)


@tool_errors
async def insert_text(
    filename: str,
    text: str,
    target_text: str | None = None,
    position: str = "after",
    occurrence_index: int = 0,
    paragraph_index: int | None = None,
) -> str:
    if not isinstance(text, str) or text == "":
        raise ValueError("text must not be empty")
    cleaned = text.replace("\r\n", "\n").replace("\r", "\n")
    return await _type_at_cursor(
        filename, cleaned, target_text, position, occurrence_index, paragraph_index,
        f"Inserted {len(cleaned)} character(s)", {},
    )


@tool_errors
async def insert_symbol(
    filename: str,
    symbol: str,
    target_text: str | None = None,
    position: str = "after",
    occurrence_index: int = 0,
    paragraph_index: int | None = None,
) -> str:
    char = ui.resolve_symbol(symbol)
    # the Symbol picker inserts the symbol followed by one space
    return await _type_at_cursor(
        filename, char + " ", target_text, position, occurrence_index, paragraph_index,
        f"Symbol {char} inserted", {"symbol": char},
    )


def _insert_inline(ref: NodeRef, offset: int, bias: str, nodes: list[dict[str, Any]]) -> None:
    """``insertContent(node)`` at the cursor: inline nodes go in between the text there."""
    if ref.type in S.NODE_DEFAULTS:
        S.ensure_attrs(ref.node)
    index = T.split_at(ref.node, offset, bias)
    ref.node.setdefault("content", [])
    ref.node["content"][index:index] = nodes
    T.normalize(ref.node)


@tool_errors
async def insert_emoji(
    filename: str,
    emoji: str,
    target_text: str | None = None,
    position: str = "after",
    occurrence_index: int = 0,
    paragraph_index: int | None = None,
) -> str:
    char, name = ui.resolve_emoji(emoji)
    # handleEmojiInsert: insertContent({type: 'emoji', attrs: {emoji, name}}) then insertContent(' ');
    # the space takes the marks before it, i.e. the emoji's (none)
    node = {"type": "emoji", "attrs": S.with_defaults("emoji", emoji=char, name=name)}
    async with BackendAPI() as api:
        _document, view = await open_document(api, filename)
        ref, offset, bias = resolve_cursor(view, target_text, position, occurrence_index, paragraph_index)
        if ref.type == "codeBlock":
            raise ValueError("the cursor is in a code block, which holds plain text only; choose another place")
        _insert_inline(ref, offset, bias, [node, S.new_text(" ")])
        report = _cursor_report(ref, offset)
        saved = await save_document(api, view)
    return ok(
        f"Emoji {char} inserted",
        **changed_blocks(view, saved),
        emoji=char,
        name=name,
        at=report,
    )


@tool_errors
async def insert_link(
    filename: str,
    url: str,
    display_text: str | None = None,
    selected_text: str | None = None,
    as_hyperlink: bool = False,
    target_text: str | None = None,
    position: str = "after",
    occurrence_index: int = 0,
    paragraph_index: int | None = None,
) -> str:
    href = ui.link_url(url)
    if selected_text and target_text:
        raise ValueError(
            "Pass selected_text (link that text) or target_text (insert the link at the cursor before/after that "
            "text), not both"
        )
    if as_hyperlink and not selected_text:
        raise ValueError(
            "as_hyperlink=true turns selected text into a hyperlink and needs selected_text; without a selection "
            "the editor inserts the link as an inline link preview (leave as_hyperlink out)"
        )
    if display_text is not None and not str(display_text).strip():
        display_text = None
    async with BackendAPI() as api:
        _document, view = await open_document(api, filename)
        if selected_text:
            ref, start, end = _pick(_find(view, selected_text, paragraph_index, "selected_text"), occurrence_index, "selected_text")
            if ref.type in S.NODE_DEFAULTS:
                S.ensure_attrs(ref.node)
            found = T.visible_text(ref.node)[start:end]
            if as_hyperlink:
                # Link dropdown > a recent link with text selected: extendMarkRange('link').setLink({href})
                mark = {"type": "link", "attrs": {**T.LINK_DEFAULTS, "href": href}}
                T.update_marks(ref.node, start, end, lambda marks: S.add_mark(marks, mark))
                kind, shown = "hyperlink", found
            else:
                # Link dialog with text selected: the display text field starts with the selection and
                # setInlineLinkPreview replaces the selection with the inline link node
                shown = (display_text or found).strip()
                node = {"type": "inlineLinkPreview", "attrs": S.with_defaults("inlineLinkPreview", url=href, displayText=shown)}
                first, last = T.split_range(ref.node, start, end)
                ref.node["content"][first:last] = [node]
                T.normalize(ref.node)
                kind = "inline link preview"
            report = _cursor_report(ref, start)
        else:
            ref, offset, bias = resolve_cursor(view, target_text, position, occurrence_index, paragraph_index)
            if ref.type == "codeBlock":
                raise ValueError("the cursor is in a code block, which holds plain text only; choose another place")
            shown = (display_text or "").strip() or href
            node = {"type": "inlineLinkPreview", "attrs": S.with_defaults("inlineLinkPreview", url=href, displayText=shown)}
            _insert_inline(ref, offset, bias, [node])
            kind = "inline link preview"
            report = _cursor_report(ref, offset)
        saved = await save_document(api, view)
    extra: dict[str, Any] = {}
    if href != url.strip():
        extra["note"] = f"The address has no protocol; it was stored as {href!r}, as the Link dialog does."
    return ok(
        f"Link to {href} inserted ({kind})",
        **changed_blocks(view, saved),
        url=href,
        display_text=shown,
        link_kind=kind,
        at=report,
        **extra,
    )


@tool_errors
async def insert_table(
    filename: str,
    rows: int,
    cols: int,
    target_text: str | None = None,
    position: str = "after",
    occurrence_index: int = 0,
    paragraph_index: int | None = None,
) -> str:
    for name, value, limit in (("rows", rows, INSERT_TABLE_MAX_ROWS), ("cols", cols, INSERT_TABLE_MAX_COLS)):
        if isinstance(value, bool) or not isinstance(value, int) or not (1 <= value <= limit):
            raise ValueError(f"{name}={value!r} must be a whole number from 1 to {limit} (the Insert Table dialog's limits)")
    # Insert > Table: insertTable({rows, cols, withHeaderRow: false}) - plain cells, one empty paragraph each
    node = PB.table(rows, cols, None, header_row=False, max_cols=INSERT_TABLE_MAX_COLS)
    after = _position_after(position)
    async with BackendAPI() as api:
        _document, view = await open_document(api, filename)
        top = view.top_ref(paragraph_index) if paragraph_index is not None and not target_text else None
        if top is not None and not S.is_textblock(top.node):
            # a table, list or picture given by its index: the table goes before / after it
            ref, offset, bias, beside = top, 0, "end", True
        else:
            ref, offset, bias = resolve_cursor(view, target_text, position, occurrence_index, paragraph_index)
            beside = ref.parent is not None
            while ref.parent is not None:  # in a list item or table cell: next to the outermost block
                ref = ref.parent
        container = ref.container
        if beside:
            container.insert(ref.index + 1 if after else ref.index, node)
        elif S.is_textblock(ref.node) and not (ref.node.get("content") or []):
            # replaceSelectionWith in an empty paragraph replaces the paragraph
            container[ref.index:ref.index + 1] = [node]
        elif offset >= len(T.visible_text(ref.node)):
            container.insert(ref.index + 1, node)  # cursor at the end of the block: the table follows it
        elif offset <= 0:
            container.insert(ref.index, node)  # at its start: the table goes in front of it
        else:
            # in the middle of a paragraph: it is split there, the table between the halves
            S.ensure_attrs(ref.node)
            index = T.split_at(ref.node, offset, bias)
            tail = {"type": ref.node["type"], "attrs": copy.deepcopy(ref.node.get("attrs") or {})}
            rest = (ref.node.get("content") or [])[index:]
            ref.node["content"] = (ref.node.get("content") or [])[:index]
            if rest:
                tail["content"] = rest
            T.normalize(ref.node)
            container[ref.index + 1:ref.index + 1] = [node, tail]
        position_in_page = next(i for i, block in enumerate(container) if block is node)
        if position_in_page == len(container) - 1:
            # TrailingNode (StarterKit): a page never ends with a table - an empty paragraph follows
            container.append(S.new_paragraph())
        saved = await save_document(api, view)
        table_index = next((i for i, table_ref in enumerate(view.tables()) if table_ref.node is node), None)
        block_index = next((top.top_index for top in view.top_level() if top.node is node), None)
    return ok(
        f"Table ({rows}x{cols}) inserted",
        **changed_blocks(view, saved),
        paragraph_index=block_index,
        table_index=table_index,
        rows=rows,
        columns=cols,
        header_row=False,
    )


# ---------------------------------------------------------------------------
# bookmarks
# ---------------------------------------------------------------------------

def collect_bookmarks(view: DocumentView) -> list[dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}
    for ref in view.textblocks():
        for child in ref.node.get("content") or []:
            mark = S.get_mark(child.get("marks"), "bookmark")
            if not mark:
                continue
            attrs = mark.get("attrs") or {}
            key = str(attrs.get("id"))
            entry = found.setdefault(key, {
                "id": attrs.get("id"),
                "name": attrs.get("name"),
                "paragraph_index": ref.top_index,
                "text": "",
            })
            if S.is_text(child):
                entry["text"] += child.get("text", "").replace(ZERO_WIDTH_SPACE, "")
    return list(found.values())


@tool_errors
async def list_bookmarks(filename: str) -> str:
    async with BackendAPI() as api:
        document, view = await open_document(api, filename, create_page=False)
        bookmarks = collect_bookmarks(view)
    return ok(f"{len(bookmarks)} bookmark(s)", **describe(document), count=len(bookmarks), bookmarks=bookmarks)


@tool_errors
async def insert_bookmark(
    filename: str,
    selected_text: str | None = None,
    target_text: str | None = None,
    position: str = "after",
    occurrence_index: int = 0,
    paragraph_index: int | None = None,
) -> str:
    if selected_text and target_text:
        raise ValueError(
            "Pass selected_text (bookmark that text) or target_text (place a bookmark at the cursor before/after "
            "that text), not both"
        )
    async with BackendAPI() as api:
        _document, view = await open_document(api, filename)
        existing = collect_bookmarks(view)
        names = {str(b.get("name")) for b in existing}
        ids = {str(b.get("id")) for b in existing}
        number = len(existing) + 1
        while f"Bookmark{number}" in names:
            number += 1
        stamp = int(time.time() * 1000)
        while f"bookmark-{stamp}" in ids:
            stamp += 1
        mark = {"type": "bookmark", "attrs": {"id": f"bookmark-{stamp}", "name": f"Bookmark{number}"}}

        if selected_text:
            ref, start, end = _pick(_find(view, selected_text, paragraph_index, "selected_text"), occurrence_index, "selected_text")
            T.update_marks(ref.node, start, end, lambda marks: S.add_mark(marks, mark))
            mode = "selection"
            marked = T.visible_text(ref.node)[start:end]
        else:
            ref, offset, bias = resolve_cursor(view, target_text, position, occurrence_index, paragraph_index)
            if ref.type in S.NODE_DEFAULTS:
                S.ensure_attrs(ref.node)
            # no selection: a zero-width space carrying only the bookmark mark is inserted
            T.insert_text(ref.node, offset, ZERO_WIDTH_SPACE, marks=[mark], bias=bias)
            mode = "cursor"
            marked = ""
        saved = await save_document(api, view)
    return ok(
        f"Bookmark {mark['attrs']['name']} created",
        **changed_blocks(view, saved),
        bookmark=mark["attrs"],
        mode=mode,
        bookmarked_text=marked,
        paragraph_index=ref.top_index,
    )


# ---------------------------------------------------------------------------
# stock images
# ---------------------------------------------------------------------------

STOCK_IMAGE_PAGE = 50       # images returned by one call unless limit says otherwise
STOCK_IMAGE_PAGE_MAX = 200


@tool_errors
async def list_stock_images(
    group: str | None = None, search: str | None = None, limit: int = STOCK_IMAGE_PAGE, offset: int = 0
) -> str:
    if isinstance(limit, bool) or not isinstance(limit, int) or not (1 <= limit <= STOCK_IMAGE_PAGE_MAX):
        raise ValueError(f"limit={limit!r} must be a whole number from 1 to {STOCK_IMAGE_PAGE_MAX}")
    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
        raise ValueError(f"offset={offset!r} must be 0 or a positive whole number")
    entries = ui.stock_images()
    groups = sorted({entry["group"] for entry in entries})
    if group:
        wanted = group.strip().lower().replace(" ", "-").replace("_", "-")
        aliases = {"photos": "stock-images", "stock": "stock-images", "images": "stock-images",
                   "people": "cutout-people", "cutout": "cutout-people", "sticker": "stickers"}
        wanted = aliases.get(wanted, wanted)
        if wanted not in groups:
            raise ValueError(f"group={group!r} is not a Stock Images tab. Use one of: {', '.join(groups)}.")
        entries = [entry for entry in entries if entry["group"] == wanted]
    if search:
        needle = search.strip().lower()
        entries = [entry for entry in entries if needle in entry["title"].lower()]
    total = len(entries)
    page = entries[offset:offset + limit]
    rows = [
        {"id": e["id"], "title": e["title"], "group": e["group"], "url": e["url"], "premium": e["premium"]}
        for e in page
    ]
    has_more = offset + len(rows) < total
    message = f"{total} stock image(s)"
    if has_more or offset:
        last = offset + len(rows)
        message = f"Stock images {offset + 1 if rows else 0}-{last} of {total}"
        if has_more:
            message += f"; pass offset={last} for the next ones, or narrow with search / group"
    return ok(
        message,
        count=len(rows),
        total=total,
        offset=offset,
        has_more=has_more,
        next_offset=offset + len(rows) if has_more else None,
        groups=groups,
        images=rows,
    )


@tool_errors
async def insert_stock_image(
    filename: str,
    image: str,
    paragraph_index: int | None = None,
    target_text: str | None = None,
    position: str = "after",
) -> str:
    entry = ui.resolve_stock_image(image)
    after = _position_after(position)
    async with BackendAPI() as api:
        _document, view = await open_document(api, filename)
        new_blocks = [
            {"type": "image", "attrs": S.with_defaults("image", src=entry["url"])},
            S.new_paragraph(),
        ]
        if target_text or paragraph_index is not None:
            top = view.top_ref(paragraph_index) if paragraph_index is not None else None
            if target_text or (top is not None and S.is_textblock(top.node)):
                ref = view.select_textblocks(paragraph_index, target_text)[0]
                if ref.parent is not None and ref.parent.type in S.ITEM_TYPES:
                    # keep list structure intact: place the picture next to the list
                    while ref.parent is not None:
                        ref = ref.parent
                    at = ref.index + 1 if after else ref.index
                    ref.container[at:at] = new_blocks
                else:
                    B.insert_blocks_at_textblock(ref, new_blocks, "after" if after else "before")
            else:
                assert top is not None
                at = top.index + 1 if after else top.index
                top.container[at:at] = new_blocks
                ref = top
        else:
            tops = view.top_level()
            if not tops:
                view.pages[-1].content.extend(new_blocks)
            elif S.is_textblock(tops[-1].node):
                B.insert_blocks_at_textblock(tops[-1], new_blocks, "after")
            else:
                tops[-1].container.extend(new_blocks)
        saved = await save_document(api, view)
        image_index = next(
            (r.top_index for r in view.walk() if r.node is new_blocks[0]), None
        )
    return ok(
        f"Stock image {entry['title']!r} inserted",
        **changed_blocks(view, saved),
        image={"id": entry["id"], "title": entry["title"], "src": entry["url"], "group": entry["group"]},
        image_paragraph_index=image_index,
    )
