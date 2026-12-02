"""The editor's TipTap schema, as far as the MCP tools need it.

The Word UI keeps every page as one TipTap document (``block_type='page'``) and saves it with
``editor.getJSON()``.  Tools that edit page content have to produce the JSON that the editor
itself would have produced, so this module records, per node / mark type, the attributes the
schema defines and their defaults (sources: ``frontend/components/editor/PageEditor.tsx`` and
the extensions it loads).

Nothing here talks to the backend; these are pure helpers.
"""

from __future__ import annotations

import copy
import json
from typing import Any

# ---------------------------------------------------------------------------
# node categories
# ---------------------------------------------------------------------------

# Nodes without content (ProseMirror "leaf" nodes); each occupies exactly one position.
LEAF_TYPES = {
    "image", "hardBreak", "horizontalRule", "pageBreak", "columnBreak",
    "emoji", "equation", "inlineLinkPreview", "pageNumber",
}
# Nodes whose content is inline (text + inline atoms).
TEXTBLOCK_TYPES = {"paragraph", "heading", "codeBlock"}
LIST_TYPES = {"bulletList", "orderedList", "taskList", "multiLevelList"}
LIST_ITEM_TYPE = {"bulletList": "listItem", "orderedList": "listItem", "multiLevelList": "listItem", "taskList": "taskItem"}
ITEM_TYPES = {"listItem", "taskItem"}
CELL_TYPES = {"tableCell", "tableHeader"}

# ---------------------------------------------------------------------------
# default attributes (what getJSON() emits for an untouched node)
# ---------------------------------------------------------------------------

# TextAlign + ParagraphBackground + LineNumbering (global attributes, emitted first and in
# extension order) followed by StyledParagraph's own attributes - the key order getJSON() uses.
PARAGRAPH_DEFAULTS: dict[str, Any] = {
    "textAlign": None,
    "backgroundColor": None,
    "suppressLineNumber": False,
    "styleName": None,
    "textIndent": 0,
    "marginLeft": 0,
    "indentLeft": 0,
    "indentRight": 0,
    "dir": None,
    "lineHeight": None,
    "spacingBefore": 0,
    "spacingAfter": 0,
    "specialIndent": "none",
    "borderTop": False,
    "borderBottom": False,
    "borderLeft": False,
    "borderRight": False,
    "borderWidth": 0.5,
    "borderStyle": "solid",
    "borderColor": "#000000",
    "borderPadding": 0,
    "dontAddSpace": False,
    "keepWithNext": False,
    "widowOrphanControl": True,
    "keepLinesTogether": False,
    "pageBreakBefore": False,
}
# TextAlign + ParagraphBackground + LineNumbering (global) followed by Heading's own ``level``
HEADING_DEFAULTS: dict[str, Any] = {
    "textAlign": None,
    "backgroundColor": None,
    "suppressLineNumber": False,
    "level": 1,
}
BULLET_LIST_DEFAULTS: dict[str, Any] = {"bulletChar": "•", "bulletFont": None}
ORDERED_LIST_DEFAULTS: dict[str, Any] = {"start": 1, "type": None, "numberingType": "decimal", "numberingSuffix": "period"}
LIST_ITEM_DEFAULTS: dict[str, Any] = {"data-bullet-char": None, "data-bullet-font": None}
TASK_ITEM_DEFAULTS: dict[str, Any] = {"checked": False, "checkboxStyle": "default"}
BLOCKQUOTE_DEFAULTS: dict[str, Any] = {"class": "quote-style"}
TABLE_DEFAULTS: dict[str, Any] = {
    "style": None,
    "class": "tiptap-table",
    "data-table-id": None,
    "data-table-style": "plain-table-1",
    "data-table-color": None,
}
# TableCell / TableHeader as extended in PageEditor.tsx (+ tableCellBorderAttributes)
CELL_DEFAULTS: dict[str, Any] = {
    "colspan": 1,
    "rowspan": 1,
    "colwidth": None,
    "style": None,
    "borderTop": False,
    "borderBottom": False,
    "borderLeft": False,
    "borderRight": False,
    "borderWidth": 0.5,
    "borderStyle": "solid",
    "borderColor": "#000000",
    "borderNone": False,
}
# ResizableImage (extends @tiptap/extension-image), preceded by the global attribute
# ``bookmarkId`` that DocumentLinkNavigation (components/extensions/editor/DocumentLink.ts,
# priority 1000) gives image, pageBreak, horizontalRule, codeBlock and inlineLinkPreview nodes.
IMAGE_DEFAULTS: dict[str, Any] = {
    "bookmarkId": None,
    "src": None,
    "alt": None,
    "title": None,
    "width": None,
    "height": None,
    "cropData": None,
    "rotation": 0,
    "flipX": False,
    "flipY": False,
    "textAlign": None,
    "wrapText": "inline",
    "borderColor": "white",
    "borderStyle": "solid",
    "borderWidth": None,
    "pictureStyle": "none",
}
# InlineLinkPreview (components/extensions/insertRibbon/InlineLinkPreviewExtension.ts): the
# global bookmarkId first, then its own url / displayText - what Insert > Link stores.
INLINE_LINK_PREVIEW_DEFAULTS: dict[str, Any] = {"bookmarkId": None, "url": "", "displayText": ""}
# TwemojiEmoji (components/extensions/emoji/TwemojiEmoji.ts): name, then the character.
EMOJI_DEFAULTS: dict[str, Any] = {"name": None, "emoji": None}
# TextStyle carries the attributes contributed by Color, FontFamily and FontSize.
TEXT_STYLE_DEFAULTS: dict[str, Any] = {"color": None, "fontFamily": None, "fontSize": None}

