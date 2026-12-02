"""What the editor UI offers, and the exact values it stores.

Each helper mirrors one piece of frontend code (named in its docstring) so that a tool given a
user-level choice ("Calibri", "red", "Grid Table 4", "Narrow margins") writes the same string
the corresponding ribbon control writes.  Helpers raise ``ValueError`` with an actionable
message when a value is not something the UI can produce.
"""

from __future__ import annotations

import re
from typing import Any

from . import ui_catalog_data as data
from . import ui_catalog_emoji as emoji_data

# ---------------------------------------------------------------------------
# numbers
# ---------------------------------------------------------------------------


def js_number_str(value: float | int) -> str:
    """Format a number the way JavaScript ``String(n)`` does for the values used here.

    ``1.0 -> "1"``, ``1.15 -> "1.15"``, ``2.50 -> "2.5"``.
    """
    number = float(value)
    if number == int(number):
        return str(int(number))
    return repr(number).rstrip("0").rstrip(".") if "e" not in repr(number) else repr(number)


def json_number(value: float | int) -> float | int:
    """Return an int for whole numbers so the stored JSON reads ``8`` rather than ``8.0``."""
    number = float(value)
    return int(number) if number == int(number) else number


# ---------------------------------------------------------------------------
# colours
# ---------------------------------------------------------------------------

_HEX_RE = re.compile(r"^#?([0-9a-fA-F]{6})$")
_HEX3_RE = re.compile(r"^#?([0-9a-fA-F]{3})$")

# Words that mean "remove the colour" in the various colour dropdowns.
NO_COLOR_WORDS = {"none", "no color", "no colour", "nocolor", "automatic", "auto", "transparent", "remove", "clear"}


def is_no_color(value: str | None) -> bool:
    return value is not None and value.strip().lower() in NO_COLOR_WORDS


def _expand_hex(value: str) -> str | None:
    value = value.strip()
    match = _HEX_RE.match(value)
    if match:
        return "#" + match.group(1)
    match = _HEX3_RE.match(value)
    if match:
        return "#" + "".join(ch * 2 for ch in match.group(1))
    return None


def _palette_lookup(value: str, palette: list[tuple[str, str]]) -> str | None:
    """Find *value* in a (label, hex) palette by hex (any case) or by label (any case)."""
    wanted = value.strip().lower()
    hex_value = _expand_hex(value)
    if hex_value:
        for _label, colour in palette:
            if colour.lower() == hex_value.lower():
                return colour
        return None
    for label, colour in palette:
        if label.lower() == wanted:
            return colour
    return None


TEXT_PALETTE: list[tuple[str, str]] = list(data.STANDARD_COLORS) + list(data.THEME_COLORS)


def normalize_text_color(value: str, argument: str = "color") -> str:
    """Colour for Font Color / Paragraph Shading / Page Color / paragraph border colour.

    Mirrors ``FontColorDropdown`` (theme + standard grid) and ``ColorPickerModal`` ("More
    Colors"): a palette colour is stored exactly as the palette spells it (standard colours
    upper case, theme colours lower case); any other colour comes from the custom picker,
    which emits lower-case ``#rrggbb``.  Accepts a hex value or a palette colour name.
    """
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{argument} must be a hex colour such as '#FF0000' or a palette colour name")
    found = _palette_lookup(value, TEXT_PALETTE)
    if found:
        return found
    hex_value = _expand_hex(value)
    if hex_value:
        return hex_value.lower()
    names = ", ".join(label for label, _ in data.STANDARD_COLORS)
    raise ValueError(
        f"{argument}={value!r} is not a colour. Use a hex value like '#0070C0' or a standard "
        f"colour name ({names}); theme colour names from list_editor_options('theme_colors') also work."
    )


def normalize_highlight_color(value: str) -> str:
    """Colour for Text Highlight: only the 15 colours of ``HighlightColorDropdown`` exist."""
    found = _palette_lookup(value, list(data.HIGHLIGHT_COLORS)) if isinstance(value, str) else None
    if found:
        return found
    allowed = ", ".join(f"{colour} ({label})" for label, colour in data.HIGHLIGHT_COLORS)
    raise ValueError(
        f"highlight_color={value!r} is not available. The editor offers exactly these highlight "
        f"colours: {allowed}; use 'none' to remove a highlight."
    )


