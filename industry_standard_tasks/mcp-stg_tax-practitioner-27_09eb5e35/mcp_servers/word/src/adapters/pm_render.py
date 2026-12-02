"""Reading page content: plain text for agents, and editor positions for comment anchors.

* :func:`document_text` / :func:`block_lines` - the document as text, one block per line, with
  the few markers needed to keep what the page shows (list bullets and numbers, checklist
  ticks, table cell separators, struck-through text).
* :func:`editor_pages` / :func:`locate_anchor` / :func:`text_between` - the pages the editor
  opens (one TipTap instance per page block, split again at ``pageBreak`` nodes) and what a
  stored comment anchor (``pageId`` / ``pageIndex`` / ``from`` / ``to``) points at.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from . import pm_schema as S
from .pm_blocks import DocumentView, NodeRef, Page

PAGE_BREAK_LINE = "----- page break -----"


def _data_mime(src: str) -> str:
    return src[5:].split(";", 1)[0].split(",", 1)[0] or "image"


def image_label(attrs: dict[str, Any]) -> str:
    """What a text rendering calls a picture: its alt text or title, else its address - or, for a
    picture embedded in the document as a ``data:`` URI (every picture of an imported document),
    'embedded <type>' instead of hundreds of thousands of base64 characters."""
    label = attrs.get("alt") or attrs.get("title")
    if label:
        return str(label)
    src = str(attrs.get("src") or "")
    return f"embedded {_data_mime(src)}" if src.startswith("data:") else src


def short_src(src: Any) -> Any:
    """An image address as a reading tool reports it: a ``data:`` URI is shortened to its type and size."""
    if isinstance(src, str) and src.startswith("data:"):
        return f"data:{_data_mime(src)};base64,... ({len(src)} characters, embedded in the document)"
    return src


# ---------------------------------------------------------------------------
# text
# ---------------------------------------------------------------------------

def inline_text(block: dict[str, Any], strike_markers: bool = True) -> str:
    """Text of a paragraph / heading; hard breaks become line breaks.

    With *strike_markers* a struck-through run is wrapped in ``~~...~~`` so that text the
    page shows as deleted is not read as live text.
    """
    out: list[str] = []
    struck_open = False
    for child in block.get("content") or []:
        if S.is_text(child):
            struck = strike_markers and S.has_mark(child.get("marks"), "strike")
            if struck != struck_open:
                out.append("~~")
                struck_open = struck
            out.append(child.get("text", ""))
        else:
            if struck_open:
                out.append("~~")
                struck_open = False
            if child.get("type") == "hardBreak":
                out.append("\n")
            elif child.get("type") == "emoji":
                attrs = child.get("attrs") or {}
                out.append(str(attrs.get("emoji") or attrs.get("name") or ""))
            elif child.get("type") == "inlineLinkPreview":
                # Insert > Link: the page shows the link's display text (else its address)
                attrs = child.get("attrs") or {}
                out.append(str(attrs.get("displayText") or attrs.get("url") or ""))
    if struck_open:
        out.append("~~")
    return "".join(out)


def block_lines(node: dict[str, Any], strike_markers: bool = True, indent: str = "") -> list[str]:
    """Text lines of one block (a paragraph is one line, a list one line per item, a table one per row)."""
    node_type = node.get("type")
    if S.is_textblock(node):
        return [indent + inline_text(node, strike_markers)]
    if node_type in S.LIST_TYPES:
        lines: list[str] = []
        start = int((node.get("attrs") or {}).get("start") or 1)
        for number, item in enumerate(node.get("content") or []):
            if node_type == "taskList":
                marker = "[x] " if (item.get("attrs") or {}).get("checked") else "[ ] "
            elif node_type == "orderedList":
                marker = f"{start + number}. "
            else:
                marker = "- "
            first = True
            for child in item.get("content") or []:
                for line in block_lines(child, strike_markers, ""):
                    lines.append(indent + (marker if first else " " * len(marker)) + line)
                    first = False
            if first:
                lines.append(indent + marker)
        return lines
    if node_type == "table":
        lines = []
        for row in node.get("content") or []:
            cells = []
            for cell in row.get("content") or []:
                parts: list[str] = []
                for child in cell.get("content") or []:
                    parts.extend(block_lines(child, strike_markers, ""))
                cells.append(" / ".join(part for part in parts if part.strip()))
            lines.append(indent + " | ".join(cells))
        return lines
    if node_type == "blockquote":
        lines = []
        for child in node.get("content") or []:
            lines.extend(block_lines(child, strike_markers, indent + "> "))
        return lines
    if node_type == "pageBreak":
        return [PAGE_BREAK_LINE]
    if node_type == "image":
        label = image_label(node.get("attrs") or {})
        return [f"{indent}[image: {label}]" if label else f"{indent}[image]"]
    if isinstance(node.get("content"), list) and node["content"]:
        lines = []
        for child in node["content"]:
            if not S.is_text(child):
                lines.extend(block_lines(child, strike_markers, indent))
        return lines or [indent + S.node_text(node)]
    text = S.node_text(node)
    return [indent + text] if text else []


def document_text(view: DocumentView, strike_markers: bool = True) -> str:
    """The whole document as text: one line per block, pages in order."""
    lines: list[str] = []
    for ref in view.top_level():
        lines.extend(block_lines(ref.node, strike_markers))
    return "\n".join(lines)


def block_text(node: dict[str, Any], strike_markers: bool = False) -> str:
    return "\n".join(block_lines(node, strike_markers))


# JavaScript's ``\s`` (what ``String.prototype.split(/\s+/)`` and ``trim()`` treat as space)
_JS_SPACE = re.compile("[\t\n\v\f\r \u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff]+")


def status_bar_word_count(view: DocumentView) -> int:
    """The word count the editor's status bar shows for this content.

    ``countWords`` in ``components/editor/PagesContainer.tsx``: every text node's text followed
    by a space, the whole split on whitespace.  A formatting change inside a word therefore
    starts a new word, and nothing but text is counted (no list markers, no cell separators).
    """
    total = 0
    for page in view.pages:
        parts: list[str] = []

        def visit(node: dict[str, Any]) -> None:
            if node.get("type") == "text" and node.get("text"):
                parts.append(node["text"] + " ")
            children = node.get("content")
            if isinstance(children, list):
                for child in children:
                    if isinstance(child, dict):
                        visit(child)

        visit(page.doc)
        total += sum(1 for word in _JS_SPACE.split("".join(parts)) if word)
    return total


# ---------------------------------------------------------------------------
# editor pages and comment anchors
# ---------------------------------------------------------------------------

@dataclass
class EditorPage:
    """One page as the editor opens it (``blocksToPages``)."""

    page_id: str
    page_index: int              # index among all editor pages of the document
    block_id: int | None         # the page block the content lives in
    nodes: list[NodeRef]         # its top-level blocks
    size: int                    # size of its content (ProseMirror ``doc.content.size``)


def editor_pages(view: DocumentView) -> list[EditorPage]:
    doc_id = view.document.get("id")
    by_page: dict[int, list[NodeRef]] = {}
    for ref in view.top_level():
        by_page.setdefault(id(ref.page), []).append(ref)
    out: list[EditorPage] = []
    for page in view.pages:
        segments: list[list[NodeRef]] = [[]]
        for ref in by_page.get(id(page), []):
            if ref.type == "pageBreak":
                segments.append([])
            else:
                segments[-1].append(ref)
        for number, nodes in enumerate(segments):
            out.append(EditorPage(
                page_id=f"page-doc{doc_id}-{page.block_id}-{page.page_index}-{number}",
                page_index=len(out),
                block_id=page.block_id,
                nodes=nodes,
                # an empty segment is shown as one empty paragraph
                size=sum(S.node_size(ref.node) for ref in nodes) if nodes else 2,
            ))
    return out


def _utf16_slice(text: str, start: int, end: int) -> str:
    raw = text.encode("utf-16-le")
    return raw[max(start, 0) * 2:max(end, 0) * 2].decode("utf-16-le", errors="ignore")


def text_between(nodes: list[dict[str, Any]], start: int, end: int, separator: str = " ") -> str:
    """``doc.textBetween(from, to, separator)`` over a page's top-level nodes."""
    out: list[str] = []
    first = [True]

    def visit(children: list[dict[str, Any]], pos: int) -> None:
        for node in children:
            node_end = pos + S.node_size(node)
            if node_end > start and pos < end:
                if S.is_text(node):
                    out.append(_utf16_slice(node.get("text", ""), max(start, pos) - pos, end - pos))
                elif not S.is_leaf(node):
                    if S.is_textblock(node):
                        if first[0]:
                            first[0] = False
                        else:
                            out.append(separator)
                    visit(node.get("content") or [], pos + 1)
            pos = node_end

    visit(nodes, 0)
    return "".join(out)


