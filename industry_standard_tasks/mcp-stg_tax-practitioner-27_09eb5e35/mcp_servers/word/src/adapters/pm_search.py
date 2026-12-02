"""Why a text search found nothing: the near misses a caller can act on.

Every tool that looks for text (find, replace, format, comment on a passage, insert next to
text) matches literally inside one paragraph, list item or table cell, as the editor's own
search does.  A caller who retyped the passage - straight quotes for typographic ones, a line
of ``get_document_text`` that covers a whole table row, a wording that runs over two
paragraphs, another capitalisation - gets "0 found" and cannot tell why.  :func:`why_not_found`
looks for the passage in those looser ways and says what the document really has, so the next
call can use the document's wording.  It never changes what a search matches.
"""

from __future__ import annotations

from typing import Any

from . import pm_text as T
from .pm_blocks import DocumentView, NodeRef

# characters a caller retypes differently from the document: curly quotes, dashes, hard spaces
LOOKALIKES = str.maketrans({
    "‘": "'", "’": "'", "‚": "'", "“": '"', "”": '"', "„": '"',
    "–": "-", "—": "-", "−": "-", " ": " ", " ": " ", " ": " ",
})

_MIN_WORD_CHARS = 6  # shortest passage (letters and digits) the looser comparisons are tried on


def _fold(text: str) -> tuple[str, list[int]]:
    """*text* with look-alikes made plain and whitespace runs collapsed, plus for each
    character of the result the index of the character of *text* it came from."""
    out: list[str] = []
    origin: list[int] = []
    in_space = False
    for index, char in enumerate(text.translate(LOOKALIKES)):
        if char.isspace():
            if not in_space and out:
                out.append(" ")
                origin.append(index)
            in_space = True
            continue
        in_space = False
        out.append(char)
        origin.append(index)
    while out and out[-1] == " ":
        out.pop()
        origin.pop()
    return "".join(out), origin


def _words_only(text: str) -> tuple[str, list[int]]:
    """Letters and digits of *text*, lower-cased, with the index each came from."""
    out: list[str] = []
    origin: list[int] = []
    for index, char in enumerate(text):
        if char.isalnum():
            out.append(char.lower())
            origin.append(index)
    return "".join(out), origin


def _clip(text: str, limit: int = 160) -> str:
    return text if len(text) <= limit else text[: limit - 3] + "..."


def _blocks(view: DocumentView, paragraph_index: int | None) -> list[NodeRef]:
    root = view.top_ref(paragraph_index) if paragraph_index is not None else None
    return view.textblocks(root)


def why_not_found(
    view: DocumentView,
    text: str,
    *,
    match_case: bool = True,
    whole_word: bool = False,
    paragraph_index: int | None = None,
) -> str:
    """One sentence saying how the document differs from *text*, or ``""`` when nothing close exists.

    Call it only after the exact search (with the same options) found nothing.
    """
    if not isinstance(text, str) or not text.strip():
        return ""
    # 1. the options excluded it
    if match_case:
        hits = view.find_occurrences(text, match_case=False, whole_word=whole_word, paragraph_index=paragraph_index)
        if hits:
            ref, start, end = hits[0]
            return (
                f"It occurs {len(hits)} time(s) with other capitalisation: the document has "
                f"{T.visible_text(ref.node)[start:end]!r} (block {ref.top_index})."
            )
    if whole_word:
        hits = view.find_occurrences(text, match_case=match_case, whole_word=False, paragraph_index=paragraph_index)
        if hits:
            return f"It occurs {len(hits)} time(s) only inside longer words, which whole-word matching leaves out."
    blocks = _blocks(view, paragraph_index)
    # 2. same words inside one paragraph, written with other quotes / dashes / spaces
    needle, _ = _fold(text)
    if needle:
        for ref in blocks:
            original = T.visible_text(ref.node)
            folded, origin = _fold(original)
            at = folded.find(needle)
            if at < 0:
                at = folded.lower().find(needle.lower())
            if at >= 0:
                actual = original[origin[at]:origin[at + len(needle) - 1] + 1]
                return (
                    "The document writes it with other quotes, dashes, spaces or capitals: "
                    f"{_clip(actual)!r} (block {ref.top_index}). Use that wording."
                )
    # 3. same letters and digits, other punctuation - inside one paragraph or across several
    words, _ = _words_only(text)
    if len(words) >= _MIN_WORD_CHARS:
        joined: list[str] = []
        owners: list[tuple[NodeRef, int]] = []  # per character of the joined text: its block and index there
        for ref in blocks:
            original = T.visible_text(ref.node)
            letters, origin = _words_only(original)
            joined.append(letters)
            owners.extend((ref, index) for index in origin)
        haystack = "".join(joined)
        at = haystack.find(words)
        if at >= 0:
            first_ref, first_index = owners[at]
            last_ref, last_index = owners[at + len(words) - 1]
            if first_ref.node is last_ref.node:
                actual = T.visible_text(first_ref.node)[first_index:last_index + 1]
                return (
                    "The document has the same words with other punctuation or markers: "
                    f"{_clip(actual)!r} (block {first_ref.top_index}). Use that wording."
                )
            touched: list[NodeRef] = []
            for ref, _index in owners[at:at + len(words)]:
                if not touched or touched[-1].node is not ref.node:
                    touched.append(ref)
            tops = sorted({ref.top_index for ref in touched})
            where = f"block {tops[0]}" if len(tops) == 1 else f"blocks {tops[0]}-{tops[-1]}"
            kind = "table cells or list items" if len(tops) == 1 else "paragraphs"
            first_part = T.visible_text(first_ref.node)[first_index:]
            return (
                f"The passage runs over {len(touched)} {kind} ({where}); text is matched inside one paragraph, "
                f"list item or table cell at a time. The part in the first of them is {_clip(first_part)!r}."
            )
    # 4. only the block was wrong
    if paragraph_index is not None:
        hits = view.find_occurrences(text, match_case=match_case, whole_word=whole_word)
        if hits:
            tops = sorted({ref.top_index for ref, _start, _end in hits})
            return f"It is not in block {paragraph_index}; it occurs in block(s) {', '.join(str(t) for t in tops[:10])}."
    return ""


def not_found_hint(view: DocumentView, text: Any, **options: Any) -> str:
    """:func:`why_not_found` as a suffix for an error message (leading space, or empty)."""
    try:
        hint = why_not_found(view, text, **options)
    except Exception:  # noqa: BLE001 - a hint must never turn a clear "not found" into another error
        return ""
    return f" {hint}" if hint else ""