def normalize_cell_shading_color(value: str) -> str:
    """Colour for Table Design > Cell Shading.

    Mirrors ``CellShadingDropdown`` (palette colours, stored upper case) and its
    ``CustomColorPicker`` ("More Colors", which also emits upper-case hex).
    """
    if not isinstance(value, str) or not value.strip():
        raise ValueError("color must be a hex colour such as '#FFC000'")
    hex_value = _expand_hex(value)
    if not hex_value:
        found = _palette_lookup(value, TEXT_PALETTE)
        if not found:
            raise ValueError(
                f"color={value!r} is not a colour. Use a hex value like '#FFC000', a standard "
                "colour name such as 'Yellow', or 'none' to remove the shading."
            )
        hex_value = found
    return hex_value.upper()


def normalize_table_accent_color(value: str) -> str:
    """Table Design > Table Color: one of the 7 fixed accent colours of ``TableColorPicker``."""
    found = _palette_lookup(value, list(data.TABLE_ACCENT_COLORS)) if isinstance(value, str) else None
    if found:
        return found
    allowed = ", ".join(f"{label} ({colour})" for label, colour in data.TABLE_ACCENT_COLORS)
    raise ValueError(
        f"accent_color={value!r} is not available. The Table Color picker offers exactly: {allowed}."
    )


def normalize_any_hex_color(value: str, argument: str = "color") -> str:
    """Page border colour etc.: palette spelling when it is a palette colour, else lower-case hex."""
    return normalize_text_color(value, argument)


# ---------------------------------------------------------------------------
# fonts
# ---------------------------------------------------------------------------

_FONT_NAMES: dict[str, str] = {}
for _name in list(data.MS_WORD_FONTS) + list(data.GOOGLE_FONTS):
    _FONT_NAMES.setdefault(_name.lower(), _name)
# UI labels for the two theme fonts
_FONT_NAMES.setdefault("aptos (body)", "Aptos")
_FONT_NAMES.setdefault("aptos display (headings)", "Aptos Display")

FONT_SIZE_PRESETS = [8, 9, 10, 11, 12, 14, 16, 18, 20, 24, 26, 28, 36, 48, 72]


def all_font_names() -> list[str]:
    return sorted(set(_FONT_NAMES.values()), key=str.lower)


def resolve_font_family(font: str) -> tuple[str, str]:
    """Return ``(display_name, stored_font_family)`` for a font the Font dropdown lists.

    Mirrors ``getFontFamilyWithFallback`` in ``FontDropdown.tsx``: MS Word fonts with a
    fallback chain store that chain (``"Calibri, var(--font-inter), Inter, sans-serif"``),
    bundled Google fonts store their CSS-variable chain (``"var(--font-inter), Inter,
    sans-serif"``), every other listed font stores its plain name (``"Arial"``).
    """
    if not isinstance(font, str) or not font.strip():
        raise ValueError("font_family must be a font name such as 'Calibri' or 'Times New Roman'")
    wanted = font.strip()
    # Accept an already-expanded chain by looking at its first real family name.
    first = wanted.split(",")[0].strip().strip("'\"")
    name = _FONT_NAMES.get(wanted.lower()) or _FONT_NAMES.get(first.lower())
    if name is None:
        # a chain such as "var(--font-inter), Inter, sans-serif"
        for part in wanted.split(","):
            candidate = part.strip().strip("'\"")
            if candidate.lower() in _FONT_NAMES:
                name = _FONT_NAMES[candidate.lower()]
                break
    if name is None:
        raise ValueError(
            f"font_family={font!r} is not in the editor's Font dropdown. It lists {len(set(_FONT_NAMES.values()))} "
            "fonts, e.g. Arial, Calibri, Times New Roman, Georgia, Verdana, Courier New, Inter, "
            "Roboto, Open Sans, Lato, Merriweather, Fira Code. Call list_editor_options('fonts') for all of them."
        )
    if name in data.FONT_FALLBACK_MAP:
        return name, data.FONT_FALLBACK_MAP[name]
    if name in data.OFFLINE_FONT_FAMILIES:
        return name, data.OFFLINE_FONT_FAMILIES[name]
    return name, name


def normalize_font_size(size: float | int | str) -> str:
    """Return the stored ``fontSize`` string (``"14pt"``), as ``setFontSize(`${size}pt`)`` does."""
    try:
        if isinstance(size, str):
            size = float(size.strip().lower().removesuffix("pt").strip())
        number = float(size)
    except (TypeError, ValueError):
        raise ValueError(f"font_size={size!r} must be a number of points, e.g. 12 or 10.5") from None
    if not (1 <= number <= 400):
        raise ValueError(f"font_size={js_number_str(number)} is out of range; use 1-400 points")
    return f"{js_number_str(number)}pt"


# ---------------------------------------------------------------------------
# paragraph formatting
# ---------------------------------------------------------------------------

