"""HTML to TipTap JSON converter.

Converts HTML content to TipTap's JSONContent format for use in the editor.
"""

from __future__ import annotations

import html
import json
import re
from typing import Any

from bs4 import BeautifulSoup, NavigableString, Tag


def _strip_html_tags(text: str) -> str:
    """Strip HTML-like tags from text.

    Some ODT documents contain literal HTML tags as text (e.g., "<em>text</em>")
    or HTML-encoded tags (e.g., "&lt;em&gt;text&lt;/em&gt;") which should be
    stripped for display purposes.
    """
    if not text:
        return text
    # First decode any HTML entities (e.g., &lt; -> <, &gt; -> >)
    text = html.unescape(text)
    # Use BeautifulSoup to robustly strip all HTML tags
    soup = BeautifulSoup(text, "html.parser")
    return soup.get_text()


def html_to_tiptap(html: str) -> dict[str, Any]:
    """Convert HTML string to TipTap JSONContent format.

    Args:
        html: HTML string to convert

    Returns:
        TipTap JSONContent dictionary
    """
    if not html or not html.strip():
        return {"type": "doc", "content": [{"type": "paragraph"}]}

    soup = BeautifulSoup(html, "html.parser")

    # Find the body if it exists, otherwise use the whole soup
    body = soup.find("body")
    if body:
        root = body
    else:
        root = soup

    content = _convert_children(root)

    # Ensure we have at least one paragraph
    if not content:
        content = [{"type": "paragraph"}]

    return {"type": "doc", "content": content}


def _convert_children(element: Tag) -> list[dict[str, Any]]:
    """Convert child elements to TipTap nodes."""
    nodes = []

    for child in element.children:
        if isinstance(child, NavigableString):
            text = str(child)
            # Skip pure whitespace between block elements
            if text.strip():
                # Wrap text in a paragraph if it's at the root level
                nodes.append({"type": "paragraph", "content": [{"type": "text", "text": text}]})
        elif isinstance(child, Tag):
            node = _convert_element(child)
            if node:
                if isinstance(node, list):
                    nodes.extend(node)
                else:
                    nodes.append(node)

    return nodes


def _convert_element(element: Tag) -> dict[str, Any] | list[dict[str, Any]] | None:
    """Convert an HTML element to a TipTap node."""
    tag_name = element.name.lower()

    # Block elements
    if tag_name in ("p", "div"):
        # Check for special div types
        data_type = element.get("data-type")
        if data_type == "inline-link-preview":
            return _convert_inline_link_preview(element)
        if data_type == "page-break":
            return {"type": "pageBreak"}
        return _convert_paragraph(element)

    elif tag_name in ("h1", "h2", "h3", "h4", "h5", "h6"):
        level = int(tag_name[1])
        return _convert_heading(element, level)

    elif tag_name == "blockquote":
        return _convert_blockquote(element)

    elif tag_name == "pre":
        return _convert_code_block(element)

    elif tag_name == "ul":
        return _convert_bullet_list(element)

    elif tag_name == "ol":
        return _convert_ordered_list(element)

    elif tag_name == "li":
        return _convert_list_item(element)

    elif tag_name == "hr":
        return {"type": "horizontalRule"}

    elif tag_name == "br":
        return {"type": "hardBreak"}

    elif tag_name == "table":
        return _convert_table(element)

    elif tag_name == "img":
        return _convert_image(element)

    # Inline elements that should be wrapped in paragraph
    elif tag_name in (
        "span",
        "strong",
        "b",
        "em",
        "i",
        "u",
        "s",
        "strike",
        "code",
        "a",
        "sub",
        "sup",
    ):
        # These are inline - wrap in paragraph
        content = _convert_inline_content(element)
        if content:
            return {"type": "paragraph", "content": content}
        return None

    # Unknown element - try to convert its children
    else:
        children = _convert_children(element)
        if children:
            return children
        return None


