"""Block-level view of a Word document made of page blocks.

A document is stored as one ``block_type='page'`` row per page, each holding a TipTap ``doc``.
:class:`DocumentView` loads those pages, numbers the top-level nodes across pages (the
``paragraph_index`` the existing tools already use), walks nested content with ProseMirror
positions, and offers the structural edits the ribbon performs on blocks: wrapping paragraphs
in lists, lifting list items, inserting sibling blocks.

Pure data manipulation - saving the changed pages is the caller's job.
"""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from typing import Any, Iterator

from . import pm_schema as S
from . import pm_text as T

EMPTY_PAGE_JSON = '{"type":"doc","content":[{"type":"paragraph"}]}'


class Page:
    """One page block and its parsed TipTap document."""

    def __init__(self, block: dict[str, Any], page_index: int) -> None:
        self.block = block
        # ``None`` for the not-yet-saved first page of a document without page blocks
        self.block_id: int | None = block["id"]
        self.page_index = page_index  # index among the document's pages
        raw = block.get("content") or EMPTY_PAGE_JSON
        try:
            doc = json.loads(raw)
        except (TypeError, ValueError):
            doc = None
        if not isinstance(doc, dict) or doc.get("type") != "doc":
            # Never guess: saving a guessed page would overwrite whatever is stored there.
            raise ValueError(
                f"Page {page_index + 1} of this document (block {self.block_id}) does not hold a TipTap "
                "document; refusing to read or edit it."
            )
        self.doc: dict[str, Any] = doc
        self._original = S.dumps(doc)

    @property
    def content(self) -> list[dict[str, Any]]:
        if not isinstance(self.doc.get("content"), list):
            self.doc["content"] = []
        return self.doc["content"]

    @property
    def dirty(self) -> bool:
        return S.dumps(self.doc) != self._original

    def serialize(self) -> str:
        if not self.content:
            # a page is never empty in the editor (doc content is ``block+``)
            self.doc["content"] = [{"type": "paragraph"}]
        return S.dumps(self.doc)


@dataclass
class NodeRef:
    """A node inside a page, with enough context to edit around it."""

    page: Page
    node: dict[str, Any]
    container: list[dict[str, Any]]  # the list holding ``node`` (its parent's content)
    index: int                       # position of ``node`` in ``container``
    parent: "NodeRef | None"         # ``None`` for top-level nodes
    top_index: int                   # document-wide index of the top-level ancestor
    pos: int                         # ProseMirror position right before ``node`` in the page doc
    depth: int = 0
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def type(self) -> str:
        return self.node.get("type", "")

    @property
    def content_start(self) -> int:
        """ProseMirror position of the start of this node's content."""
        return self.pos + 1

    def ancestors(self) -> list["NodeRef"]:
        out: list[NodeRef] = []
        current = self.parent
        while current is not None:
            out.append(current)
            current = current.parent
        return out

    def closest(self, types: set[str]) -> "NodeRef | None":
        for ancestor in self.ancestors():
            if ancestor.type in types:
                return ancestor
        return None