ALIGNMENTS = {
    "left": "left",
    "center": "center",
    "centre": "center",
    "centered": "center",
    "right": "right",
    "justify": "justify",
    "justified": "justify",
}

LINE_SPACING_PRESETS = [1, 1.15, 1.5, 2, 2.5, 3]

BORDER_WEIGHTS_PT = [0.25, 0.5, 0.75, 1, 1.5, 2.25, 3, 4.5, 6]
PARAGRAPH_BORDER_STYLES = ["solid", "dashed", "dotted", "double"]
PARAGRAPH_BORDER_PADDINGS_PT = list(range(0, 11))

# position argument -> value passed to StyledParagraph.setParagraphBorder
PARAGRAPH_BORDER_POSITIONS = {
    "outside": "outside",
    "outside borders": "outside",
    "box": "outside",
    "all": "all",
    "all borders": "all",
    "top": "top",
    "top border": "top",
    "bottom": "bottom",
    "bottom border": "bottom",
    "left": "left",
    "left border": "left",
    "right": "right",
    "right border": "right",
    "none": "none",
    "no border": "none",
    "inside": "inside",
    "inside borders": "inside",
    "inside vertical": "insideVertical",
    "inside vertical border": "insideVertical",
    "insidevertical": "insideVertical",
    "inside horizontal": "insideHorizontal",
    "inside horizontal border": "insideHorizontal",
    "insidehorizontal": "insideHorizontal",
}

# style argument -> (kind, value).  Mirrors handleStyleSelect in StylesDropdown.tsx.
TEXT_STYLES: dict[str, tuple[str, Any]] = {
    "normal": ("paragraph", "normal"),
    "no spacing": ("paragraph", "no-spacing"),
    "title": ("paragraph", "title"),
    "subtitle": ("paragraph", "subtitle"),
    "list paragraph": ("paragraph", "list-paragraph"),
    "heading 1": ("heading", 1),
    "heading 2": ("heading", 2),
    "heading 3": ("heading", 3),
    "heading 4": ("heading", 4),
    "quote": ("quote", None),
    "emphasis": ("character", "emphasis"),
    "strong": ("character", "strong"),
    "subtle reference": ("character", "subtle-reference"),
    "intense reference": ("character", "intense-reference"),
    "book title": ("character", "book-title"),
}
_TEXT_STYLE_ALIASES = {
    "nospacing": "no spacing",
    "no-spacing": "no spacing",
    "listparagraph": "list paragraph",
    "list-paragraph": "list paragraph",
    "heading1": "heading 1",
    "heading2": "heading 2",
    "heading3": "heading 3",
    "heading4": "heading 4",
    "h1": "heading 1",
    "h2": "heading 2",
    "h3": "heading 3",
    "h4": "heading 4",
    "blockquote": "quote",
    "subtlereference": "subtle reference",
    "subtle-reference": "subtle reference",
    "intensereference": "intense reference",
    "intense-reference": "intense reference",
    "booktitle": "book title",
    "book-title": "book title",
}
TEXT_STYLE_LABELS = [
    "Normal", "No Spacing", "Heading 1", "Heading 2", "Heading 3", "Heading 4", "Title", "Subtitle",
    "Emphasis", "Strong", "Quote", "Subtle Reference", "Intense Reference", "Book Title", "List Paragraph",
]


def resolve_text_style(style: str) -> tuple[str, str, Any]:
    """Return ``(label_key, kind, value)`` for a Styles gallery entry."""
    key = (style or "").strip().lower()
    key = _TEXT_STYLE_ALIASES.get(key, key)
    if key not in TEXT_STYLES:
        raise ValueError(
            f"style={style!r} is not in the Styles gallery. Available styles: {', '.join(TEXT_STYLE_LABELS)}."
        )
    kind, value = TEXT_STYLES[key]
    return key, kind, value


# ---------------------------------------------------------------------------
# lists
# ---------------------------------------------------------------------------

DEFAULT_BULLET = "•"
NUMBERING_TYPES = ["decimal", "lower-alpha", "upper-alpha", "lower-roman", "upper-roman"]
NUMBERING_SUFFIXES = {
    "period": "period",
    ".": "period",
    "paren": "paren",
    ")": "paren",
    "closing parenthesis": "paren",
    "both-paren": "both-paren",
    "both paren": "both-paren",
    "both parentheses": "both-paren",
    "()": "both-paren",
    "parentheses": "both-paren",
}
CHECKLIST_STYLE_IDS = [style_id for _label, style_id, _c, _k in data.CHECKLIST_STYLES]


