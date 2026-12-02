"""List formatting (Home ribbon: Bullets, Numbering, Checklist and their libraries).

The ribbon runs ``toggleBulletList`` / ``toggleOrderedList`` / ``toggleTaskList`` (optionally
followed by ``updateAttributes`` for a library style) on the selected paragraphs; the page is
then saved with ``PATCH /api/blocks/{id}``.  Stored structure:

* bullets    ``bulletList{bulletChar, bulletFont} > listItem{data-bullet-char, data-bullet-font} > paragraph``
* numbering  ``orderedList{start, type, numberingType, numberingSuffix} > listItem > paragraph``
* checklist  ``taskList > taskItem{checked, checkboxStyle} > paragraph``
"""

from __future__ import annotations

import logging
from typing import Any

from ..adapters import pm_blocks as B
from ..adapters import pm_schema as S
from ..adapters import ui_catalog as ui
from ..adapters.doc_session import changed_blocks, ok, open_document, save_document, tool_errors
from ..adapters.pm_blocks import DocumentView, NodeRef
from ..client.backend_api import BackendAPI

logger = logging.getLogger(__name__)

_LIST_TYPES = {
    "bullet": "bulletList", "bullets": "bulletList", "bulleted": "bulletList", "unordered": "bulletList",
    "bulletlist": "bulletList",
    "numbered": "orderedList", "number": "orderedList", "numbering": "orderedList", "ordered": "orderedList",
    "orderedlist": "orderedList",
    "checklist": "taskList", "task": "taskList", "tasks": "taskList", "todo": "taskList", "tasklist": "taskList",
    "none": None, "remove": None, "off": None,
}
_LABEL = {"bulletList": "bullet", "orderedList": "numbered", "taskList": "checklist", "multiLevelList": "multi-level"}


def _resolve_list_type(list_type: str) -> str | None:
    key = (list_type or "").strip().lower().replace(" ", "").replace("_", "").replace("-", "")
    if key not in _LIST_TYPES:
        raise ValueError(
            f"list_type={list_type!r} is not supported. Use 'bullet', 'numbered', 'checklist', or 'none' to "
            "remove list formatting."
        )
    return _LIST_TYPES[key]


def _item_ref(ref: NodeRef) -> NodeRef | None:
    """The list item a textblock sits in (directly), if any."""
    if ref.parent is not None and ref.parent.type in S.ITEM_TYPES and ref.parent.parent is not None \
            and ref.parent.parent.type in S.LIST_TYPES:
        return ref.parent
    return None


def _apply_style(
    list_node: dict[str, Any],
    items: list[dict[str, Any]],
    *,
    bullet_char: str | None,
    bullet_font: str | None,
    numbering: tuple[str, str] | None,
    checklist_style: str | None,
) -> None:
    """The ``updateAttributes`` step of the library dropdowns."""
    list_type = list_node.get("type")
    if list_type == "bulletList":
        attrs = S.ensure_attrs(list_node)
        if bullet_char is not None:
            # toggleBulletListWithChar(char, font): both attributes are written
            attrs["bulletChar"] = bullet_char
            attrs["bulletFont"] = bullet_font
        B.sync_bullet_items(list_node)
    elif list_type == "orderedList":
        attrs = S.ensure_attrs(list_node)
        if numbering is not None:
            attrs["numberingType"], attrs["numberingSuffix"] = numbering
    elif list_type == "taskList":
        for item in items:
            if item.get("type") == "taskItem":
                item_attrs = S.ensure_attrs(item)
                if checklist_style is not None:
                    item_attrs["checkboxStyle"] = checklist_style


def _describe_list(view: DocumentView, list_node: dict[str, Any]) -> dict[str, Any]:
    top_index = None
    for ref in view.walk():
        if ref.node is list_node:
            top_index = ref.top_index
            break
    items = list_node.get("content") or []
    return {
        "list_type": _LABEL.get(list_node.get("type", ""), list_node.get("type")),
        "node_type": list_node.get("type"),
        "paragraph_index": top_index,
        "item_count": len(items),
        "items": [S.node_text(item)[:80] for item in items[:30]],
        "attrs": list_node.get("attrs") or {},
    }