class DocumentView:
    """All pages of one document plus cross-page indexing helpers."""

    def __init__(self, document: dict[str, Any], blocks: list[dict[str, Any]]) -> None:
        self.document = document
        page_blocks = sorted(
            (b for b in blocks if not b.get("is_deleted") and b.get("block_type") == "page"),
            key=lambda b: (b.get("block_index") or 0),
        )
        self.pages = [Page(block, index) for index, block in enumerate(page_blocks)]

    # -- iteration ----------------------------------------------------------------

    def top_level(self) -> list[NodeRef]:
        refs: list[NodeRef] = []
        top = 0
        for page in self.pages:
            pos = 0
            for index, node in enumerate(page.content):
                refs.append(NodeRef(page, node, page.content, index, None, top, pos, 0))
                pos += S.node_size(node)
                top += 1
        return refs

    def walk(self, root: NodeRef | None = None) -> Iterator[NodeRef]:
        """Depth-first over every non-text node (below *root* when given, *root* included)."""
        roots = [root] if root is not None else self.top_level()
        for ref in roots:
            yield from self._walk(ref)

    def _walk(self, ref: NodeRef) -> Iterator[NodeRef]:
        yield ref
        node = ref.node
        if S.is_text(node) or S.is_leaf(node) or S.is_textblock(node):
            return
        children = node.get("content")
        if not isinstance(children, list):
            return
        pos = ref.pos + 1
        for index, child in enumerate(children):
            if not S.is_text(child):
                yield from self._walk(NodeRef(ref.page, child, children, index, ref, ref.top_index, pos, ref.depth + 1))
            pos += S.node_size(child)

    def textblocks(self, root: NodeRef | None = None) -> list[NodeRef]:
        return [ref for ref in self.walk(root) if S.is_textblock(ref.node)]

    def tables(self) -> list[NodeRef]:
        """Top-level tables in document order (the ``table_index`` numbering)."""
        return [ref for ref in self.top_level() if ref.type == "table"]

    def top_count(self) -> int:
        return sum(len(page.content) for page in self.pages)

    def dirty_pages(self) -> list[Page]:
        return [page for page in self.pages if page.dirty]

    # -- targeting ----------------------------------------------------------------

    def top_ref(self, paragraph_index: int) -> NodeRef:
        refs = self.top_level()
        if not isinstance(paragraph_index, int) or isinstance(paragraph_index, bool):
            raise ValueError("paragraph_index must be an integer")
        if paragraph_index < 0 or paragraph_index >= len(refs):
            if not refs:
                raise ValueError("paragraph_index is out of range: the document has no content blocks")
            raise ValueError(
                f"paragraph_index={paragraph_index} is out of range: the document has {len(refs)} "
                f"top-level blocks (valid indexes 0-{len(refs) - 1}; see get_document_structure)"
            )
        return refs[paragraph_index]

    def find_textblocks_by_text(self, target_text: str, root: NodeRef | None = None) -> list[NodeRef]:
        """Textblocks whose text contains *target_text* (exact first, then case/space-insensitive)."""
        blocks = self.textblocks(root)
        hits = [ref for ref in blocks if target_text in T.visible_text(ref.node)]
        if hits:
            return hits
        wanted = " ".join(target_text.split()).lower()
        if not wanted:
            return []
        return [ref for ref in blocks if wanted in " ".join(T.visible_text(ref.node).split()).lower()]

    def select_textblocks(
        self,
        paragraph_index: int | None = None,
        target_text: str | None = None,
        *,
        all_matches: bool = False,
    ) -> list[NodeRef]:
        """Resolve the common ``paragraph_index`` / ``target_text`` pair to textblocks.

        * ``paragraph_index`` alone: every paragraph/heading inside that top-level block
          (the block itself when it is one) - like selecting the whole block in the editor.
        * ``target_text`` alone: the first paragraph/heading containing the text, anywhere in
          the document including list items and table cells (all of them if *all_matches*).
        * both: the text is looked for inside the indexed block only.
        """
        if paragraph_index is None and (target_text is None or target_text == ""):
            raise ValueError(
                "Say which paragraph to change: pass paragraph_index (a top-level block index from "
                "get_document_structure) or target_text (text the paragraph contains)."
            )
        root = self.top_ref(paragraph_index) if paragraph_index is not None else None
        if target_text:
            hits = self.find_textblocks_by_text(target_text, root)
            if not hits:
                where = f" inside block {paragraph_index}" if root is not None else ""
                raise ValueError(
                    f"target_text={target_text!r} was not found{where}. Use find_text_in_document or "
                    "get_document_structure to see the document's text."
                )
            return hits if all_matches else hits[:1]
        assert root is not None
        blocks = self.textblocks(root)
        if not blocks:
            raise ValueError(
                f"Block {paragraph_index} is a '{root.type}' with no paragraph text; choose a paragraph, "
                "heading, list or table block."
            )
        return blocks

    def find_occurrences(
        self,
        text: str,
        *,
        match_case: bool = True,
        whole_word: bool = False,
        paragraph_index: int | None = None,
    ) -> list[tuple[NodeRef, int, int]]:
        """Every occurrence of *text* as ``(textblock, start, end)`` in document order."""
        root = self.top_ref(paragraph_index) if paragraph_index is not None else None
        out: list[tuple[NodeRef, int, int]] = []
        for ref in self.textblocks(root):
            for start, end in T.find_matches(T.visible_text(ref.node), text, match_case, whole_word):
                out.append((ref, start, end))
        return out