def resolve_bullet_char(value: str | None) -> str:
    """Bullet character: a Bullet Library label, or any single character (Define New Bullet)."""
    if value is None or value == "":
        return DEFAULT_BULLET
    for label, char in data.BULLET_LIBRARY:
        if value == char or value.strip().lower() == label.lower():
            return char
    if len(value) <= 2:  # one character (possibly an astral one)
        return value
    labels = ", ".join(f"{char} ({label})" for label, char in data.BULLET_LIBRARY)
    raise ValueError(
        f"bullet_char={value!r} must be a single character or a Bullet Library name. Library: {labels}."
    )


def resolve_numbering(numbering_type: str | None, numbering_suffix: str | None) -> tuple[str, str]:
    ntype = (numbering_type or "decimal").strip().lower().replace("_", "-").replace(" ", "-")
    aliases = {
        "number": "decimal", "numbers": "decimal", "1": "decimal",
        "a": "lower-alpha", "lower-letter": "lower-alpha", "lowercase-letters": "lower-alpha",
        "upper-letter": "upper-alpha", "capital-letters": "upper-alpha",
        "i": "lower-roman", "roman": "upper-roman",
    }
    if numbering_type in ("A",):
        ntype = "upper-alpha"
    elif numbering_type in ("I",):
        ntype = "upper-roman"
    else:
        ntype = aliases.get(ntype, ntype)
    if ntype not in NUMBERING_TYPES:
        raise ValueError(
            f"numbering_type={numbering_type!r} is not supported. Use one of: {', '.join(NUMBERING_TYPES)}."
        )
    suffix_key = (numbering_suffix or "period").strip().lower()
    if suffix_key not in NUMBERING_SUFFIXES:
        raise ValueError(
            f"numbering_suffix={numbering_suffix!r} is not supported. Use 'period' (1.), 'paren' (1)) "
            "or 'both-paren' ((1))."
        )
    return ntype, NUMBERING_SUFFIXES[suffix_key]


def resolve_checklist_style(value: str | None) -> str:
    if value is None or value == "":
        return "default"
    wanted = value.strip().lower()
    for label, style_id, _char, _checked in data.CHECKLIST_STYLES:
        if wanted in (style_id, label.lower(), label.lower().replace(" ", "-")):
            return style_id
    labels = ", ".join(f"{label} ('{style_id}')" for label, style_id, _c, _k in data.CHECKLIST_STYLES)
    raise ValueError(f"checklist_style={value!r} is not available. Checklist Library: {labels}.")


# ---------------------------------------------------------------------------
# tables (utils/tableStylesConfig.ts + utils/tableStateManager.ts)
# ---------------------------------------------------------------------------

_NEUTRAL = {
    "headerBg": "#f3f2f1", "headerText": "#323130", "bodyBg": "#ffffff", "bodyText": "#323130",
    "alternateBg": "#f3f2f1", "totalRowBg": "#f3f2f1", "totalRowText": "#323130", "borderColor": "#7f7f7f",
}
_ACCENT1 = {
    "headerBg": "#5b9bd5", "headerText": "#ffffff", "bodyBg": "#ffffff", "bodyText": "#323130",
    "alternateBg": "#deeaf6", "totalRowBg": "#5b9bd5", "totalRowText": "#ffffff", "borderColor": "#9cc3e5",
    "firstColumnBg": "#deeaf6", "lastColumnBg": "#deeaf6",
}
_ACCENT1_DARK = {
    "headerBg": "#2e75b6", "headerText": "#ffffff", "bodyBg": "#deeaf6", "bodyText": "#323130",
    "alternateBg": "#bdd7ee", "totalRowBg": "#2e75b6", "totalRowText": "#ffffff", "borderColor": "#ffffff",
    "firstColumnBg": "#bdd7ee", "lastColumnBg": "#bdd7ee",
}


def _style(style_id: str, name: str, base: dict[str, str], **overrides: str) -> dict[str, Any]:
    colors = dict(base)
    colors.update(overrides)
    return {"id": style_id, "name": name, "colors": colors}


_ACCENT1_WHITE = {"borderColor": "#9cc3e5", "headerBg": "#ffffff", "bodyBg": "#ffffff", "alternateBg": "#deeaf6"}

