"""Builders for new content: the nodes the editor itself saves, and where they go.

The tools that write whole blocks (``add_paragraph``, ``add_heading``, ``add_table``,
``add_list``, the ``insert_*_near_text`` family) build their nodes here, so a block made by a
tool carries the node type, the attribute set and the mark shapes ``editor.getJSON()`` emits
for the same block typed in the UI (see ``pm_schema``).

Pure data manipulation - saving the changed pages is the caller's job.
"""

from __future__ import annotations

from typing import Any

from . import pm_blocks as B
from . import pm_schema as S
from .pm_blocks import DocumentView, NodeRef, Page

LIST_NODE = {"bullet": "bulletList", "numbered": "orderedList", "checklist": "taskList"}
_LIST_ALIASES = {
    "bullet": "bullet", "bullets": "bullet", "bulleted": "bullet", "unordered": "bullet", "ul": "bullet",
    "number": "numbered", "numbered": "numbered", "ordered": "numbered", "decimal": "numbered", "ol": "numbered",
    "checklist": "checklist", "check": "checklist", "checkbox": "checklist", "checkboxes": "checklist",
    "task": "checklist", "tasks": "checklist", "tasklist": "checklist", "task_list": "checklist",
    "task list": "checklist", "todo": "checklist", "to-do": "checklist",
}


def resolve_list_kind(value: str, argument: str = "list_type") -> str:
    """'bullet', 'numbered' or 'checklist' for the spellings an agent is likely to use."""
    key = (value or "").strip().lower()
    kind = _LIST_ALIASES.get(key)
    if kind is None:
        raise ValueError(f"{argument}={value!r} is not supported. Use 'bullet', 'numbered' or 'checklist'.")
    return kind


# ---------------------------------------------------------------------------
# nodes
# ---------------------------------------------------------------------------