def _convert_paragraph(element: Tag) -> dict[str, Any] | None:
    """Convert a paragraph element."""
    content = _convert_inline_content(element)

    node: dict[str, Any] = {"type": "paragraph"}

    # Check for text alignment
    style = element.get("style", "")
    if "text-align:" in style:
        align_match = re.search(r"text-align:\s*(left|center|right|justify)", style)
        if align_match:
            node["attrs"] = {"textAlign": align_match.group(1)}

    if content:
        node["content"] = content

    return node


def _convert_heading(element: Tag, level: int) -> dict[str, Any]:
    """Convert a heading element."""
    content = _convert_inline_content(element)

    node: dict[str, Any] = {"type": "heading", "attrs": {"level": level}}

    if content:
        node["content"] = content

    return node


def _convert_blockquote(element: Tag) -> dict[str, Any]:
    """Convert a blockquote element."""
    children = _convert_children(element)

    # Wrap inline content in paragraphs
    wrapped_children = []
    for child in children:
        if child.get("type") == "text":
            wrapped_children.append({"type": "paragraph", "content": [child]})
        else:
            wrapped_children.append(child)

    return {
        "type": "blockquote",
        "content": wrapped_children if wrapped_children else [{"type": "paragraph"}],
    }


def _convert_code_block(element: Tag) -> dict[str, Any]:
    """Convert a pre/code block element."""
    # Get text content, preserving whitespace
    text = element.get_text()

    node: dict[str, Any] = {"type": "codeBlock"}

    # Check for language class
    code_elem = element.find("code")
    if code_elem:
        classes = code_elem.get("class", [])
        for cls in classes:
            if cls.startswith("language-"):
                node["attrs"] = {"language": cls[9:]}
                break

    if text:
        node["content"] = [{"type": "text", "text": text}]

    return node


def _convert_bullet_list(element: Tag) -> dict[str, Any]:
    """Convert an unordered list."""
    items = []
    for child in element.children:
        if isinstance(child, Tag) and child.name.lower() == "li":
            item = _convert_list_item(child)
            if item:
                items.append(item)

    return {
        "type": "bulletList",
        "content": items if items else [{"type": "listItem", "content": [{"type": "paragraph"}]}],
    }


def _convert_ordered_list(element: Tag) -> dict[str, Any]:
    """Convert an ordered list."""
    items = []
    for child in element.children:
        if isinstance(child, Tag) and child.name.lower() == "li":
            item = _convert_list_item(child)
            if item:
                items.append(item)

    node: dict[str, Any] = {
        "type": "orderedList",
        "content": items if items else [{"type": "listItem", "content": [{"type": "paragraph"}]}],
    }

    # Check for start attribute
    start = element.get("start")
    if start:
        try:
            node["attrs"] = {"start": int(start)}
        except ValueError:
            pass

    return node


def _convert_list_item(element: Tag) -> dict[str, Any]:
    """Convert a list item."""
    # Check if it contains block elements
    has_block = any(
        isinstance(child, Tag)
        and child.name.lower() in ("p", "div", "ul", "ol", "blockquote", "pre")
        for child in element.children
    )

    if has_block:
        content = _convert_children(element)
    else:
        # Wrap inline content in a paragraph
        inline_content = _convert_inline_content(element)
        content = (
            [{"type": "paragraph", "content": inline_content}]
            if inline_content
            else [{"type": "paragraph"}]
        )

    return {"type": "listItem", "content": content}


def _convert_table(element: Tag) -> dict[str, Any]:
    """Convert a table element."""
    rows = []

    # Find all rows (in thead, tbody, or directly in table)
    for row_elem in element.find_all("tr", recursive=True):
        row = _convert_table_row(row_elem)
        if row:
            rows.append(row)

    return {
        "type": "table",
        "content": rows
        if rows
        else [
            {
                "type": "tableRow",
                "content": [{"type": "tableCell", "content": [{"type": "paragraph"}]}],
            }
        ],
    }