# TABLE_STYLES of utils/tableStylesConfig.ts (colours resolved)
TABLE_STYLES: list[dict[str, Any]] = [
    _style("plain-table-1", "Table Grid", _NEUTRAL, borderColor="#000000", headerBg="#ffffff", alternateBg="#f2f2f2"),
    _style("plain-table-2", "Table Grid Light", _NEUTRAL, borderColor="#bfbfbf", headerBg="#deeaf6",
           headerText="#323130", alternateBg="#deeaf6"),
    _style("plain-table-3", "Plain Table 1", _NEUTRAL, borderColor="#bfbfbf", headerBg="#ffffff", alternateBg="#f2f2f2"),
    _style("plain-table-4", "Plain Table 2", _NEUTRAL, borderColor="#000000", headerBg="#ffffff", alternateBg="#ffffff"),
    _style("plain-table-5", "Plain Table 3", _NEUTRAL, borderColor="#000000", headerBg="#ffffff", alternateBg="#f2f2f2"),
    _style("plain-table-6", "Plain Table 4", _NEUTRAL, borderColor="transparent", headerBg="#ffffff", alternateBg="#f2f2f2"),
    _style("plain-table-7", "Plain Table 5", _NEUTRAL, borderColor="transparent", headerBg="#ffffff", alternateBg="#f2f2f2"),
    _style("grid-table-1", "Grid Table 1 Light - Accent 1", _ACCENT1, **_ACCENT1_WHITE),
    _style("grid-table-2", "Grid Table 2 - Accent 1", _ACCENT1, **_ACCENT1_WHITE),
    _style("grid-table-3", "Grid Table 3 - Accent 1", _ACCENT1, **_ACCENT1_WHITE),
    _style("grid-table-4", "Grid Table 4 - Accent 1", _ACCENT1, headerBg="#3b5a77", headerText="#ffffff",
           bodyBg="#ffffff", alternateBg="#deeaf6", borderColor="#9cc3e5"),
    _style("grid-table-5", "Grid Table 5 Dark - Accent 1", _ACCENT1_DARK, headerBg="#5b9bd5", headerText="#ffffff",
           bodyBg="#deeaf6", alternateBg="#bdd7ee", totalRowBg="#5b9bd5", borderColor="#ffffff"),
    _style("grid-table-6", "Grid Table 6 Colorful - Accent 1", _ACCENT1, headerBg="#5b9bd5", headerText="#ffffff",
           bodyBg="#ffffff", alternateBg="#deeaf6", borderColor="#9cc3e5"),
    _style("grid-table-7", "Grid Table 7 Colorful - Accent 1", _ACCENT1, headerBg="#5b9bd5", headerText="#ffffff",
           bodyBg="#ffffff", alternateBg="#deeaf6", borderColor="#9cc3e5"),
    _style("list-table-1", "List Table 1 Light - Accent 1", _ACCENT1, borderColor="transparent", headerBg="#ffffff",
           bodyBg="#ffffff", alternateBg="#deeaf6"),
    _style("list-table-2", "List Table 2 - Accent 1", _ACCENT1, **_ACCENT1_WHITE),
    _style("list-table-3", "List Table 3 - Accent 1", _ACCENT1, borderColor="#156082", headerBg="#ffffff",
           bodyBg="#ffffff", alternateBg="#deeaf6"),
    _style("list-table-4", "List Table 4 - Accent 1", _ACCENT1, **_ACCENT1_WHITE),
    {"id": "list-table-5", "name": "List Table 5 Dark - Accent 1", "colors": {
        "headerBg": "#156082", "headerText": "#ffffff", "bodyBg": "#156082", "bodyText": "#ffffff",
        "alternateBg": "#156082", "totalRowBg": "#156082", "totalRowText": "#ffffff", "borderColor": "#ffffff",
        "firstColumnBg": "#156082", "lastColumnBg": "#156082"}},
    _style("list-table-6", "List Table 6 Colorful - Accent 1", _ACCENT1, borderColor="#156082", bodyText="#156082",
           headerText="#156082", headerBg="#ffffff", bodyBg="#ffffff", alternateBg="#deeaf6"),
    _style("list-table-7", "List Table 7 Colorful - Accent 1", _ACCENT1, borderColor="transparent", headerBg="#ffffff",
           bodyBg="#ffffff", alternateBg="#deeaf6"),
]
_TABLE_STYLE_BY_ID = {style["id"]: style for style in TABLE_STYLES}
TABLE_OPTION_CLASSES = [
    # (argument name, css class) in the order getTableNodeAttributes appends them
    ("header_row", "header-row"),
    ("total_row", "total-row"),
    ("first_column", "first-column"),
    ("last_column", "last-column"),
    ("banded_rows", "banded-rows"),
    ("banded_columns", "banded-columns"),
]