# ---------------------------------------------------------------------------
# lists
# ---------------------------------------------------------------------------

def _as_default_paragraph(block: dict[str, Any]) -> dict[str, Any]:
    """``clearNodes``: the block becomes the default paragraph (attributes reset, text kept)."""
    node: dict[str, Any] = {"type": "paragraph", "attrs": S.with_defaults("paragraph")}
    if block.get("content"):
        node["content"] = block["content"]
    return node


def _item_for(block: dict[str, Any], item_type: str) -> dict[str, Any]:
    """Wrap one textblock in a list item, the way ``toggleList`` does.

    A paragraph is wrapped as it is; a heading cannot start a list item, so the editor first
    turns it into a default paragraph.
    """
    paragraph = block if block.get("type") == "paragraph" else _as_default_paragraph(block)
    if paragraph.get("type") == "paragraph":
        S.ensure_attrs(paragraph)
    return {"type": item_type, "attrs": S.with_defaults(item_type), "content": [paragraph]}


def _convert_item(item: dict[str, Any], item_type: str) -> dict[str, Any]:
    """Re-home an item's content in another item type (bullet/numbered item <-> task item).

    The editor gets there by lifting the paragraph out of the old list (``clearNodes`` resets
    it to the default paragraph) and wrapping it again.
    """
    if item.get("type") == item_type:
        return item
    content = list(item.get("content") or [])
    if content and S.is_textblock(content[0]):
        content[0] = _as_default_paragraph(content[0])
    elif not content:
        content = [S.new_paragraph()]
    return {"type": item_type, "attrs": S.with_defaults(item_type), "content": content}


def sync_bullet_items(list_node: dict[str, Any]) -> None:
    """``CustomListItem`` plugin: each item of a bullet list mirrors the list's bullet char/font."""
    if list_node.get("type") != "bulletList":
        return
    attrs = S.ensure_attrs(list_node)
    for item in list_node.get("content") or []:
        if item.get("type") == "listItem":
            item_attrs = item.setdefault("attrs", {})
            item_attrs["data-bullet-char"] = attrs.get("bulletChar") or "•"
            item_attrs["data-bullet-font"] = attrs.get("bulletFont")


def new_list(list_type: str, items: list[dict[str, Any]]) -> dict[str, Any]:
    node: dict[str, Any] = {"type": list_type, "content": items}
    if list_type in S.NODE_DEFAULTS:
        node["attrs"] = S.with_defaults(list_type)
    return node


def _retype_list(list_node: dict[str, Any], list_type: str) -> dict[str, Any]:
    """Give a whole list another type.

    Bullet <-> numbered keeps the items (``setNodeMarkup`` on the list, attributes reset to the
    new type's defaults); switching to or from a checklist converts every item.
    """
    if list_node.get("type") == list_type:
        return list_node
    item_type = S.LIST_ITEM_TYPE[list_type]
    items = [_convert_item(item, item_type) for item in list_node.get("content") or []]
    return new_list(list_type, items)


def _join_adjacent(container: list[dict[str, Any]], index: int) -> int:
    """``joinListBackwards`` / ``joinListForwards``: merge with same-type neighbour lists.

    Returns the index of the (possibly merged) list.  The earlier list keeps its attributes.
    """
    node = container[index]
    if index + 1 < len(container) and container[index + 1].get("type") == node.get("type"):
        node.setdefault("content", []).extend(container[index + 1].get("content") or [])
        del container[index + 1]
    if index > 0 and container[index - 1].get("type") == node.get("type"):
        container[index - 1].setdefault("content", []).extend(node.get("content") or [])
        del container[index]
        index -= 1
    return index