def _convert_table_row(element: Tag) -> dict[str, Any]:
    """Convert a table row."""
    cells = []

    for child in element.children:
        if isinstance(child, Tag):
            if child.name.lower() == "th":
                cells.append(_convert_table_cell(child, is_header=True))
            elif child.name.lower() == "td":
                cells.append(_convert_table_cell(child, is_header=False))

    return {
        "type": "tableRow",
        "content": cells if cells else [{"type": "tableCell", "content": [{"type": "paragraph"}]}],
    }


def _convert_table_cell(element: Tag, is_header: bool = False) -> dict[str, Any]:
    """Convert a table cell."""
    # Check if it contains block elements
    has_block = any(
        isinstance(child, Tag) and child.name.lower() in ("p", "div", "ul", "ol")
        for child in element.children
    )

    if has_block:
        content = _convert_children(element)
    else:
        # Wrap inline content in a paragraph
        inline_content = _convert_inline_content(element)
        content = (
            [{"type": "paragraph", "content": inline_content}]
            if inline_content
            else [{"type": "paragraph"}]
        )

    node: dict[str, Any] = {"type": "tableHeader" if is_header else "tableCell", "content": content}

    # Handle colspan/rowspan and cell styling
    attrs = {}
    colspan = element.get("colspan")
    if colspan:
        try:
            attrs["colspan"] = int(colspan)
        except ValueError:
            pass

    rowspan = element.get("rowspan")
    if rowspan:
        try:
            attrs["rowspan"] = int(rowspan)
        except ValueError:
            pass

    # Parse inline style for cell styling (background color, borders)
    style = element.get("style", "")
    if style:
        style_dict = _parse_inline_style(style)

        # Background color
        bg_color = style_dict.get("background-color")
        if bg_color:
            attrs["backgroundColor"] = bg_color  # type: ignore[assignment]

        # Border - check for individual borders first, then shorthand
        border_top = style_dict.get("border-top")
        border_bottom = style_dict.get("border-bottom")
        border_left = style_dict.get("border-left")
        border_right = style_dict.get("border-right")
        border = style_dict.get("border")

        # Store borders if present
        if border_top:
            attrs["borderTop"] = border_top  # type: ignore[assignment]
        if border_bottom:
            attrs["borderBottom"] = border_bottom  # type: ignore[assignment]
        if border_left:
            attrs["borderLeft"] = border_left  # type: ignore[assignment]
        if border_right:
            attrs["borderRight"] = border_right  # type: ignore[assignment]
        if border and not any([border_top, border_bottom, border_left, border_right]):
            # Use shorthand border if no individual borders
            attrs["border"] = border  # type: ignore[assignment]

    if attrs:
        node["attrs"] = attrs

    return node


def _parse_inline_style(style: str) -> dict[str, str]:
    """Parse an inline CSS style string into a dictionary."""
    result: dict[str, str] = {}
    if not style:
        return result

    # Split by semicolon and parse each property
    for part in style.split(";"):
        part = part.strip()
        if ":" in part:
            key, value = part.split(":", 1)
            result[key.strip().lower()] = value.strip()

    return result


def _convert_image(element: Tag) -> dict[str, Any]:
    """Convert an image element."""
    attrs: dict[str, Any] = {}

    src = element.get("src")
    if src:
        attrs["src"] = src

    alt = element.get("alt")
    if alt:
        attrs["alt"] = alt

    title = element.get("title")
    if title:
        attrs["title"] = title

    # Handle width/height
    width = element.get("width")
    if width:
        attrs["width"] = width

    height = element.get("height")
    if height:
        attrs["height"] = height

    return {"type": "image", "attrs": attrs if attrs else {"src": ""}}