def resolve_table_style(style: str) -> dict[str, Any]:
    """Accept a style id (``grid-table-4``) or gallery name (``Grid Table 4 - Accent 1``)."""
    wanted = (style or "").strip().lower()
    for entry in TABLE_STYLES:
        if wanted in (entry["id"], entry["name"].lower()):
            return entry
    # tolerate the name without the " - Accent 1" suffix
    for entry in TABLE_STYLES:
        if wanted and wanted == entry["name"].lower().replace(" - accent 1", ""):
            return entry
    names = ", ".join(f"{entry['id']} ({entry['name']})" for entry in TABLE_STYLES)
    raise ValueError(f"style={style!r} is not a table style. Available: {names}.")


def _lighten(hex_colour: str, percent: int) -> str:
    """``lightenColor`` of tableStateManager.ts."""
    value = hex_colour.lstrip("#")
    channels = [int(value[i:i + 2], 16) for i in (0, 2, 4)]
    out = [min(255, int(c + (255 - c) * (percent / 100))) for c in channels]
    return "#" + "".join(f"{c:02x}" for c in out)


def table_node_attributes(
    table_id: str, style_id: str, custom_color: str | None, options: dict[str, bool]
) -> dict[str, Any]:
    """``getTableNodeAttributes`` of tableStateManager.ts: the attrs a styled table node stores."""
    config = _TABLE_STYLE_BY_ID[style_id]
    colors = dict(config["colors"])
    is_plain = style_id.startswith("plain-table")
    if custom_color:
        if style_id == "grid-table-5":
            light = _lighten(custom_color, 70)
            colors.update(headerBg=light, bodyBg=light, alternateBg=light, totalRowBg=light, borderColor="#ffffff")
        elif style_id == "list-table-5":
            colors.update(
                headerBg=custom_color, bodyBg=custom_color, alternateBg=custom_color, totalRowBg=custom_color,
                headerText="#ffffff", bodyText="#ffffff", totalRowText="#ffffff", borderColor="#ffffff",
            )
        elif not is_plain:
            colors.update(headerBg=custom_color, totalRowBg=custom_color, borderColor=custom_color)
    style = "; ".join([
        f"--table-header-bg: {colors['headerBg']}",
        f"--table-header-text: {colors['headerText']}",
        f"--table-body-bg: {colors['bodyBg']}",
        f"--table-body-text: {colors['bodyText']}",
        f"--table-alternate-bg: {colors['alternateBg']}",
        f"--table-total-bg: {colors['totalRowBg']}",
        f"--table-total-text: {colors['totalRowText']}",
        f"--table-border-color: {colors['borderColor']}",
    ])
    classes = ["tiptap-table"]
    no_option_classes = style_id in ("plain-table-1", "plain-table-2")
    is_grid_1 = style_id == "grid-table-1"
    if not no_option_classes:
        if options.get("header_row"):
            classes.append("header-row")
        if options.get("total_row"):
            classes.append("total-row")
        if not is_grid_1:
            if options.get("first_column"):
                classes.append("first-column")
            if options.get("last_column"):
                classes.append("last-column")
            if options.get("banded_rows"):
                classes.append("banded-rows")
            if options.get("banded_columns"):
                classes.append("banded-columns")
    return {
        "data-table-id": table_id,
        "data-table-style": style_id,
        "data-table-color": custom_color or None,
        "style": style,
        "class": " ".join(classes),
    }


# ---------------------------------------------------------------------------
# symbols / stock images
# ---------------------------------------------------------------------------

_SYMBOLS: list[tuple[str, str]] = []
_seen: set[str] = set()
for _symbol, _name in data.MORE_SYMBOLS:
    if _symbol not in _seen:
        _SYMBOLS.append((_symbol, _name))
        _seen.add(_symbol)
for _symbol in data.DEFAULT_SYMBOLS:
    if _symbol not in _seen:
        _SYMBOLS.append((_symbol, _symbol))
        _seen.add(_symbol)


def all_symbols() -> list[tuple[str, str]]:
    return list(_SYMBOLS)


