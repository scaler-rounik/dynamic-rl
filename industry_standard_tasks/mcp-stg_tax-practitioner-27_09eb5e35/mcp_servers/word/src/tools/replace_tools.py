"""Find and Replace (Home > Replace, Navigation Panel).

The Navigation Panel searches every page editor with ``lib/extensions/SearchAndReplace.ts``
(literal text, case-insensitive unless "Match case", ``\\b`` word boundaries for "Find whole
words only", matches may span differently formatted text inside one paragraph) and replaces
with ``tr.insertText(replacement, from, to)``; the pages are then saved with
``PATCH /api/blocks/{id}``.  ``replace_text`` does the same.
"""

from __future__ import annotations

import logging
from typing import Any

from ..adapters.doc_session import changed_blocks, ok, open_document, save_document, tool_errors
from ..adapters.pm_search import not_found_hint
from ..client.backend_api import BackendAPI
from .content_tools import MIXED_FORMAT_NOTE, replace_matches

logger = logging.getLogger(__name__)


@tool_errors
async def replace_text(
    filename: str,
    find_text: str,
    replace_with: str,
    match_case: bool = False,
    whole_word: bool = False,
    replace_all: bool = True,
    occurrence_index: int = 0,
) -> str:
    if not isinstance(find_text, str) or find_text == "":
        raise ValueError("find_text must not be empty")
    if not isinstance(replace_with, str):
        raise ValueError("replace_with must be a string (use an empty string to delete the found text)")
    async with BackendAPI() as api:
        _document, view = await open_document(api, filename)
        matches = [m for m in view.find_occurrences(find_text, match_case=match_case, whole_word=whole_word)]
        if not matches:
            options = []
            if match_case:
                options.append("match_case=true")
            if whole_word:
                options.append("whole_word=true")
            suffix = f" with {' and '.join(options)}" if options else ""
            raise ValueError(
                f"find_text={find_text!r} was not found{suffix}. Text is matched within one paragraph at a time; "
                "use find_text_in_document to check the wording."
                + not_found_hint(view, find_text, match_case=match_case, whole_word=whole_word)
            )
        if replace_all:
            chosen = matches
        else:
            if isinstance(occurrence_index, bool) or not isinstance(occurrence_index, int) or not (0 <= occurrence_index < len(matches)):
                raise ValueError(
                    f"occurrence_index={occurrence_index!r} is out of range: the text occurs {len(matches)} time(s) "
                    f"(valid 0-{len(matches) - 1})"
                )
            chosen = [matches[occurrence_index]]
        # replaced from the end so earlier offsets in the same paragraph stay valid
        replaced, mixed = replace_matches(chosen, replace_with)
        saved = await save_document(api, view)
    extra: dict[str, Any] = {}
    if mixed:
        extra["mixed_formatting_replacements"] = mixed
        extra["note"] = MIXED_FORMAT_NOTE.format(n=mixed)
    return ok(
        f"Replaced {len(chosen)} of {len(matches)} occurrence(s) of {find_text!r} with {replace_with!r}",
        **changed_blocks(view, saved),
        replacements=len(chosen),
        occurrences_found=len(matches),
        match_case=bool(match_case),
        whole_word=bool(whole_word),
        replaced=replaced[:50],
        **extra,
    )