@tool_errors
async def convert_to_list(
    filename: str,
    list_type: str,
    paragraph_index: int | None = None,
    end_paragraph_index: int | None = None,
    target_text: str | None = None,
    bullet_char: str | None = None,
    bullet_font: str | None = None,
    numbering_type: str | None = None,
    numbering_suffix: str | None = None,
    checklist_style: str | None = None,
) -> str:
    node_type = _resolve_list_type(list_type)
    if node_type != "bulletList" and (bullet_char is not None or bullet_font is not None):
        raise ValueError("bullet_char / bullet_font only apply to list_type='bullet'")
    if node_type != "orderedList" and (numbering_type is not None or numbering_suffix is not None):
        raise ValueError("numbering_type / numbering_suffix only apply to list_type='numbered'")
    if node_type != "taskList" and checklist_style is not None:
        raise ValueError("checklist_style only applies to list_type='checklist'")
    char = ui.resolve_bullet_char(bullet_char) if (bullet_char is not None or bullet_font is not None) else None
    numbering = ui.resolve_numbering(numbering_type, numbering_suffix) if (numbering_type or numbering_suffix) else None
    box_style = ui.resolve_checklist_style(checklist_style) if checklist_style is not None else None
    style = {"bullet_char": char, "bullet_font": bullet_font, "numbering": numbering, "checklist_style": box_style}
    if end_paragraph_index is not None and paragraph_index is None:
        raise ValueError("end_paragraph_index needs paragraph_index (the first block of the range)")
    if end_paragraph_index is not None and target_text:
        raise ValueError("Use either target_text (one paragraph) or paragraph_index..end_paragraph_index (a range)")

    async with BackendAPI() as api:
        _document, view = await open_document(api, filename)
        result_list: dict[str, Any] | None = None
        lifted = 0

        if target_text:
            ref = view.select_textblocks(paragraph_index, target_text)[0]
            item = _item_ref(ref)
            if item is not None:
                list_ref = item.parent
                assert list_ref is not None
                container, list_index = list_ref.container, list_ref.index
                current = list_ref.type
                if node_type is None:
                    _, lifted = B.lift_items(container, list_index, [item.index])
                elif current == node_type:
                    result_list = list_ref.node
                    _apply_style(result_list, [item.node], **style)
                elif S.LIST_ITEM_TYPE.get(current) == S.LIST_ITEM_TYPE[node_type]:
                    # bullet <-> numbered: the editor re-types the whole list the cursor is in
                    container[list_index] = B._retype_list(list_ref.node, node_type)
                    result_list = container[B._join_adjacent(container, list_index)]
                    _apply_style(result_list, result_list.get("content") or [], **style)
                else:
                    # to / from a checklist: only this item leaves its list and is wrapped anew
                    new_item = B._convert_item(item.node, S.LIST_ITEM_TYPE[node_type])
                    at = B.split_items_out(container, list_index, [item.index], [B.new_list(node_type, [new_item])])
                    result_list = container[B._join_adjacent(container, at)]
                    _apply_style(result_list, [new_item], **style)
            else:
                if node_type is None:
                    raise ValueError("That paragraph is not in a list, so there is no list formatting to remove")
                index = B.wrap_range_in_list(ref.container, ref.index, ref.index, node_type)
                result_list = ref.container[index]
                _apply_style(result_list, result_list.get("content") or [], **style)
        else:
            if paragraph_index is None:
                raise ValueError(
                    "Say which paragraphs to convert: pass paragraph_index (optionally with end_paragraph_index "
                    "for a range of consecutive blocks) or target_text."
                )
            first = view.top_ref(paragraph_index)
            last = view.top_ref(end_paragraph_index) if end_paragraph_index is not None else first
            if last.top_index < first.top_index:
                raise ValueError("end_paragraph_index must not be smaller than paragraph_index")
            if first.page is not last.page:
                raise ValueError(
                    f"Blocks {first.top_index}-{last.top_index} are on different pages; convert each page's blocks "
                    "in a separate call."
                )
            container = first.container
            if node_type is None:
                for index in range(last.index, first.index - 1, -1):
                    node = container[index]
                    if node.get("type") in S.LIST_TYPES:
                        count = len(node.get("content") or [])
                        _, moved = B.lift_items(container, index, list(range(count)))
                        lifted += moved
                if not lifted:
                    raise ValueError("None of the selected blocks is a list, so there is no list formatting to remove")
            else:
                selected = [n for n in container[first.index:last.index + 1]]
                same_single = len(selected) == 1 and selected[0].get("type") == node_type
                index = first.index if same_single else B.wrap_range_in_list(container, first.index, last.index, node_type)
                result_list = container[index]
                _apply_style(result_list, result_list.get("content") or [], **style)

        saved = await save_document(api, view)
        info = _describe_list(view, result_list) if result_list is not None else None

    if node_type is None:
        return ok(f"List formatting removed ({lifted} block(s) lifted out)", **changed_blocks(view, saved), lifted_blocks=lifted)
    return ok(f"Converted to a {_LABEL[node_type]} list", **changed_blocks(view, saved), list=info)


@tool_errors
async def set_checklist_item_checked(
    filename: str,
    item_text: str,
    checked: bool = True,
    occurrence_index: int = 0,
) -> str:
    if not isinstance(item_text, str) or not item_text.strip():
        raise ValueError("item_text must be text the checklist item contains")
    async with BackendAPI() as api:
        _document, view = await open_document(api, filename)
        wanted = item_text.strip().lower()
        items = [ref for ref in view.walk() if ref.type == "taskItem" and wanted in S.node_text(ref.node).lower()]
        if not items:
            any_items = any(ref.type == "taskItem" for ref in view.walk())
            if not any_items:
                raise ValueError("The document has no checklist items (create one with convert_to_list list_type='checklist')")
            raise ValueError(f"No checklist item contains {item_text!r}; see get_document_structure for the items")
        if isinstance(occurrence_index, bool) or not isinstance(occurrence_index, int) or not (0 <= occurrence_index < len(items)):
            raise ValueError(
                f"occurrence_index={occurrence_index!r} is out of range: {len(items)} checklist item(s) match "
                f"(valid 0-{len(items) - 1})"
            )
        item = items[occurrence_index]
        attrs = S.ensure_attrs(item.node)
        previous = bool(attrs.get("checked"))
        attrs["checked"] = bool(checked)
        saved = await save_document(api, view)
    return ok(
        f"Checklist item {'checked' if checked else 'unchecked'}",
        **changed_blocks(view, saved),
        item_text=S.node_text(item.node)[:120],
        checked=bool(checked),
        previously_checked=previous,
        matching_items=len(items),
    )