def _convert_inline_link_preview(element: Tag) -> dict[str, Any]:
    """Convert an inline link preview div to TipTap inlineLinkPreview node."""
    url = element.get("data-url", "")
    display_text = element.get("data-display-text", url)
    # Strip any HTML-like tags that may be embedded as literal text
    display_text = _strip_html_tags(display_text)

    return {
        "type": "inlineLinkPreview",
        "attrs": {
            "url": url,
            "displayText": display_text
        }
    }


def _convert_inline_content(element: Tag) -> list[dict[str, Any]]:
    """Convert inline content (text and inline elements) to TipTap text nodes."""
    nodes = []

    for child in element.children:
        if isinstance(child, NavigableString):
            text = str(child)
            if text:  # Include whitespace
                nodes.append({"type": "text", "text": text})
        elif isinstance(child, Tag):
            inline_nodes = _convert_inline_element(child)
            if inline_nodes:
                nodes.extend(inline_nodes)

    return nodes


def _convert_inline_element(element: Tag) -> list[dict[str, Any]]:
    """Convert an inline element to text nodes with marks."""
    tag_name = element.name.lower()

    # Handle line break
    if tag_name == "br":
        return [{"type": "hardBreak"}]

    # Check for special span types
    if tag_name == "span":
        data_type = element.get("data-type")
        classes = element.get("class", [])
        if isinstance(classes, str):
            classes = classes.split()

        # Handle inline-link-preview
        if data_type == "inline-link-preview":
            url = element.get("data-url", "")
            display_text = element.get("data-display-text", url)
            # Strip any HTML-like tags that may be embedded as literal text
            display_text = _strip_html_tags(display_text)
            return [{
                "type": "inlineLinkPreview",
                "attrs": {
                    "url": url,
                    "displayText": display_text
                }
            }]

        # Handle bookmarks (point bookmark) - convert to text node with bookmark mark
        # TipTap's Bookmark is defined as a Mark, not a Node
        if "bookmark" in classes:
            bookmark_name = element.get("data-bookmark-name", "")
            if bookmark_name:
                return [{
                    "type": "text",
                    "text": "\u200B",  # Zero-width space as bookmark anchor
                    "marks": [{
                        "type": "bookmark",
                        "attrs": {
                            "name": bookmark_name,
                            "id": element.get("id", bookmark_name)
                        }
                    }]
                }]

        # Handle bookmark-start (range bookmark start) - convert to text node with mark
        if "bookmark-start" in classes:
            bookmark_name = element.get("data-bookmark-name", "")
            if bookmark_name:
                return [{
                    "type": "text",
                    "text": "\u200B",  # Zero-width space as range start marker
                    "marks": [{
                        "type": "bookmark",
                        "attrs": {
                            "name": bookmark_name,
                            "id": element.get("id", bookmark_name)
                        }
                    }]
                }]

        # Handle bookmark-end (range bookmark end) - just skip it
        # The bookmark mark is applied at the start, end marker not needed for TipTap
        if "bookmark-end" in classes:
            return []

    # Handle nested inline elements
    inner_nodes = _convert_inline_content(element)

    if not inner_nodes:
        return []

    # Get ALL marks to apply (not just one)
    marks = _get_marks_for_tag(element)

    if marks:
        # Apply all marks to all text nodes
        for node in inner_nodes:
            if node.get("type") == "text":
                if "marks" not in node:
                    node["marks"] = []
                node["marks"].extend(marks)

    return inner_nodes


