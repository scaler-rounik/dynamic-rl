"""Inline (text-level) operations on a single TipTap textblock.

A textblock (paragraph / heading) holds a flat list of inline nodes: text nodes carrying marks
and inline atoms (emoji, page number, ...).  The helpers here find text the way the editor's
search does, split text nodes at range boundaries and change marks or text on a range, which
is what the ribbon's formatting commands do to a selection.

Offsets are Python string offsets into the *visible text* of the block, i.e. the concatenation
of its text nodes (inline atoms are skipped, as in ``lib/extensions/SearchAndReplace.ts``).
"""

from __future__ import annotations

import copy
import re
from typing import Any, Callable

from .pm_schema import is_text, marks_key, new_text, node_size, sort_marks, utf16_len

MarkFn = Callable[[list[dict[str, Any]]], list[dict[str, Any]]]

# Link.configure({HTMLAttributes: {...}}) in PageEditor.tsx
LINK_DEFAULTS: dict[str, Any] = {
    "href": None,
    "target": "_blank",
    "rel": "noopener noreferrer",
    "class": "editor-link",
}


# ---------------------------------------------------------------------------
# reading
# ---------------------------------------------------------------------------

def inline_nodes(block: dict[str, Any]) -> list[dict[str, Any]]:
    return block.get("content") or []


def visible_text(block: dict[str, Any]) -> str:
    """Concatenated text of the block's text nodes."""
    return "".join(child.get("text", "") for child in inline_nodes(block) if is_text(child))


def _is_word_char(ch: str) -> bool:
    # JavaScript \w (non-unicode mode): [A-Za-z0-9_]
    return ch.isascii() and (ch.isalnum() or ch == "_")


def _is_boundary(text: str, index: int) -> bool:
    """JavaScript ``\\b`` at *index*."""
    before = _is_word_char(text[index - 1]) if index > 0 else False
    after = _is_word_char(text[index]) if index < len(text) else False
    return before != after


def find_matches(text: str, needle: str, match_case: bool = True, whole_word: bool = False) -> list[tuple[int, int]]:
    """Non-overlapping occurrences of *needle* in *text*, left to right.

    Mirrors the editor's search: literal text, case-insensitive unless *match_case*, and
    ``\\b...\\b`` (ASCII word boundaries, as in JavaScript) when *whole_word*.
    """
    if not needle:
        return []
    flags = 0 if match_case else re.IGNORECASE
    pattern = re.compile(re.escape(needle), flags)
    out: list[tuple[int, int]] = []
    pos = 0
    while pos <= len(text):
        match = pattern.search(text, pos)
        if not match:
            break
        start, end = match.span()
        if whole_word and not (_is_boundary(text, start) and _is_boundary(text, end)):
            pos = start + 1
            continue
        out.append((start, end))
        pos = end if end > start else end + 1
    return out


def pm_offset(block: dict[str, Any], text_offset: int, bias: str = "end") -> int:
    """ProseMirror offset inside *block* for a visible-text offset.

    Counts UTF-16 units for text and the node size of every inline atom in front of the
    resolved boundary (see :func:`locate` for *bias*).
    """
    children = inline_nodes(block)
    index, inner = locate(block, text_offset, bias)
    pos = sum(node_size(child) for child in children[:index])
    if inner:
        pos += utf16_len(children[index].get("text", "")[:inner])
    return pos


def content_size(block: dict[str, Any]) -> int:
    return sum(node_size(child) for child in inline_nodes(block))


# ---------------------------------------------------------------------------
# splitting / normalising
# ---------------------------------------------------------------------------

def normalize(block: dict[str, Any]) -> None:
    """Drop empty text nodes and join neighbours with identical marks (as ProseMirror does)."""
    merged: list[dict[str, Any]] = []
    for child in inline_nodes(block):
        if is_text(child):
            if not child.get("text"):
                continue
            if "marks" in child:
                if child["marks"]:
                    child["marks"] = sort_marks(child["marks"])
                else:
                    del child["marks"]
            if merged and is_text(merged[-1]) and marks_key(merged[-1].get("marks")) == marks_key(child.get("marks")):
                merged[-1]["text"] += child["text"]
                continue
        merged.append(child)
    if merged:
        block["content"] = merged
    else:
        block.pop("content", None)


def locate(block: dict[str, Any], text_offset: int, bias: str = "end") -> tuple[int, int]:
    """Resolve a visible-text offset to ``(child_index, offset_inside_that_text_child)``.

    ``(i, k)`` with ``k > 0`` means "inside text child *i*, after *k* characters"; ``(i, 0)``
    means "at the boundary in front of child *i*" (``i`` may equal the number of children).

    Inline atoms take no visible-text offset, so a boundary next to atoms is ambiguous;
    *bias* decides it the way the editor's own position mapping does:

    * ``"end"``   - directly behind the character before the offset (range ends, "cursor after")
    * ``"start"`` - directly in front of the character at the offset (range starts, "cursor before")
    """
    children = inline_nodes(block)
    if text_offset <= 0 and bias == "end":
        return 0, 0
    remaining = max(text_offset, 0)
    for index, child in enumerate(children):
        if not is_text(child):
            continue
        length = len(child.get("text", ""))
        if remaining < length:
            return index, remaining
        if remaining == length and bias == "end":
            return index + 1, 0
        remaining -= length
    return len(children), 0