def wrap_range_in_list(container: list[dict[str, Any]], start: int, end: int, list_type: str) -> int:
    """Turn ``container[start:end+1]`` into one list of *list_type*; return the list's index.

    Paragraphs and headings each become an item; lists already in the range are converted to
    the new type and merged in.  The new list is then joined with same-type neighbours.
    """
    item_type = S.LIST_ITEM_TYPE[list_type]
    items: list[dict[str, Any]] = []
    for node in container[start:end + 1]:
        node_type = node.get("type")
        if S.is_textblock(node):
            items.append(_item_for(node, item_type))
        elif node_type in S.LIST_TYPES:
            items.extend(_retype_list(node, list_type).get("content") or [])
        else:
            raise ValueError(
                f"A '{node_type}' block cannot be turned into a list; select only paragraphs, headings and lists."
            )
    if not items:
        raise ValueError("Nothing to convert: the selection holds no paragraphs.")
    if start == end and container[start].get("type") in S.LIST_TYPES:
        replacement = _retype_list(container[start], list_type)
    else:
        replacement = new_list(list_type, items)
    container[start:end + 1] = [replacement]
    return _join_adjacent(container, start)


def split_items_out(
    list_container: list[dict[str, Any]], list_index: int, item_indexes: list[int], replacement: list[dict[str, Any]]
) -> int:
    """Replace some items of a list with *replacement* blocks placed at the list's own level.

    The list is cut around the removed items (items before stay in a list, items after go to a
    second list of the same type/attributes), which is what ``lift`` does.  Returns the index in
    *list_container* of the first replacement block.
    """
    list_node = list_container[list_index]
    items = list_node.get("content") or []
    first, last = min(item_indexes), max(item_indexes)
    before, after = items[:first], items[last + 1:]
    pieces: list[dict[str, Any]] = []
    if before:
        head = copy.deepcopy({k: v for k, v in list_node.items() if k != "content"})
        head["content"] = before
        pieces.append(head)
    insert_at = list_index + len(pieces)
    pieces.extend(replacement)
    if after:
        tail = copy.deepcopy({k: v for k, v in list_node.items() if k != "content"})
        tail["content"] = after
        pieces.append(tail)
    list_container[list_index:list_index + 1] = pieces
    return insert_at


def lift_items(list_container: list[dict[str, Any]], list_index: int, item_indexes: list[int]) -> tuple[int, int]:
    """``liftListItem``: move the content of some items out of their list.

    Returns ``(first_index, count)`` of the lifted blocks in *list_container*.
    """
    items = list_container[list_index].get("content") or []
    first, last = min(item_indexes), max(item_indexes)
    lifted: list[dict[str, Any]] = []
    for item in items[first:last + 1]:
        lifted.extend(item.get("content") or [])
    index = split_items_out(list_container, list_index, list(range(first, last + 1)), lifted)
    return index, len(lifted)


# ---------------------------------------------------------------------------
# sibling insertion
# ---------------------------------------------------------------------------

def insert_blocks_at_textblock(ref: NodeRef, blocks: list[dict[str, Any]], position: str = "after") -> int:
    """``insertContent([...block nodes])`` with the cursor in the textblock *ref*.

    An empty textblock is replaced by the inserted blocks (the editor swaps out an empty
    paragraph); otherwise they become siblings directly after (or before) it.  Returns the
    index of the first inserted block in ``ref.container``.
    """
    is_empty = S.is_textblock(ref.node) and not (ref.node.get("content") or [])
    if is_empty:
        ref.container[ref.index:ref.index + 1] = blocks
        return ref.index
    at = ref.index + 1 if position == "after" else ref.index
    ref.container[at:at] = blocks
    return at