def _get_marks_for_tag(element: Tag) -> list[dict[str, Any]]:
    """Get all TipTap marks for an HTML tag."""
    marks = []
    tag_name = element.name.lower()

    if tag_name in ("strong", "b"):
        marks.append({"type": "bold"})

    elif tag_name in ("em", "i"):
        marks.append({"type": "italic"})

    elif tag_name == "u":
        marks.append({"type": "underline"})

    elif tag_name in ("s", "strike", "del"):
        marks.append({"type": "strike"})

    elif tag_name == "code":
        marks.append({"type": "code"})

    elif tag_name == "sub":
        marks.append({"type": "subscript"})

    elif tag_name == "sup":
        marks.append({"type": "superscript"})

    elif tag_name == "a":
        href = element.get("href", "")
        mark: dict[str, Any] = {"type": "link", "attrs": {"href": href}}
        target = element.get("target")
        if target:
            mark["attrs"]["target"] = target
        marks.append(mark)

    elif tag_name == "span":
        # Check for style-based marks - can have multiple!
        style = element.get("style", "")

        if "font-weight:" in style and ("bold" in style or "700" in style):
            marks.append({"type": "bold"})

        if "font-style:" in style and "italic" in style:
            marks.append({"type": "italic"})

        if "text-decoration:" in style and "underline" in style:
            marks.append({"type": "underline"})

        if "text-decoration:" in style and "line-through" in style:
            marks.append({"type": "strike"})

        # Build textStyle attrs for color, font-size, font-family
        text_style_attrs: dict[str, Any] = {}

        # Check for color
        color_match = re.search(r"(?<!background-)color:\s*([^;]+)", style)
        if color_match:
            text_style_attrs["color"] = color_match.group(1).strip()

        # Check for font size
        font_size_match = re.search(r"font-size:\s*([^;]+)", style)
        if font_size_match:
            text_style_attrs["fontSize"] = font_size_match.group(1).strip()

        # Check for font family
        font_match = re.search(r"font-family:\s*([^;]+)", style)
        if font_match:
            text_style_attrs["fontFamily"] = font_match.group(1).strip()

        # Add textStyle mark if we have any text style attributes
        if text_style_attrs:
            marks.append({"type": "textStyle", "attrs": text_style_attrs})  # type: ignore[dict-item]

        # Check for background color (highlight) - separate mark
        bg_match = re.search(r"background-color:\s*([^;]+)", style)
        if bg_match:
            marks.append({"type": "highlight", "attrs": {"color": bg_match.group(1).strip()}})  # type: ignore[dict-item]

    return marks


def tiptap_to_json_string(html: str) -> str:
    """Convert HTML to TipTap JSON and return as string.

    Args:
        html: HTML string to convert

    Returns:
        JSON string of TipTap content
    """
    tiptap_content = html_to_tiptap(html)
    return json.dumps(tiptap_content)