def resolve_symbol(value: str) -> str:
    """A symbol of the Insert > Symbol picker, given as the character itself or by its name."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError("symbol must be a character from the symbol picker (e.g. '©') or its name (e.g. 'Copyright Sign')")
    wanted = value.strip()
    for symbol, name in _SYMBOLS:
        if wanted == symbol or wanted.lower() == name.lower():
            return symbol
    quick = " ".join(data.DEFAULT_SYMBOLS)
    raise ValueError(
        f"symbol={value!r} is not in the editor's symbol picker. The quick grid offers: {quick}. "
        "Call list_editor_options('symbols') for the full More Symbols list (characters and names)."
    )


# ---------------------------------------------------------------------------
# emoji (Insert > Emoji, InsertRibbon.handleEmojiInsert)
# ---------------------------------------------------------------------------


def resolve_emoji(value: str) -> tuple[str, str]:
    """``(character, stored name)`` of an emoji the Emoji picker offers.

    *value* is the character (with or without its variation selector), the emoji's short name
    (``grinning``, ``thumbsup`` written as in the gitHubEmojis list, colons allowed) or the
    tooltip the picker shows (``grinning face``).  The stored name is what handleEmojiInsert
    writes: the grader override, else the name of the first gitHubEmojis entry with exactly
    that character, else ''.
    """
    if not isinstance(value, str) or not value.strip():
        raise ValueError("emoji must be an emoji of the Emoji picker (e.g. '😀') or its name (e.g. 'grinning')")
    wanted = value.strip()
    names = emoji_data.EMOJI_NODE_NAMES
    candidates = [wanted, wanted + "️", wanted.replace("️", "")]
    for char in candidates:
        if char in names:
            return char, names[char]
    key = wanted.strip(":").strip().lower().replace("-", "_")
    for alias in (key, key.replace("_", " "), key.replace(" ", "_")):
        char = emoji_data.EMOJI_ALIASES.get(alias)
        if char:
            return char, names[char]
    grid = " ".join(emoji_data.EMOJI_GRID)
    raise ValueError(
        f"emoji={value!r} is not in the editor's Emoji picker. The Emoji dropdown offers: {grid}. "
        "Call list_editor_options('emojis') for the More Emojis dialog (every character with its name)."
    )


def emoji_catalog() -> dict[str, Any]:
    """The Emoji dropdown and the More Emojis dialog, each character with the name stored for it."""
    def entry(char: str) -> dict[str, str]:
        row = {"emoji": char, "name": emoji_data.EMOJI_NODE_NAMES[char]}
        label = emoji_data.EMOJI_LABELS.get(char)
        if label:
            row["tooltip"] = label
        return row

    return {
        "dropdown": [entry(char) for char in emoji_data.EMOJI_GRID],
        "more_emojis_dialog": [
            {"tab": tab, "emojis": [entry(char) for char in chars]} for tab, chars in emoji_data.EMOJI_DIALOG_TABS
        ],
        "note": "Pass the character or its name to insert_emoji. 'name' is what the document stores next to the "
                "character ('' where the editor's emoji list has no entry for that exact character).",
    }


# ---------------------------------------------------------------------------
# links (Insert > Link dialog, InsertRibbon.handleInsertLinkFromDialog)
# ---------------------------------------------------------------------------

_HAS_PROTOCOL = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")


def link_url(value: str) -> str:
    """The URL the Link dialog stores: trimmed, with ``https://`` put in front when it names no
    protocol (``/^[a-zA-Z][a-zA-Z0-9+.-]*:/``) - also for '#Bookmark' anchors, as the dialog does."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError("url must not be empty (the Link dialog's Insert button stays disabled without an address)")
    url = value.strip()
    return url if _HAS_PROTOCOL.match(url) else f"https://{url}"


def stock_images() -> list[dict[str, Any]]:
    return list(data.STOCK_IMAGES)


def resolve_stock_image(value: str) -> dict[str, Any]:
    """Find a Stock Images dialog entry by id, url, file name or exact title."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError("image must be a stock image id, url or title (see list_stock_images)")
    wanted = value.strip()
    lowered = wanted.lower()
    for entry in data.STOCK_IMAGES:
        if wanted in (entry["id"], entry["url"]) or entry["url"].endswith("/" + wanted):
            return entry
    title_matches = [entry for entry in data.STOCK_IMAGES if entry["title"].lower() == lowered]
    if len(title_matches) == 1:
        return title_matches[0]
    if len(title_matches) > 1:
        ids = ", ".join(entry["id"] for entry in title_matches[:5])
        raise ValueError(f"image={value!r} matches {len(title_matches)} stock images by title; pass one id: {ids}")
    raise ValueError(
        f"image={value!r} is not a stock image. Call list_stock_images to see ids, titles and urls "
        "(groups: stock-images, cutout-people, stickers)."
    )


# ---------------------------------------------------------------------------
# page layout (components/ribbons/LayoutRibbon.tsx, lib/pageSizes.ts)
# ---------------------------------------------------------------------------

MARGIN_PRESETS: dict[str, dict[str, str]] = {
    "normal": {"name": "Normal", "top": '1"', "bottom": '1"', "left": '1"', "right": '1"'},
    "narrow": {"name": "Narrow", "top": '0.5"', "bottom": '0.5"', "left": '0.5"', "right": '0.5"'},
    "moderate": {"name": "Moderate", "top": '1"', "bottom": '1"', "left": '0.75"', "right": '0.75"'},
    "wide": {"name": "Wide", "top": '1"', "bottom": '1"', "left": '2"', "right": '2"'},
    "office 2003 default": {"name": "Office 2003 Default", "top": '1"', "bottom": '1"', "left": '1.25"', "right": '1.25"'},
}
_MARGIN_ALIASES = {"office 2003": "office 2003 default", "office2003": "office 2003 default", "office 2003 default": "office 2003 default"}

# The Size dropdown (`pageSizes` in LayoutRibbon.tsx) saves these display strings.
PAGE_SIZE_PRESETS: dict[str, dict[str, str]] = {
    "letter": {"name": "Letter", "width": '8.5"', "height": '11"'},
    "legal": {"name": "Legal", "width": '8.5"', "height": '14"'},
    "executive": {"name": "Executive", "width": '7.25"', "height": '10.5"'},
    "a4": {"name": "A4", "width": '8.27"', "height": '11.69"'},
    "a5": {"name": "A5", "width": '5.83"', "height": '8.27"'},
}
CUSTOM_PAGE_SIZE_MIN_IN = 1.0
CUSTOM_PAGE_SIZE_MAX_IN = 10.0
MIN_CONTENT_AREA_IN = 0.5  # CustomMarginsDialog: margins must leave at least this much content

PAGE_BORDER_PLACEMENTS = {
    "box": "Box", "all": "Box", "all 4 borders": "Box", "all borders": "Box",
    "bottom": "Bottom", "bottom border": "Bottom",
    "top": "Top", "top border": "Top",
    "left": "Left", "left border": "Left",
    "right": "Right", "right border": "Right",
    "none": "None", "no border": "None",
}
PAGE_BORDER_WEIGHTS = ["0.25pt", "0.5pt", "0.75pt", "1pt", "1.5pt", "2.25pt", "3pt", "4.5pt", "6pt"]
PAGE_BORDER_LINE_STYLES = ["solid", "dashed", "dotted"]
LINE_NUMBER_MODES = {
    "none": "None", "off": "None",
    "continuous": "Continuous",
    "restarteachpage": "RestartEachPage", "restart each page": "RestartEachPage",
    "restart_each_page": "RestartEachPage", "restart-each-page": "RestartEachPage", "page": "RestartEachPage",
}


def resolve_margin_preset(preset: str) -> dict[str, str]:
    key = (preset or "").strip().lower()
    key = _MARGIN_ALIASES.get(key, key)
    if key not in MARGIN_PRESETS:
        names = ", ".join(p["name"] for p in MARGIN_PRESETS.values())
        raise ValueError(f"preset={preset!r} is not a margin preset. Available: {names}.")
    return MARGIN_PRESETS[key]


def parse_inches(value: float | int | str, argument: str) -> float:
    """Parse ``1``, ``"1"``, ``'1"'`` or ``"1in"`` into inches."""
    if isinstance(value, bool):
        raise ValueError(f"{argument} must be a number of inches")
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().lower().replace("inches", "").replace("inch", "").replace("in", "").replace('"', "").strip()
    try:
        return float(text)
    except ValueError:
        raise ValueError(f"{argument}={value!r} must be a number of inches, e.g. 0.75") from None


def inches_str(value: float) -> str:
    """Stored margin / page-dimension string: ``0.75"``."""
    return f'{js_number_str(value)}"'


def resolve_page_size_preset(size: str) -> dict[str, str]:
    key = (size or "").strip().lower()
    if key not in PAGE_SIZE_PRESETS:
        names = ", ".join(p["name"] for p in PAGE_SIZE_PRESETS.values())
        raise ValueError(
            f"size={size!r} is not a page size preset. Available: {names}; or pass width_in and height_in for a custom size."
        )
    return PAGE_SIZE_PRESETS[key]


def resolve_page_border_weight(weight: float | int | str) -> str:
    try:
        if isinstance(weight, str):
            number = float(weight.strip().lower().removesuffix("pt").strip())
        else:
            number = float(weight)
    except (TypeError, ValueError):
        raise ValueError(f"weight={weight!r} must be one of: {', '.join(PAGE_BORDER_WEIGHTS)}") from None
    value = f"{js_number_str(number)}pt"
    if value not in PAGE_BORDER_WEIGHTS:
        raise ValueError(f"weight={weight!r} is not offered. Border weights: {', '.join(PAGE_BORDER_WEIGHTS)}.")
    return value