NODE_DEFAULTS: dict[str, dict[str, Any]] = {
    "paragraph": PARAGRAPH_DEFAULTS,
    "heading": HEADING_DEFAULTS,
    "bulletList": BULLET_LIST_DEFAULTS,
    "orderedList": ORDERED_LIST_DEFAULTS,
    "listItem": LIST_ITEM_DEFAULTS,
    "taskItem": TASK_ITEM_DEFAULTS,
    "blockquote": BLOCKQUOTE_DEFAULTS,
    "table": TABLE_DEFAULTS,
    "tableCell": CELL_DEFAULTS,
    "tableHeader": CELL_DEFAULTS,
    "image": IMAGE_DEFAULTS,
    "inlineLinkPreview": INLINE_LINK_PREVIEW_DEFAULTS,
    "emoji": EMOJI_DEFAULTS,
}

# Attributes that exist on both paragraphs and headings; ``setNode`` carries them over when a
# paragraph becomes a heading or the other way round.
SHARED_TEXTBLOCK_ATTRS = ("backgroundColor", "suppressLineNumber", "textAlign")

# Rank used to keep a text node's marks in a stable order (ProseMirror sorts by schema rank;
# the editor re-sorts on load, so this only has to be deterministic).
MARK_ORDER = [
    "link", "bold", "code", "italic", "strike", "underline", "characterStyle",
    "subscript", "superscript", "textStyle", "highlight", "bookmark",
]


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------

# ``Node.toJSON()`` emits type, attrs, content, marks and - for text nodes - text, in that order.
_NODE_KEY_ORDER = ("type", "attrs", "content", "marks", "text")


def _in_editor_key_order(value: Any) -> Any:
    """Copy of a node tree whose node / mark keys are in the order ``getJSON()`` writes them.

    Only the order of keys changes (attribute dicts are left exactly as they are), so that a
    saved page is byte-for-byte what ``JSON.stringify(editor.getJSON())`` gives for the same
    nodes and the backend derives the same ``content_hash`` from it.
    """
    if isinstance(value, list):
        return [_in_editor_key_order(item) for item in value]
    if isinstance(value, dict) and isinstance(value.get("type"), str):
        ordered: dict[str, Any] = {}
        for key in _NODE_KEY_ORDER:
            if key in value:
                ordered[key] = _in_editor_key_order(value[key]) if key in ("content", "marks") else value[key]
        for key, item in value.items():
            if key not in ordered:
                ordered[key] = item
        return ordered
    return value


def dumps(doc: dict[str, Any]) -> str:
    """Serialise a page document the way ``JSON.stringify(editor.getJSON())`` does.

    Compact separators, unicode kept, node keys in ProseMirror's order.
    """
    return json.dumps(_in_editor_key_order(doc), ensure_ascii=False, separators=(",", ":"))


def utf16_len(text: str) -> int:
    """Length in UTF-16 code units, i.e. what a JavaScript string / ProseMirror counts."""
    return len(text.encode("utf-16-le")) // 2


def is_leaf(node: dict[str, Any]) -> bool:
    return node.get("type") in LEAF_TYPES


def is_text(node: dict[str, Any]) -> bool:
    return node.get("type") == "text"


def is_textblock(node: dict[str, Any]) -> bool:
    return node.get("type") in TEXTBLOCK_TYPES


def node_size(node: dict[str, Any]) -> int:
    """ProseMirror ``nodeSize``: text length, 1 for leaves, content size + 2 otherwise."""
    if is_text(node):
        return utf16_len(node.get("text", ""))
    if is_leaf(node):
        return 1
    return 2 + sum(node_size(child) for child in node.get("content") or [])


def node_text(node: dict[str, Any]) -> str:
    """All text below *node*, concatenated (no separators)."""
    if is_text(node):
        return node.get("text", "")
    return "".join(node_text(child) for child in node.get("content") or [])