class PositionTrackingConverter:
    """HTML to TipTap converter that tracks comment positions."""

    def __init__(self) -> None:
        self.position = 0  # Current position in the document
        self.comment_positions: dict[str, dict[str, Any]] = {}  # comment_id -> {start, end, selectedText}
        self.active_comments: dict[str, list[str]] = {}  # comment_id -> list of text chunks

    def convert(self, html: str) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
        """Convert HTML to TipTap and track comment positions.

        Returns:
            Tuple of (tiptap_content, comment_positions)
        """
        if not html or not html.strip():
            return {"type": "doc", "content": [{"type": "paragraph"}]}, {}

        soup = BeautifulSoup(html, "html.parser")
        body = soup.find("body")
        root = body if body else soup

        self.position = 0
        self.comment_positions = {}
        self.active_comments = {}

        content = self._convert_children(root)

        if not content:
            content = [{"type": "paragraph"}]

        return {"type": "doc", "content": content}, self.comment_positions

    def _convert_children(self, element: Tag) -> list[dict[str, Any]]:
        """Convert child elements to TipTap nodes."""
        nodes = []

        for child in element.children:
            if isinstance(child, NavigableString):
                text = str(child)
                if text.strip():
                    nodes.append({"type": "paragraph", "content": [{"type": "text", "text": text}]})
                    self.position += len(text) + 2  # +2 for paragraph boundaries
                    # Track text for active comments
                    for comment_id in self.active_comments:
                        self.active_comments[comment_id].append(text)
            elif isinstance(child, Tag):
                node = self._convert_element(child)
                if node:
                    if isinstance(node, list):
                        nodes.extend(node)
                    else:
                        nodes.append(node)

        return nodes

    def _convert_element(self, element: Tag) -> dict[str, Any] | list[dict[str, Any]] | None:
        """Convert an HTML element to a TipTap node."""
        tag_name = element.name.lower()

        if tag_name in ("p", "div"):
            data_type = element.get("data-type")
            if data_type == "inline-link-preview":
                return _convert_inline_link_preview(element)
            if data_type == "page-break":
                self.position += 1
                return {"type": "pageBreak"}
            return self._convert_paragraph(element)

        elif tag_name in ("h1", "h2", "h3", "h4", "h5", "h6"):
            level = int(tag_name[1])
            return self._convert_heading(element, level)

        elif tag_name == "blockquote":
            return self._convert_blockquote(element)

        elif tag_name == "pre":
            return self._convert_code_block(element)

        elif tag_name == "ul":
            return self._convert_bullet_list(element)

        elif tag_name == "ol":
            return self._convert_ordered_list(element)

        elif tag_name == "li":
            return self._convert_list_item(element)

        elif tag_name == "hr":
            self.position += 1
            return {"type": "horizontalRule"}

        elif tag_name == "br":
            self.position += 1
            return {"type": "hardBreak"}

        elif tag_name == "table":
            return self._convert_table(element)

        elif tag_name == "img":
            self.position += 1
            return _convert_image(element)

        elif tag_name in ("span", "strong", "b", "em", "i", "u", "s", "strike", "code", "a", "sub", "sup"):
            content = self._convert_inline_content(element)
            if content:
                return {"type": "paragraph", "content": content}
            return None

        else:
            children = self._convert_children(element)
            if children:
                return children
            return None

    def _convert_paragraph(self, element: Tag) -> dict[str, Any] | None:
        """Convert a paragraph element."""
        self.position += 1  # Opening paragraph

        content = self._convert_inline_content(element)

        self.position += 1  # Closing paragraph

        node: dict[str, Any] = {"type": "paragraph"}

        style = element.get("style", "")
        if "text-align:" in style:
            align_match = re.search(r"text-align:\s*(left|center|right|justify)", style)
            if align_match:
                node["attrs"] = {"textAlign": align_match.group(1)}

        if content:
            node["content"] = content

        return node

    def _convert_heading(self, element: Tag, level: int) -> dict[str, Any]:
        """Convert a heading element."""
        self.position += 1  # Opening heading

        content = self._convert_inline_content(element)

        self.position += 1  # Closing heading

        node: dict[str, Any] = {"type": "heading", "attrs": {"level": level}}

        if content:
            node["content"] = content

        return node

    def _convert_blockquote(self, element: Tag) -> dict[str, Any]:
        """Convert a blockquote element."""
        self.position += 1

        children = self._convert_children(element)

        wrapped_children = []
        for child in children:
            if child.get("type") == "text":
                wrapped_children.append({"type": "paragraph", "content": [child]})
            else:
                wrapped_children.append(child)

        self.position += 1

        return {
            "type": "blockquote",
            "content": wrapped_children if wrapped_children else [{"type": "paragraph"}],
        }

    def _convert_code_block(self, element: Tag) -> dict[str, Any]:
        """Convert a pre/code block element."""
        self.position += 1

        text = element.get_text()

        node: dict[str, Any] = {"type": "codeBlock"}

        code_elem = element.find("code")
        if code_elem:
            classes = code_elem.get("class", [])
            for cls in classes:
                if cls.startswith("language-"):
                    node["attrs"] = {"language": cls[9:]}
                    break

        if text:
            node["content"] = [{"type": "text", "text": text}]
            self.position += len(text)
            # Track text for active comments
            for comment_id in self.active_comments:
                self.active_comments[comment_id].append(text)

        self.position += 1

        return node

    def _convert_bullet_list(self, element: Tag) -> dict[str, Any]:
        """Convert an unordered list."""
        self.position += 1

        items = []
        for child in element.children:
            if isinstance(child, Tag) and child.name.lower() == "li":
                item = self._convert_list_item(child)
                if item:
                    items.append(item)

        self.position += 1

        return {
            "type": "bulletList",
            "content": items if items else [{"type": "listItem", "content": [{"type": "paragraph"}]}],
        }

    def _convert_ordered_list(self, element: Tag) -> dict[str, Any]:
        """Convert an ordered list."""
        self.position += 1

        items = []
        for child in element.children:
            if isinstance(child, Tag) and child.name.lower() == "li":
                item = self._convert_list_item(child)
                if item:
                    items.append(item)

        self.position += 1

        node: dict[str, Any] = {
            "type": "orderedList",
            "content": items if items else [{"type": "listItem", "content": [{"type": "paragraph"}]}],
        }

        start = element.get("start")
        if start:
            try:
                node["attrs"] = {"start": int(start)}
            except ValueError:
                pass

        return node

    def _convert_list_item(self, element: Tag) -> dict[str, Any]:
        """Convert a list item."""
        self.position += 1

        has_block = any(
            isinstance(child, Tag)
            and child.name.lower() in ("p", "div", "ul", "ol", "blockquote", "pre")
            for child in element.children
        )

        if has_block:
            content = self._convert_children(element)
        else:
            inline_content = self._convert_inline_content(element)
            content = (
                [{"type": "paragraph", "content": inline_content}]
                if inline_content
                else [{"type": "paragraph"}]
            )

        self.position += 1

        return {"type": "listItem", "content": content}

    def _convert_table(self, element: Tag) -> dict[str, Any]:
        """Convert a table element."""
        self.position += 1

        rows = []
        for row_elem in element.find_all("tr", recursive=True):
            row = self._convert_table_row(row_elem)
            if row:
                rows.append(row)

        self.position += 1

        return {
            "type": "table",
            "content": rows
            if rows
            else [
                {
                    "type": "tableRow",
                    "content": [{"type": "tableCell", "content": [{"type": "paragraph"}]}],
                }
            ],
        }

    def _convert_table_row(self, element: Tag) -> dict[str, Any]:
        """Convert a table row."""
        self.position += 1

        cells = []
        for child in element.children:
            if isinstance(child, Tag):
                if child.name.lower() == "th":
                    cells.append(self._convert_table_cell(child, is_header=True))
                elif child.name.lower() == "td":
                    cells.append(self._convert_table_cell(child, is_header=False))

        self.position += 1

        return {
            "type": "tableRow",
            "content": cells if cells else [{"type": "tableCell", "content": [{"type": "paragraph"}]}],
        }

    def _convert_table_cell(self, element: Tag, is_header: bool = False) -> dict[str, Any]:
        """Convert a table cell."""
        self.position += 1

        has_block = any(
            isinstance(child, Tag) and child.name.lower() in ("p", "div", "ul", "ol")
            for child in element.children
        )

        if has_block:
            content = self._convert_children(element)
        else:
            inline_content = self._convert_inline_content(element)
            content = (
                [{"type": "paragraph", "content": inline_content}]
                if inline_content
                else [{"type": "paragraph"}]
            )

        self.position += 1

        node: dict[str, Any] = {"type": "tableHeader" if is_header else "tableCell", "content": content}

        attrs = {}
        colspan = element.get("colspan")
        if colspan:
            try:
                attrs["colspan"] = int(colspan)
            except ValueError:
                pass

        rowspan = element.get("rowspan")
        if rowspan:
            try:
                attrs["rowspan"] = int(rowspan)
            except ValueError:
                pass

        style = element.get("style", "")
        if style:
            style_dict = _parse_inline_style(style)
            bg_color = style_dict.get("background-color")
            if bg_color:
                attrs["backgroundColor"] = bg_color  # type: ignore[assignment]

        if attrs:
            node["attrs"] = attrs

        return node

    def _convert_inline_content(self, element: Tag) -> list[dict[str, Any]]:
        """Convert inline content and track comment positions."""
        nodes = []

        for child in element.children:
            if isinstance(child, NavigableString):
                text = str(child)
                if text:
                    nodes.append({"type": "text", "text": text})
                    self.position += len(text)
                    # Track text for active comments
                    for comment_id in self.active_comments:
                        self.active_comments[comment_id].append(text)
            elif isinstance(child, Tag):
                inline_nodes = self._convert_inline_element(child)
                if inline_nodes:
                    nodes.extend(inline_nodes)

        return nodes

    def _convert_inline_element(self, element: Tag) -> list[dict[str, Any]]:
        """Convert an inline element to text nodes with marks, tracking comment positions."""
        tag_name = element.name.lower()

        if tag_name == "br":
            self.position += 1
            return [{"type": "hardBreak"}]

        if tag_name == "span":
            classes = element.get("class", [])
            if isinstance(classes, str):
                classes = classes.split()

            # Handle comment-start marker
            if "comment-start" in classes:
                comment_id = element.get("data-comment-id", "")
                if comment_id:
                    # Record the start position
                    self.comment_positions[comment_id] = {
                        "start": self.position,
                        "end": self.position,  # Will be updated by comment-end
                        "selectedText": "",
                        "author": element.get("data-comment-author", ""),
                        "date": element.get("data-comment-date", ""),
                    }
                    # Start tracking text for this comment
                    self.active_comments[comment_id] = []
                return []  # Don't render the marker itself

            # Handle comment-end marker
            if "comment-end" in classes:
                comment_id = element.get("data-comment-id", "")
                if comment_id and comment_id in self.comment_positions:
                    # Update the end position
                    self.comment_positions[comment_id]["end"] = self.position
                    # Store the collected text as selectedText
                    if comment_id in self.active_comments:
                        selected_text = "".join(self.active_comments[comment_id]).strip()
                        self.comment_positions[comment_id]["selectedText"] = selected_text
                        del self.active_comments[comment_id]
                return []  # Don't render the marker itself

            # Handle inline-link-preview
            data_type = element.get("data-type")
            if data_type == "inline-link-preview":
                url = element.get("data-url", "")
                display_text = element.get("data-display-text", url)
                # Strip any HTML-like tags that may be embedded as literal text
                display_text = _strip_html_tags(display_text)
                self.position += 1
                return [{
                    "type": "inlineLinkPreview",
                    "attrs": {"url": url, "displayText": display_text}
                }]

            # Handle bookmarks
            if "bookmark" in classes or "bookmark-start" in classes:
                bookmark_name = element.get("data-bookmark-name", "")
                if bookmark_name:
                    self.position += 1
                    return [{
                        "type": "text",
                        "text": "\u200B",
                        "marks": [{
                            "type": "bookmark",
                            "attrs": {
                                "name": bookmark_name,
                                "id": element.get("id", bookmark_name)
                            }
                        }]
                    }]

            if "bookmark-end" in classes:
                return []

        # Handle nested inline elements
        inner_nodes = self._convert_inline_content(element)

        if not inner_nodes:
            return []

        marks = _get_marks_for_tag(element)

        if marks:
            for node in inner_nodes:
                if node.get("type") == "text":
                    if "marks" not in node:
                        node["marks"] = []
                    node["marks"].extend(marks)

        return inner_nodes


def html_to_tiptap_with_comments(html: str) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """Convert HTML to TipTap JSON and extract comment positions.

    Args:
        html: HTML string to convert

    Returns:
        Tuple of (tiptap_content, comment_positions)
        comment_positions is a dict mapping comment_id to {start, end, selectedText, author, date}
    """
    converter = PositionTrackingConverter()
    return converter.convert(html)
