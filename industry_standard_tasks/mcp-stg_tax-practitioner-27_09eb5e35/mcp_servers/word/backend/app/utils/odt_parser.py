"""ODT (OpenDocument Text) to HTML converter.

Comprehensive parser that handles:
- Tables with borders and styling
- Text formatting (bold, italic, underline, strikethrough)
- Font sizes and colors
- Paragraph alignment
- Bullet and numbered lists
- Headings
- Special Unicode characters
- Bookmarks (single-point and range)
- Comments/Annotations
"""

from __future__ import annotations

import html as html_module
import io
import re
from typing import Any

from bs4 import BeautifulSoup
from odf.namespaces import FONS, OFFICENS, STYLENS, TABLENS, TEXTNS, XLINKNS
from odf.opendocument import load


class ODTParser:
    """Parser for ODT files that converts to HTML."""

    def __init__(self, file_content: bytes):
        """Initialize parser with ODT file content."""
        self.doc = load(io.BytesIO(file_content))
        self.styles: dict[str, dict[str, Any]] = {}
        self.list_styles: dict[str, str] = {}  # style_name -> 'bullet' or 'number'
        self.bookmarks: list[dict[str, Any]] = []  # List of bookmarks found
        self.comments: list[dict[str, Any]] = []  # List of comments/annotations found
        self._comment_counter = 0  # Counter for generating unique comment IDs
        self._parse_styles()

    def _safe_get_attr(self, element: Any, attr_name: str, namespace: Any = None) -> str | None:
        """Safely get an attribute from an element without raising errors."""
        if element is None:
            return None
        try:
            # Try namespace-aware method first if namespace provided
            if namespace and hasattr(element, "getAttrNS"):
                value = element.getAttrNS(namespace, attr_name)
                if value:
                    return value
            # Try regular getAttribute
            if hasattr(element, "getAttribute"):
                return element.getAttribute(attr_name)
        except (ValueError, KeyError, AttributeError):
            pass
        return None

    def _parse_styles(self) -> None:
        """Parse all styles from the document."""
        # Parse automatic styles
        if self.doc.automaticstyles:
            for style in self.doc.automaticstyles.childNodes:
                self._parse_style(style)

        # Parse document styles
        if self.doc.styles:
            for style in self.doc.styles.childNodes:
                self._parse_style(style)

        # Parse list styles
        self._parse_list_styles()

    def _parse_style(self, style: Any) -> None:
        """Parse a single style element."""
        # Try to get style name using namespace-aware method first, then fallback
        style_name = self._safe_get_attr(style, "name", STYLENS)
        if not style_name:
            return

        style_props: dict[str, Any] = {}

        # Get parent style using namespace-aware method
        parent_style = self._safe_get_attr(style, "parent-style-name", STYLENS)
        if parent_style and parent_style in self.styles:
            style_props.update(self.styles[parent_style])

        # Parse text properties
        for child in style.childNodes:
            if hasattr(child, "qname") and "text-properties" in str(child.qname):
                self._parse_text_properties(child, style_props)
            elif hasattr(child, "qname") and "paragraph-properties" in str(child.qname):
                self._parse_paragraph_properties(child, style_props)
            elif hasattr(child, "qname") and "table-cell-properties" in str(child.qname):
                self._parse_table_cell_properties(child, style_props)

        self.styles[style_name] = style_props

    def _parse_text_properties(self, props: Any, style_props: dict[str, Any]) -> None:
        """Parse text properties from a style."""
        # Font weight (bold) - fo:font-weight
        font_weight = self._safe_get_attr(props, "font-weight", FONS)
        if font_weight == "bold":
            style_props["bold"] = True

        # Font style (italic) - fo:font-style
        font_style = self._safe_get_attr(props, "font-style", FONS)
        if font_style == "italic":
            style_props["italic"] = True

        # Underline - style:text-underline-style and style:text-underline-type
        underline_style = self._safe_get_attr(props, "text-underline-style", STYLENS)
        underline_type = self._safe_get_attr(props, "text-underline-type", STYLENS)
        if underline_style and underline_style != "none":
            style_props["underline"] = True
        if underline_type and underline_type != "none":
            style_props["underline"] = True

        # Strikethrough - style:text-line-through-style
        line_through = self._safe_get_attr(props, "text-line-through-style", STYLENS)
        if line_through and line_through != "none":
            style_props["strikethrough"] = True

        # Font size - fo:font-size
        font_size = self._safe_get_attr(props, "font-size", FONS)
        if font_size:
            style_props["font_size"] = font_size

        # Text color - fo:color
        color = self._safe_get_attr(props, "color", FONS)
        if color:
            style_props["color"] = color

        # Background color (highlight) - fo:background-color
        bg_color = self._safe_get_attr(props, "background-color", FONS)
        if bg_color and bg_color != "transparent":
            style_props["background_color"] = bg_color

        # Font family - style:font-name or fo:font-family
        font_family = self._safe_get_attr(props, "font-name", STYLENS)
        if not font_family:
            font_family = self._safe_get_attr(props, "font-family", FONS)
        if font_family:
            style_props["font_family"] = font_family

    def _parse_paragraph_properties(self, props: Any, style_props: dict[str, Any]) -> None:
        """Parse paragraph properties from a style."""
        # Text alignment - fo:text-align
        text_align = self._safe_get_attr(props, "text-align", FONS)
        if text_align:
            # Convert ODF alignment values to CSS
            align_map = {
                "start": "left",
                "end": "right",
                "center": "center",
                "justify": "justify",
                "left": "left",
                "right": "right",
            }
            style_props["text_align"] = align_map.get(text_align, text_align)

        # Margin/indent - fo:margin-left
        margin_left = self._safe_get_attr(props, "margin-left", FONS)
        if margin_left:
            style_props["margin_left"] = margin_left

        # Page break before - fo:break-before
        break_before = self._safe_get_attr(props, "break-before", FONS)
        if break_before == "page":
            style_props["break_before"] = True

        # Page break after - fo:break-after
        break_after = self._safe_get_attr(props, "break-after", FONS)
        if break_after == "page":
            style_props["break_after"] = True

    def _parse_table_cell_properties(self, props: Any, style_props: dict[str, Any]) -> None:
        """Parse table cell properties."""
        # Border - fo:border (shorthand)
        border = self._safe_get_attr(props, "border", FONS)
        if border and border != "none":
            style_props["border"] = border

        # Individual borders (LibreOffice often uses these instead of shorthand)
        border_top = self._safe_get_attr(props, "border-top", FONS)
        border_bottom = self._safe_get_attr(props, "border-bottom", FONS)
        border_left = self._safe_get_attr(props, "border-left", FONS)
        border_right = self._safe_get_attr(props, "border-right", FONS)

        # If individual borders exist and no shorthand, construct border style
        if not style_props.get("border"):
            individual_borders = [border_top, border_bottom, border_left, border_right]
            valid_borders = [b for b in individual_borders if b and b != "none"]
            if valid_borders:
                # Use the first valid border as a representative style
                style_props["border"] = valid_borders[0]
            # Store individual borders for more precise rendering if needed
            if border_top and border_top != "none":
                style_props["border_top"] = border_top
            if border_bottom and border_bottom != "none":
                style_props["border_bottom"] = border_bottom
            if border_left and border_left != "none":
                style_props["border_left"] = border_left
            if border_right and border_right != "none":
                style_props["border_right"] = border_right

        # Padding - fo:padding (shorthand)
        padding = self._safe_get_attr(props, "padding", FONS)
        if padding:
            style_props["padding"] = padding

        # Individual padding (LibreOffice style)
        padding_top = self._safe_get_attr(props, "padding-top", FONS)
        padding_bottom = self._safe_get_attr(props, "padding-bottom", FONS)
        padding_left = self._safe_get_attr(props, "padding-left", FONS)
        padding_right = self._safe_get_attr(props, "padding-right", FONS)

        if not style_props.get("padding"):
            individual_paddings = [padding_top, padding_bottom, padding_left, padding_right]
            valid_paddings = [p for p in individual_paddings if p]
            if valid_paddings:
                style_props["padding"] = valid_paddings[0]

        # Background color - fo:background-color
        bg_color = self._safe_get_attr(props, "background-color", FONS)
        if bg_color and bg_color != "transparent":
            style_props["cell_background"] = bg_color

    def _parse_list_styles(self) -> None:
        """Parse list styles to determine bullet vs numbered."""
        # Check automatic styles for list styles
        if self.doc.automaticstyles:
            for style in self.doc.automaticstyles.childNodes:
                self._check_list_style(style)

        # Check document styles
        if self.doc.styles:
            for style in self.doc.styles.childNodes:
                self._check_list_style(style)

    def _check_list_style(self, style: Any) -> None:
        """Check if a style is a list style and determine its type."""
        if not hasattr(style, "qname"):
            return

        qname_str = str(style.qname)
        if "list-style" not in qname_str:
            return

        style_name = self._safe_get_attr(style, "name", STYLENS)
        if not style_name:
            return

        # Check children for bullet or number indicators
        is_bullet = False
        is_number = False

        for child in style.childNodes:
            if hasattr(child, "qname"):
                child_qname = str(child.qname)
                if "list-level-style-bullet" in child_qname:
                    is_bullet = True
                elif "list-level-style-number" in child_qname:
                    is_number = True

        if is_bullet:
            self.list_styles[style_name] = "bullet"
        elif is_number:
            self.list_styles[style_name] = "number"

    def _get_style(self, style_name: str | None) -> dict[str, Any]:
        """Get style properties by name."""
        if not style_name:
            return {}
        return self.styles.get(style_name, {})

    def to_html(self) -> str:
        """Convert the ODT document to HTML."""
        html_parts = []
        processed_elements: set[Any] = set()

        # ODT structure: body > office:text > actual content
        # Use doc.text which gives us the text container directly
        content_root = self.doc.text if self.doc.text else self.doc.body

        # Process elements in order
        for element in content_root.childNodes:
            element_html = self._convert_element(element, processed_elements)
            if element_html:
                html_parts.append(element_html)

        # If nothing found in text, try body directly (fallback)
        if not html_parts:
            for element in self.doc.body.childNodes:
                # Skip the office:text wrapper, process its children
                if hasattr(element, "childNodes"):
                    for child in element.childNodes:
                        element_html = self._convert_element(child, processed_elements)
                        if element_html:
                            html_parts.append(element_html)

        return "\n".join(html_parts) if html_parts else "<p></p>"

    def _get_tag_name(self, element: Any) -> str:
        """Get the tag name from an element's qname."""
        if not hasattr(element, "qname"):
            return ""
        qname = element.qname
        # qname is a tuple (namespace, tagname) or a string
        if isinstance(qname, tuple):
            return qname[1].lower() if len(qname) > 1 else ""
        return str(qname).lower()

    def _convert_element(self, element: Any, processed: set[Any]) -> str | None:
        """Convert a single element to HTML."""
        if id(element) in processed:
            return None

        tag = self._get_tag_name(element)
        if not tag:
            return None

        # Paragraph
        if tag == "p":
            processed.add(id(element))
            return self._convert_paragraph(element)

        # Heading
        if tag == "h":
            processed.add(id(element))
            return self._convert_heading(element)

        # List
        if tag == "list":
            processed.add(id(element))
            return self._convert_list(element)

        # Table
        if tag == "table":
            processed.add(id(element))
            return self._convert_table(element)

        return None

    def _convert_paragraph(self, element: Any) -> str:
        """Convert a paragraph element to HTML."""
        style_name = self._safe_get_attr(element, "style-name", TEXTNS)
        style = self._get_style(style_name)

        result_parts = []

        # Check for page break before
        if style.get("break_before"):
            result_parts.append('<div data-type="page-break"></div>')

        # Get content and apply text formatting from paragraph style
        content = self._convert_inline_content(element)
        content = self._apply_text_style_to_content(content, style)

        # Check if it's actually a heading by style name
        if style_name and "Heading" in style_name:
            level_match = re.search(r"(\d)", style_name)
            level = int(level_match.group(1)) if level_match else 1
            level = min(max(level, 1), 6)
            result_parts.append(f"<h{level}>{content}</h{level}>")
        else:
            # Build style attribute for paragraph-level properties
            css_parts = []
            if style.get("text_align"):
                css_parts.append(f"text-align: {style['text_align']}")
            if style.get("margin_left"):
                css_parts.append(f"margin-left: {style['margin_left']}")

            style_attr = f' style="{"; ".join(css_parts)}"' if css_parts else ""

            result_parts.append(f"<p{style_attr}>{content}</p>")

        # Check for page break after
        if style.get("break_after"):
            result_parts.append('<div data-type="page-break"></div>')

        return "".join(result_parts)

    def _apply_text_style_to_content(self, content: str, style: dict[str, Any]) -> str:
        """Apply text formatting from a style to content."""
        if not content or not style:
            return content

        # Apply formatting tags
        if style.get("bold"):
            content = f"<strong>{content}</strong>"
        if style.get("italic"):
            content = f"<em>{content}</em>"
        if style.get("underline"):
            content = f"<u>{content}</u>"
        if style.get("strikethrough"):
            content = f"<s>{content}</s>"

        # Build inline style for text properties
        css_parts = []
        if style.get("font_size"):
            css_parts.append(f"font-size: {style['font_size']}")
        if style.get("color"):
            css_parts.append(f"color: {style['color']}")
        if style.get("background_color"):
            css_parts.append(f"background-color: {style['background_color']}")
        if style.get("font_family"):
            css_parts.append(f"font-family: {style['font_family']}")

        if css_parts:
            content = f'<span style="{"; ".join(css_parts)}">{content}</span>'

        return content

    def _convert_heading(self, element: Any) -> str:
        """Convert a heading element to HTML."""
        outline_level = self._safe_get_attr(element, "outline-level", TEXTNS) or "1"
        try:
            level = min(max(int(outline_level), 1), 6)
        except (ValueError, TypeError):
            level = 1

        content = self._convert_inline_content(element)
        return f"<h{level}>{content}</h{level}>"

    def _convert_inline_content(self, element: Any) -> str:
        """Convert inline content with formatting."""
        parts = []

        for child in element.childNodes:
            if child.nodeType == child.TEXT_NODE:
                # Preserve special Unicode characters
                text = child.data
                parts.append(self._escape_html(text))

            elif hasattr(child, "qname"):
                tag = self._get_tag_name(child)

                # Span with style
                if tag == "span":
                    parts.append(self._convert_span(child))

                # Line break
                elif tag == "line-break":
                    parts.append("<br>")

                # Tab
                elif tag == "tab":
                    parts.append("&emsp;")

                # Space
                elif tag == "s":
                    count = 1
                    c = self._safe_get_attr(child, "c", TEXTNS)
                    if c:
                        try:
                            count = int(c)
                        except ValueError:
                            pass
                    parts.append("&nbsp;" * count)

                # Soft page break - ignore in inline content, handled at block level via styles
                elif tag == "soft-page-break":
                    pass  # Soft page breaks are visual hints, not actual breaks

                # Link
                elif tag == "a":
                    parts.append(self._convert_link(child))

                # Bookmark (single point)
                elif tag == "bookmark":
                    parts.append(self._convert_bookmark(child))

                # Bookmark start (range bookmark)
                elif tag == "bookmark-start":
                    parts.append(self._convert_bookmark_start(child))

                # Bookmark end (range bookmark)
                elif tag == "bookmark-end":
                    parts.append(self._convert_bookmark_end(child))

                # Annotation (comment) - extract metadata and mark start
                elif tag == "annotation":
                    parts.append(self._convert_annotation(child))

                # Annotation end (comment range end)
                elif tag == "annotation-end":
                    parts.append(self._convert_annotation_end(child))

                # Nested content (but not annotations - those are handled above)
                elif hasattr(child, "childNodes"):
                    parts.append(self._convert_inline_content(child))

        return "".join(parts)

    def _convert_span(self, element: Any) -> str:
        """Convert a text span with formatting."""
        style_name = self._safe_get_attr(element, "style-name", TEXTNS)
        style = self._get_style(style_name)

        content = self._convert_inline_content(element)

        if not content:
            return ""

        # Apply formatting tags
        if style.get("bold"):
            content = f"<strong>{content}</strong>"
        if style.get("italic"):
            content = f"<em>{content}</em>"
        if style.get("underline"):
            content = f"<u>{content}</u>"
        if style.get("strikethrough"):
            content = f"<s>{content}</s>"

        # Build inline style
        css_parts = []
        if style.get("font_size"):
            css_parts.append(f"font-size: {style['font_size']}")
        if style.get("color"):
            css_parts.append(f"color: {style['color']}")
        if style.get("background_color"):
            css_parts.append(f"background-color: {style['background_color']}")
        if style.get("font_family"):
            css_parts.append(f"font-family: {style['font_family']}")

        if css_parts:
            content = f'<span style="{"; ".join(css_parts)}">{content}</span>'

        return content

    def _convert_link(self, element: Any) -> str:
        """Convert a hyperlink to inline link preview format."""
        href = self._safe_get_attr(element, "href", XLINKNS) or ""
        # Use plain text content for display (formatting not supported in link display)
        display_text = self._get_text_content(element) or href
        original_text = display_text  # For debug
        # First decode any HTML entities (e.g., &lt; -> <, &gt; -> >)
        display_text = html_module.unescape(display_text)
        # Use BeautifulSoup to robustly strip all HTML tags
        soup = BeautifulSoup(display_text, "html.parser")
        display_text = soup.get_text()

        # Generate inline link preview span (must be inline, not block element)
        # This will be converted to inlineLinkPreview node by HTML to TipTap converter
        return f'<span data-type="inline-link-preview" data-url="{self._escape_html(href)}" data-display-text="{self._escape_html(display_text)}"></span>'

    def _convert_bookmark(self, element: Any) -> str:
        """Convert a single-point bookmark to HTML anchor."""
        name = self._safe_get_attr(element, "name", TEXTNS) or ""
        if name:
            # Store bookmark metadata
            self.bookmarks.append({
                "name": name,
                "type": "point"
            })
            # Create HTML anchor with id
            return f'<span id="{self._escape_html(name)}" class="bookmark" data-bookmark-name="{self._escape_html(name)}"></span>'
        return ""

    def _convert_bookmark_start(self, element: Any) -> str:
        """Convert bookmark-start to HTML anchor."""
        name = self._safe_get_attr(element, "name", TEXTNS) or ""
        if name:
            # Store bookmark metadata
            self.bookmarks.append({
                "name": name,
                "type": "range_start"
            })
            # Create HTML span with id and class
            return f'<span id="{self._escape_html(name)}" class="bookmark-start" data-bookmark-name="{self._escape_html(name)}"></span>'
        return ""

    def _convert_bookmark_end(self, element: Any) -> str:
        """Convert bookmark-end to HTML marker."""
        name = self._safe_get_attr(element, "name", TEXTNS) or ""
        if name:
            # Create HTML span to mark end
            return f'<span class="bookmark-end" data-bookmark-name="{self._escape_html(name)}"></span>'
        return ""

    def _convert_annotation(self, element: Any) -> str:
        """Convert an annotation (comment) element.

        Extracts comment metadata and returns a marker span.
        The comment content is NOT rendered inline.
        """
        # Get annotation name (used for range annotations)
        annotation_name = self._safe_get_attr(element, "name", OFFICENS) or ""

        # Generate a unique comment ID
        self._comment_counter += 1
        comment_id = f"comment_{self._comment_counter}"

        # If annotation has a name, use it for matching with annotation-end
        if annotation_name:
            comment_id = annotation_name

        # Extract comment metadata from child elements
        creator = ""
        date = ""
        content_parts = []

        for child in element.childNodes:
            if hasattr(child, "qname"):
                tag = self._get_tag_name(child)

                # dc:creator - comment author
                if tag == "creator":
                    creator = self._get_text_content(child)

                # dc:date - comment date
                elif tag == "date":
                    date = self._get_text_content(child)

                # text:p - comment content paragraph
                elif tag == "p":
                    content_parts.append(self._get_text_content(child))

        # Join multi-paragraph comment content
        content = "\n".join(content_parts)

        # Store comment metadata
        self.comments.append({
            "id": comment_id,
            "author": creator,
            "date": date,
            "content": content,
            "type": "range" if annotation_name else "point"
        })

        # Return HTML marker for comment start
        return f'<span class="comment-start" data-comment-id="{self._escape_html(comment_id)}" data-comment-author="{self._escape_html(creator)}" data-comment-date="{self._escape_html(date)}"></span>'

    def _convert_annotation_end(self, element: Any) -> str:
        """Convert annotation-end to HTML marker."""
        name = self._safe_get_attr(element, "name", OFFICENS) or ""
        if name:
            return f'<span class="comment-end" data-comment-id="{self._escape_html(name)}"></span>'
        return ""

    def _get_text_content(self, element: Any) -> str:
        """Get plain text content from an element, recursively."""
        parts = []
        for child in element.childNodes:
            if child.nodeType == child.TEXT_NODE:
                parts.append(child.data)
            elif hasattr(child, "childNodes"):
                parts.append(self._get_text_content(child))
        return "".join(parts)

    def _convert_list(self, element: Any) -> str:
        """Convert a list (bullet or numbered)."""
        # Determine list type from style
        style_name = self._safe_get_attr(element, "style-name", TEXTNS)
        list_type = self.list_styles.get(style_name or "", "bullet")  # Default to bullet

        # Also check for xml:id or continue-list attributes that might indicate numbering
        continue_list = self._safe_get_attr(element, "continue-list", TEXTNS)
        if continue_list:
            list_type = "number"

        tag = "ol" if list_type == "number" else "ul"

        items = []
        for child in element.childNodes:
            tag_name = self._get_tag_name(child)
            if tag_name == "list-item":
                item_html = self._convert_list_item(child)
                if item_html:
                    items.append(item_html)

        if items:
            return f"<{tag}>{''.join(items)}</{tag}>"
        return ""

    def _convert_list_item(self, element: Any) -> str:
        """Convert a list item."""
        parts = []

        for child in element.childNodes:
            tag = self._get_tag_name(child)
            if tag == "p":
                # Get paragraph content without <p> wrapper
                content = self._convert_inline_content(child)
                parts.append(content)
            elif tag == "list":
                # Nested list
                parts.append(self._convert_list(child))

        return f"<li>{''.join(parts)}</li>" if parts else ""

    def _convert_table(self, element: Any) -> str:
        """Convert a table to HTML."""
        rows = []

        for child in element.childNodes:
            tag = self._get_tag_name(child)
            if tag == "table-row":
                row_html = self._convert_table_row(child)
                if row_html:
                    rows.append(row_html)
            elif tag == "table-header-rows":
                # Process header rows
                for header_child in child.childNodes:
                    if self._get_tag_name(header_child) == "table-row":
                        row_html = self._convert_table_row(header_child, is_header=True)
                        if row_html:
                            rows.append(row_html)

        if rows:
            return f'<table style="border-collapse: collapse; width: 100%;">{"".join(rows)}</table>'
        return ""

    def _convert_table_row(self, element: Any, is_header: bool = False) -> str:
        """Convert a table row to HTML."""
        cells = []

        for child in element.childNodes:
            tag = self._get_tag_name(child)
            if tag == "table-cell":
                cell_html = self._convert_table_cell(child, is_header)
                if cell_html:
                    cells.append(cell_html)
            elif tag == "covered-table-cell":
                # This is a cell covered by a span, skip it
                pass

        if cells:
            return f"<tr>{''.join(cells)}</tr>"
        return ""

    def _convert_table_cell(self, element: Any, is_header: bool = False) -> str:
        """Convert a table cell to HTML."""
        html_tag = "th" if is_header else "td"

        # Get style
        style_name = self._safe_get_attr(element, "style-name", TABLENS)
        style = self._get_style(style_name)

        # Get span attributes
        colspan = self._safe_get_attr(element, "number-columns-spanned", TABLENS)
        rowspan = self._safe_get_attr(element, "number-rows-spanned", TABLENS)

        attrs = []
        if colspan and colspan != "1":
            attrs.append(f'colspan="{colspan}"')
        if rowspan and rowspan != "1":
            attrs.append(f'rowspan="{rowspan}"')

        # Build cell style
        css_parts = []

        # Check for individual borders first (more precise)
        has_individual_borders = any(
            style.get(f"border_{side}") for side in ["top", "bottom", "left", "right"]
        )
        if has_individual_borders:
            if style.get("border_top"):
                css_parts.append(f"border-top: {style['border_top']}")
            if style.get("border_bottom"):
                css_parts.append(f"border-bottom: {style['border_bottom']}")
            if style.get("border_left"):
                css_parts.append(f"border-left: {style['border_left']}")
            if style.get("border_right"):
                css_parts.append(f"border-right: {style['border_right']}")
        elif style.get("border"):
            css_parts.append(f"border: {style['border']}")
        else:
            css_parts.append("border: 1px solid #ccc")  # Default border

        # Padding
        if style.get("padding"):
            css_parts.append(f"padding: {style['padding']}")
        else:
            css_parts.append("padding: 8px")  # Default padding

        # Background color
        if style.get("cell_background"):
            css_parts.append(f"background-color: {style['cell_background']}")

        attrs.append(f'style="{"; ".join(css_parts)}"')

        # Get cell content
        content_parts = []
        for child in element.childNodes:
            tag = self._get_tag_name(child)
            if tag == "p":
                content_parts.append(self._convert_inline_content(child))

        content = "<br>".join(content_parts) if content_parts else ""

        attr_str = " " + " ".join(attrs) if attrs else ""
        return f"<{html_tag}{attr_str}>{content}</{html_tag}>"

    def _escape_html(self, text: str) -> str:
        """Escape HTML special characters while preserving Unicode."""
        # Don't escape Unicode characters - they should pass through directly
        return (
            text.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
        )


def extract_odt_to_html(file_content: bytes) -> str:
    """Extract ODT file content and convert to HTML.

    Args:
        file_content: Raw bytes of the ODT file

    Returns:
        HTML string representation of the document
    """
    parser = ODTParser(file_content)
    return parser.to_html()


def extract_odt_with_metadata(file_content: bytes) -> dict[str, Any]:
    """Extract ODT file content and convert to HTML with metadata.

    Args:
        file_content: Raw bytes of the ODT file

    Returns:
        Dict containing:
            - html: HTML string representation of the document
            - bookmarks: List of bookmarks found in the document
            - comments: List of comments/annotations found in the document
    """
    parser = ODTParser(file_content)
    html = parser.to_html()
    return {
        "html": html,
        "bookmarks": parser.bookmarks,
        "comments": parser.comments
    }
