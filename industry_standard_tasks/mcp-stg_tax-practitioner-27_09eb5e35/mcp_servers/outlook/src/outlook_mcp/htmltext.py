"""Readable plain text from the HTML bodies the backend stores.

Most mail in the app is HTML built from nested ``div`` / ``table`` markup (notification
emails put their figures in two-column tables, replies carry ``blockquote`` chains). Stripping
tags alone glues table cells together ("Tax due$107.85"), so the conversion walks the markup:

* block elements end the current line; paragraphs, tables, lists and headings are set off by
  a blank line;
* the cells of a table row are joined with `` | `` on one line;
* list items start with ``- ``, quoted text (``blockquote``) is prefixed with ``> ``;
* a link whose target is a real address not already shown as its text is written
  ``text (https://...)``;
* ``style`` / ``script`` / ``head`` content is dropped.
"""

from __future__ import annotations

import re
from html.parser import HTMLParser

_SKIP = {"style", "script", "head", "title", "template"}
_BREAK = {"div", "tr", "li", "section", "article", "header", "footer", "pre", "address", "dt", "dd",
          "caption", "thead", "tbody", "tfoot", "form", "figure"}
_SPACED = {"p", "table", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "hr"}
_CELL = {"td", "th"}
_WS_RE = re.compile(r"[ \t\r\f\v\xa0]+")
_BLANKS_RE = re.compile(r"\n{3,}")
_TAG_RE = re.compile(r"<[a-zA-Z!/][^>]*>")


class _Converter(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.lines: list[str] = []
        self.buffer: list[str] = []
        self.skip = 0
        self.quote = 0
        self.pre = 0
        self.links: list[str | None] = []

    # -- output helpers

    def _flush(self, blank_after: bool = False) -> None:
        text = "".join(self.buffer)
        self.buffer = []
        if not self.pre:
            text = _WS_RE.sub(" ", text).strip()
        text = text.strip("\n")
        prefix = "> " * self.quote
        if text.strip(" |"):
            for part in text.split("\n"):
                self.lines.append((prefix + part).rstrip())
        if blank_after and self.lines and self.lines[-1].strip(" >") != "":
            self.lines.append(prefix.rstrip())

    # -- parser callbacks

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _SKIP:
            self.skip += 1
            return
        if self.skip:
            return
        if tag == "br":
            if self.pre:
                self.buffer.append("\n")
            else:
                self._flush()
        elif tag in _CELL:
            if "".join(self.buffer).strip():
                self.buffer.append(" | ")
        elif tag == "blockquote":
            self._flush(blank_after=True)
            self.quote += 1
        elif tag == "li":
            self._flush()
            self.buffer.append("- ")
        elif tag == "pre":
            self._flush(blank_after=True)
            self.pre += 1
        elif tag in _SPACED:
            self._flush(blank_after=True)
        elif tag in _BREAK:
            self._flush()
        elif tag == "a":
            href = next((value for name, value in attrs if name == "href"), None) or ""
            self.links.append(href if href.lower().startswith(("http://", "https://", "mailto:")) else None)
            self.buffer.append("\x00")  # marks where the link text starts

    def handle_endtag(self, tag: str) -> None:
        if tag in _SKIP:
            self.skip = max(0, self.skip - 1)
            return
        if self.skip:
            return
        if tag == "blockquote":
            self._flush()
            self.quote = max(0, self.quote - 1)
            self._flush(blank_after=True)
        elif tag == "pre":
            self._flush(blank_after=True)
            self.pre = max(0, self.pre - 1)
        elif tag in _SPACED:
            self._flush(blank_after=True)
        elif tag in _BREAK:
            self._flush()
        elif tag == "a" and self.links:
            href = self.links.pop()
            joined = "".join(self.buffer)
            start = joined.rfind("\x00")
            shown = joined[start + 1:] if start >= 0 else ""
            joined = joined[:start] + shown if start >= 0 else joined
            target = (href or "").removeprefix("mailto:")
            if href and target.strip() and target.strip().rstrip("/") not in shown:
                joined += f" ({href})"
            self.buffer = [joined]

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in ("br", "hr", "img", "input", "meta", "link"):
            self.handle_endtag(tag)

    def handle_data(self, data: str) -> None:
        if not self.skip:
            self.buffer.append(data)

    def result(self) -> str:
        self._flush()
        text = "\n".join(line.replace("\x00", "") for line in self.lines)
        text = re.sub(r"\n(?:>\s*\n)+(?=>)", "\n>\n", text)  # one quoted blank line at most
        return _BLANKS_RE.sub("\n\n", text).strip()


def html_to_text(markup: str | None) -> str:
    """Plain text of an HTML body; text that is not HTML is returned as it is."""
    if not markup:
        return ""
    if not _TAG_RE.search(markup):
        return markup.replace("\xa0", " ").strip()
    parser = _Converter()
    try:
        parser.feed(markup)
        parser.close()
    except Exception:  # noqa: BLE001 - malformed markup: fall back to plain tag stripping
        return _WS_RE.sub(" ", _TAG_RE.sub(" ", markup)).strip()
    return parser.result()