def text_runs(text: str, marks: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    return [S.new_text(text, marks)] if text else []


def paragraph(text: str = "", marks: list[dict[str, Any]] | None = None, attrs: dict[str, Any] | None = None) -> dict[str, Any]:
    return S.new_paragraph(text_runs(text, marks), attrs)


def paragraphs(text: str, marks: list[dict[str, Any]] | None = None, attrs: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """One paragraph per line of *text* (a line break is what Enter does in the editor)."""
    lines = (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    return [paragraph(line, marks, attrs) for line in lines]


def heading(text: str, level: int, marks: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    node: dict[str, Any] = {"type": "heading", "attrs": S.with_defaults("heading", level=level)}
    content = text_runs(" ".join((text or "").split("\n")), marks)
    if content:
        node["content"] = content
    return node


def list_node(kind: str, items: list[tuple[str, bool]]) -> dict[str, Any]:
    """A bullet / numbered list or a checklist with one item per ``(text, checked)`` pair."""
    node_type = LIST_NODE[kind]
    item_type = S.LIST_ITEM_TYPE[node_type]
    nodes: list[dict[str, Any]] = []
    for text, checked in items:
        attrs = S.with_defaults(item_type)
        if item_type == "taskItem":
            attrs["checked"] = bool(checked)
        nodes.append({"type": item_type, "attrs": attrs, "content": [paragraph(" ".join(text.split("\n")))]})
    node = B.new_list(node_type, nodes)
    B.sync_bullet_items(node)
    return node


def parse_list_items(items: Any, argument: str = "items") -> list[tuple[str, bool]]:
    """Accept ``["text", ...]`` or ``[{"text": ..., "checked": true}, ...]``."""
    if not isinstance(items, list) or not items:
        raise ValueError(f"{argument} must be a non-empty list of item texts")
    out: list[tuple[str, bool]] = []
    for position, item in enumerate(items):
        if isinstance(item, dict):
            text = item.get("text", item.get("content", ""))
            checked = bool(item.get("checked", item.get("done", False)))
        else:
            text, checked = item, False
        if not isinstance(text, (str, int, float)) or isinstance(text, bool) or str(text).strip() == "":
            raise ValueError(f"{argument}[{position}] must be the item's text (a non-empty string)")
        out.append((str(text), checked))
    return out


def table(
    rows: int, cols: int, data: list[list[Any]] | None = None, header_row: bool = True, max_cols: int = 20,
) -> dict[str, Any]:
    """A table node: default table attributes, a header row (as every table in the app's
    documents has) and one default paragraph per cell."""
    if isinstance(rows, bool) or not isinstance(rows, int) or isinstance(cols, bool) or not isinstance(cols, int):
        raise ValueError("rows and cols must be integers")
    if rows < 1 or cols < 1:
        raise ValueError(f"rows={rows} and cols={cols} must both be at least 1")
    if rows > 100 or cols > max_cols:
        raise ValueError(f"rows={rows} x cols={cols} is too large for one table (at most 100 rows and {max_cols} columns)")
    if data is not None:
        if not isinstance(data, list) or any(not isinstance(line, list) for line in data):
            raise ValueError("data must be a list of rows, each a list of cell texts")
        if len(data) > rows or any(len(line) > cols for line in data):
            widest = max((len(line) for line in data), default=0)
            raise ValueError(
                f"data has {len(data)} row(s) and up to {widest} cell(s) per row, which does not fit rows={rows} / "
                f"cols={cols}; raise rows / cols or shorten data"
            )
    table_rows = []
    for r in range(rows):
        cells = []
        for c in range(cols):
            value = data[r][c] if data and r < len(data) and c < len(data[r]) else ""
            text = "" if value is None else " ".join(str(value).split("\n"))
            cell_type = "tableHeader" if (header_row and r == 0) else "tableCell"
            cells.append({"type": cell_type, "attrs": S.with_defaults(cell_type), "content": [paragraph(text)]})
        table_rows.append({"type": "tableRow", "content": cells})
    return {"type": "table", "attrs": S.with_defaults("table"), "content": table_rows}


# ---------------------------------------------------------------------------
# placing blocks
# ---------------------------------------------------------------------------

def is_blank_paragraph(node: dict[str, Any]) -> bool:
    return node.get("type") == "paragraph" and not (node.get("content") or [])


def is_blank_page(page: Page) -> bool:
    """A page holding nothing but the one empty paragraph a new page starts with."""
    content = page.content
    return len(content) == 1 and is_blank_paragraph(content[0])


def append_blocks(view: DocumentView, blocks: list[dict[str, Any]]) -> None:
    """Put *blocks* at the end of the document.

    On a page that is still blank (a new document, or a page just started with a page break)
    the blocks take the place of its empty paragraph - typing into a new document does not
    leave an empty line above the text either.
    """
    page = view.pages[-1]
    if is_blank_page(page):
        page.doc["content"] = list(blocks)
    else:
        page.content.extend(blocks)


def insert_blocks_near(ref: NodeRef, blocks: list[dict[str, Any]], after: bool) -> None:
    """Put *blocks* directly before / after the top-level block *ref* (a blank page is filled)."""
    if is_blank_page(ref.page):
        ref.page.doc["content"] = list(blocks)
        return
    at = ref.index + 1 if after else ref.index
    ref.container[at:at] = blocks


def find_top_block(view: DocumentView, target_text: str | None, target_paragraph_index: int | None) -> NodeRef | None:
    """The top-level block an ``insert_*_near_text`` call points at, or ``None`` for 'the end'.

    ``target_paragraph_index`` is the block's index as listed by ``get_document_structure``;
    ``target_text`` picks the first block (paragraph, heading, list or table) whose text
    contains it.  A target that is given but cannot be found is an error.
    """
    if target_paragraph_index is not None:
        return view.top_ref(target_paragraph_index)
    if target_text is None or target_text == "":
        return None
    tops = view.top_level()
    for ref in tops:
        if target_text in S.node_text(ref.node):
            return ref
    wanted = " ".join(target_text.split()).lower()
    for ref in tops:
        if wanted and wanted in " ".join(S.node_text(ref.node).split()).lower():
            return ref
    hits = view.find_textblocks_by_text(target_text)
    if hits:
        top = hits[0]
        while top.parent is not None:
            top = top.parent
        return top
    raise ValueError(
        f"target_text={target_text!r} was not found in the document. Use get_document_text or "
        "find_text_in_document to check the wording, or pass target_paragraph_index."
    )