def split_at(block: dict[str, Any], text_offset: int, bias: str = "end") -> int:
    """Make *text_offset* fall on a child boundary; return the child index at that boundary."""
    children = inline_nodes(block)
    if "content" not in block:
        block["content"] = children = []
    index, inner = locate(block, text_offset, bias)
    if inner == 0:
        return index
    child = children[index]
    text = child.get("text", "")
    left = copy.deepcopy(child)
    right = copy.deepcopy(child)
    left["text"] = text[:inner]
    right["text"] = text[inner:]
    children[index:index + 1] = [left, right]
    return index + 1


def split_range(block: dict[str, Any], start: int, end: int) -> tuple[int, int]:
    """Split text nodes so ``[start, end)`` is a run of whole children; return its child slice.

    The slice starts at the text node holding the first character and ends behind the text
    node holding the last one (inline atoms strictly in between are inside the slice), which
    is the document range the editor computes for a search match or a text selection.
    """
    first = split_at(block, start, "start")
    last = split_at(block, end, "end")  # can only add a child at or after ``first``
    return first, max(first, last)


# ---------------------------------------------------------------------------
# marks on a range
# ---------------------------------------------------------------------------

def update_marks(block: dict[str, Any], start: int, end: int, fn: MarkFn) -> int:
    """Apply *fn* to the marks of every text node in ``[start, end)``; return nodes changed."""
    if end <= start:
        return 0
    first, last = split_range(block, start, end)
    children = inline_nodes(block)
    changed = 0
    for child in children[first:last]:
        if not is_text(child):
            continue
        before = marks_key(child.get("marks"))
        marks = sort_marks(fn(copy.deepcopy(child.get("marks") or [])))
        if marks:
            child["marks"] = marks
        else:
            child.pop("marks", None)
        if marks_key(child.get("marks")) != before:
            changed += 1
    normalize(block)
    return changed


def range_all_have(block: dict[str, Any], start: int, end: int, predicate: Callable[[list[dict[str, Any]]], bool]) -> bool:
    """True when every text character in ``[start, end)`` satisfies *predicate* on its marks."""
    offset = 0
    seen = False
    for child in inline_nodes(block):
        if not is_text(child):
            continue
        text = child.get("text", "")
        lo, hi = offset, offset + len(text)
        offset = hi
        if hi <= start or lo >= end:
            continue
        seen = True
        if not predicate(child.get("marks") or []):
            return False
    return seen


def range_mark_sets(block: dict[str, Any], start: int, end: int) -> list[list[dict[str, Any]]]:
    """The distinct mark sets of the text in ``[start, end)``, in reading order.

    One entry means the range is formatted uniformly; more than one means it runs over
    differently formatted text (a bold label followed by plain text, a struck word, ...).
    """
    seen: list[str] = []
    out: list[list[dict[str, Any]]] = []
    offset = 0
    for child in inline_nodes(block):
        if not is_text(child):
            continue
        text = child.get("text", "")
        lo, hi = offset, offset + len(text)
        offset = hi
        if hi <= start or lo >= end:
            continue
        key = marks_key(child.get("marks"))
        if key not in seen:
            seen.append(key)
            out.append(copy.deepcopy(child.get("marks") or []))
    return out


# ---------------------------------------------------------------------------
# cursor marks / inserting / replacing text
# ---------------------------------------------------------------------------

def marks_at(block: dict[str, Any], text_offset: int, bias: str = "end") -> list[dict[str, Any]]:
    """``$pos.marks()``: the marks typed text would get at this cursor position.

    Inside a text node: that node's marks.  At a boundary: the marks of the inline node before
    the cursor, or of the node after it when the cursor is at the start of the block.
    (Every mark in this schema is inclusive, so no mark is dropped at a boundary.)
    """
    children = inline_nodes(block)
    if not children:
        return []
    index, inner = locate(block, text_offset, bias)
    if inner > 0:
        reference = children[index]
    elif index > 0:
        reference = children[index - 1]
    else:
        reference = children[0]
    return copy.deepcopy(reference.get("marks") or [])


def insert_text(
    block: dict[str, Any],
    text_offset: int,
    text: str,
    marks: list[dict[str, Any]] | None = None,
    bias: str = "end",
) -> None:
    """``tr.insertText(text, pos)``: insert *text* at the cursor with the cursor's marks."""
    if not text:
        return
    if marks is None:
        marks = marks_at(block, text_offset, bias)
    index = split_at(block, text_offset, bias)
    block.setdefault("content", [])
    block["content"].insert(index, new_text(text, marks))
    normalize(block)


def replace_range(block: dict[str, Any], start: int, end: int, replacement: str) -> None:
    """``tr.insertText(replacement, from, to)`` as the editor's Replace does.

    The replaced range may span several text nodes; the replacement takes the marks of the
    first replaced character (``$from.marksAcross($to)``), except when the whole match lies in
    one link-marked text node: then the editor writes the replacement with a fresh link mark
    carrying only the ``href`` (see ``SearchAndReplace.ts``).
    """
    first, last = split_range(block, start, end)
    children = inline_nodes(block)
    removed = children[first:last]
    text_nodes = [child for child in removed if is_text(child)]
    marks: list[dict[str, Any]] = copy.deepcopy(text_nodes[0].get("marks") or []) if text_nodes else []
    if len(removed) == 1 and text_nodes:
        link = next((m for m in marks if m.get("type") == "link" and (m.get("attrs") or {}).get("href")), None)
        if link is not None:
            # schema.marks.link.create({href}) -> the Link extension's configured defaults
            marks = [{"type": "link", "attrs": {**LINK_DEFAULTS, "href": link["attrs"]["href"]}}]
    new_children: list[dict[str, Any]] = [new_text(replacement, marks)] if replacement else []
    children[first:last] = new_children
    block["content"] = children
    normalize(block)
