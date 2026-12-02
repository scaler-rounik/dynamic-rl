"""Read tools that address text: one block's text, and where a phrase occurs."""

from __future__ import annotations

import logging
from typing import Any

from ..adapters import pm_render as R
from ..adapters import pm_text as T
from ..adapters.doc_session import describe, ok, open_document, tool_errors
from ..adapters.pm_search import not_found_hint
from ..client.backend_api import BackendAPI

logger = logging.getLogger(__name__)


@tool_errors
async def get_paragraph_text(filename: str, paragraph_index: int) -> str:
    async with BackendAPI() as api:
        document, view = await open_document(api, filename, create_page=False)
        ref = view.top_ref(paragraph_index)
    return ok(
        f"Block {paragraph_index} is a {ref.type}",
        **describe(document),
        paragraph_index=paragraph_index,
        text=R.block_text(ref.node),
        block_type=ref.type,
        page=ref.page.page_index + 1,
    )


@tool_errors
async def find_text_in_document(
    filename: str,
    text_to_find: str,
    match_case: bool = True,
    whole_word: bool = False,
) -> str:
    if not isinstance(text_to_find, str) or text_to_find == "":
        raise ValueError("text_to_find must not be empty")
    async with BackendAPI() as api:
        document, view = await open_document(api, filename, create_page=False)
        hits = view.find_occurrences(text_to_find, match_case=match_case, whole_word=whole_word)
        # nothing found: say whether the document has the passage in another wording
        hint = "" if hits else not_found_hint(view, text_to_find, match_case=match_case, whole_word=whole_word).strip()
    by_block: dict[tuple[int, int], dict[str, Any]] = {}
    for number, (ref, start, end) in enumerate(hits):
        text = T.visible_text(ref.node)
        entry = by_block.setdefault((ref.top_index, id(ref.node)), {
            "paragraph_index": ref.top_index,
            "block_type": ref.type,
            "occurrences": [],
            "count": 0,
        })
        entry["occurrences"].append({
            "occurrence_index": number,
            "start": start,
            "end": end,
            "context": text[max(0, start - 30):min(len(text), end + 30)],
        })
        entry["count"] += 1
    matches = list(by_block.values())
    extra: dict[str, Any] = {}
    if not hits:
        extra["hint"] = hint or (
            "Nothing like it is in the document's text. Text is matched literally inside one paragraph, list item "
            "or table cell" + ("" if not match_case else "; match_case=false ignores capitals") + "."
        )
    return ok(
        f"{len(hits)} occurrence(s) of {text_to_find!r}",
        **describe(document),
        text_to_find=text_to_find,
        total_occurrences=len(hits),
        paragraphs_with_matches=len(matches),
        matches=matches,
        **extra,
    )