def with_defaults(node_type: str, attrs: dict[str, Any] | None = None, **overrides: Any) -> dict[str, Any]:
    """Full attribute dict for *node_type*: schema defaults, then *attrs*, then *overrides*.

    Attributes the schema does not define for that node type are dropped, exactly as
    ``NodeType.create`` does when the editor builds a node.
    """
    defaults = NODE_DEFAULTS.get(node_type)
    if defaults is None:
        merged = dict(attrs or {})
        merged.update(overrides)
        return merged
    merged = copy.deepcopy(defaults)
    for source in (attrs or {}, overrides):
        for key, value in source.items():
            if key in defaults:
                merged[key] = value
    return merged


def ensure_attrs(node: dict[str, Any]) -> dict[str, Any]:
    """Return ``node['attrs']``, creating it (filled with schema defaults) when it is missing.

    Existing attributes keep their values; missing ones are only added for node types whose
    defaults are known, so a node touched by a tool ends up with the complete attribute set the
    editor would save, in the schema's attribute order (attributes the schema does not know
    are kept, behind the known ones).
    """
    attrs = node.get("attrs")
    defaults = NODE_DEFAULTS.get(node.get("type", ""))
    if attrs is None:
        attrs = copy.deepcopy(defaults) if defaults is not None else {}
        node["attrs"] = attrs
    elif defaults is not None and any(key not in attrs for key in defaults):
        merged = {key: attrs[key] if key in attrs else copy.deepcopy(value) for key, value in defaults.items()}
        merged.update({key: value for key, value in attrs.items() if key not in defaults})
        attrs.clear()  # in place: callers and the node share this dict
        attrs.update(merged)
    return attrs


def new_paragraph(content: list[dict[str, Any]] | None = None, attrs: dict[str, Any] | None = None) -> dict[str, Any]:
    node: dict[str, Any] = {"type": "paragraph", "attrs": with_defaults("paragraph", attrs)}
    if content:
        node["content"] = content
    return node


def new_text(text: str, marks: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    node: dict[str, Any] = {"type": "text", "text": text}
    if marks:
        node["marks"] = sort_marks(copy.deepcopy(marks))
    return node


def new_cell(cell_type: str) -> dict[str, Any]:
    """``cellType.createAndFill()``: default attributes and one empty default paragraph."""
    return {"type": cell_type, "attrs": with_defaults(cell_type), "content": [new_paragraph()]}


# ---------------------------------------------------------------------------
# marks
# ---------------------------------------------------------------------------

def _mark_rank(mark: dict[str, Any]) -> int:
    try:
        return MARK_ORDER.index(mark.get("type", ""))
    except ValueError:
        return len(MARK_ORDER)


def sort_marks(marks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(marks, key=_mark_rank)  # stable: unknown types keep their relative order


def marks_key(marks: list[dict[str, Any]] | None) -> str:
    """Canonical form used to decide whether two text nodes carry the same marks."""
    return json.dumps(sort_marks(list(marks or [])), sort_keys=True, ensure_ascii=False)


def has_mark(marks: list[dict[str, Any]] | None, mark_type: str) -> bool:
    return any(mark.get("type") == mark_type for mark in marks or [])


def get_mark(marks: list[dict[str, Any]] | None, mark_type: str) -> dict[str, Any] | None:
    for mark in marks or []:
        if mark.get("type") == mark_type:
            return mark
    return None


def add_mark(marks: list[dict[str, Any]] | None, mark: dict[str, Any]) -> list[dict[str, Any]]:
    """``Mark.addToSet``: a mark replaces an existing mark of the same type."""
    result = [m for m in (marks or []) if m.get("type") != mark.get("type")]
    result.append(copy.deepcopy(mark))
    return sort_marks(result)


def remove_mark(marks: list[dict[str, Any]] | None, mark_type: str) -> list[dict[str, Any]]:
    return [m for m in (marks or []) if m.get("type") != mark_type]


def merge_text_style(marks: list[dict[str, Any]] | None, **attrs: Any) -> list[dict[str, Any]]:
    """``setMark('textStyle', attrs)``: merge into an existing textStyle mark or add a new one."""
    existing = get_mark(marks, "textStyle")
    merged = copy.deepcopy(TEXT_STYLE_DEFAULTS)
    if existing:
        merged.update(existing.get("attrs") or {})
    merged.update(attrs)
    return add_mark(marks, {"type": "textStyle", "attrs": merged})


def unset_text_style(marks: list[dict[str, Any]] | None, key: str) -> list[dict[str, Any]]:
    """``setMark('textStyle', {key: null}).removeEmptyTextStyle()``."""
    existing = get_mark(marks, "textStyle")
    if not existing:
        return list(marks or [])
    merged = copy.deepcopy(TEXT_STYLE_DEFAULTS)
    merged.update(existing.get("attrs") or {})
    merged[key] = None
    if not any(merged.values()):
        return remove_mark(marks, "textStyle")
    return add_mark(marks, {"type": "textStyle", "attrs": merged})