def parse_position(raw: Any) -> dict[str, Any]:
    """``comments.position_data`` (a JSON string) as a dict; ``{}`` when absent or unreadable."""
    import json

    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
        except ValueError:
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def locate_anchor(pages: list[EditorPage], position: dict[str, Any], block_id: int | None = None) -> dict[str, Any] | None:
    """What a stored comment anchor points at in the current content.

    Returns ``None`` for a comment without a range.  Otherwise: the editor page, the
    top-level block (``paragraph_index``) the range starts in, the text now found in the
    range, and ``matches_anchored_text`` (false when the text was edited after the comment
    was made, so the stored range no longer covers the passage it was put on).
    """
    start = position.get("from", position.get("rangeStart", position.get("start")))
    end = position.get("to", position.get("rangeEnd", position.get("end")))
    if not isinstance(start, (int, float)) or not isinstance(end, (int, float)) or isinstance(start, bool):
        return None
    start, end = int(start), int(end)
    page: EditorPage | None = None
    page_id = position.get("pageId")
    if page_id:
        page = next((p for p in pages if p.page_id == page_id), None)
    index = position.get("pageIndex")
    if page is None and isinstance(index, int) and 0 <= index < len(pages):
        page = pages[index]
    if page is None and block_id is not None:
        page = next((p for p in pages if p.block_id == block_id), None)
    if page is None and pages:
        page = pages[0]
    if page is None:
        return None
    info: dict[str, Any] = {"from": start, "to": end, "page": page.page_index + 1, "page_id": page.page_id}
    pos = 0
    for ref in page.nodes:
        size = S.node_size(ref.node)
        if pos <= start < pos + size:
            info["paragraph_index"] = ref.top_index
            info["block_type"] = ref.type
            break
        pos += size
    in_range = 0 <= start <= end <= page.size
    info["in_range"] = in_range
    current = text_between([ref.node for ref in page.nodes], start, end) if in_range and end > start else ""
    info["text_in_range"] = current
    anchored = position.get("selectedText")
    if isinstance(anchored, str) and anchored:
        info["matches_anchored_text"] = current.strip() == anchored.strip()
    return info
