"""Allowed values for the RL Word environment.

Constrains tool inputs to only values the RL frontend actually supports.
Any value not in these sets will be rejected with a clear error message.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Fonts — 123 Google Fonts available offline in the RL frontend
# ---------------------------------------------------------------------------

AVAILABLE_FONTS: set[str] = {
    # Serif (25)
    "Alegreya", "Bitter", "Cinzel", "Cormorant", "Cormorant Garamond",
    "Crimson Pro", "Crimson Text", "Domine", "EB Garamond", "Fraunces",
    "Gelasio", "IBM Plex Serif", "Josefin Slab", "Libre Baskerville",
    "Lora", "Merriweather", "Noto Serif", "Noto Serif JP", "Noto Serif KR",
    "Noto Serif SC", "Playfair Display", "PT Serif", "Rokkitt",
    "Source Serif 4", "Vollkorn",
    # Sans-Serif (85)
    "Albert Sans", "Archivo", "Archivo Narrow", "Arimo", "Asap",
    "Assistant", "Atkinson Hyperlegible", "Barlow", "Be Vietnam Pro",
    "Cabin", "Cairo", "Catamaran", "Comfortaa", "Commissioner", "DM Sans",
    "Dosis", "Encode Sans", "Epilogue", "Exo 2", "Figtree", "Fira Sans",
    "Fredoka", "Gantari", "Heebo", "Hind", "IBM Plex Sans",
    "Instrument Sans", "Inter", "Inter Tight", "Josefin Sans", "Jost",
    "Karla", "Kumbh Sans", "Lato", "League Spartan", "Lexend",
    "Libre Franklin", "Manrope", "Maven Pro", "Merriweather Sans",
    "Montserrat", "Mukta", "Mulish", "Noto Sans", "Noto Sans JP",
    "Noto Sans KR", "Noto Sans SC", "Noto Sans TC", "Nunito", "Nunito Sans",
    "Open Sans", "Oswald", "Outfit", "Overpass", "Oxygen",
    "Plus Jakarta Sans", "Poppins", "PT Sans", "Public Sans", "Questrial",
    "Quicksand", "Raleway", "Readex Pro", "Red Hat Display", "Red Hat Text",
    "Roboto", "Roboto Condensed", "Rubik", "Saira", "Schibsted Grotesk",
    "Sen", "Signika", "Signika Negative", "Sora", "Source Sans 3",
    "Space Grotesk", "Spline Sans", "Teko", "Titillium Web", "Ubuntu",
    "Unbounded", "Urbanist", "Varela Round", "Work Sans",
    "Yanone Kaffeesatz",
    # Monospace (9)
    "Fira Code", "IBM Plex Mono", "Inconsolata", "JetBrains Mono",
    "Overpass Mono", "Oxygen Mono", "Roboto Mono", "Source Code Pro",
    "Ubuntu Mono",
    # Display (1)
    "Orbitron",
    # Script/Handwriting (3)
    "Caveat", "Dancing Script", "Merienda",
}

# MS Word font names that have CSS fallback chains in the RL frontend.
# The frontend renders these using the fallback Google font.
MS_WORD_FONT_FALLBACKS: dict[str, str] = {
    "Aptos": "Inter",
    "Aptos Display": "Inter Tight",
    "Aptos Narrow": "Archivo Narrow",
    "Calibri": "Inter",
    "Calibri Light": "Inter",
    "Cambria": "Merriweather",
    "Candara": "Open Sans",
    "Consolas": "Inconsolata",
    "Constantia": "Merriweather",
    "Corbel": "Open Sans",
    "Century Gothic": "Montserrat",
    "Century": "Libre Baskerville",
    "Century Schoolbook": "Libre Baskerville",
    "Franklin Gothic": "Libre Franklin",
    "Franklin Gothic Book": "Libre Franklin",
    "Garamond": "EB Garamond",
    "Gill Sans MT": "Open Sans",
    "Bookman Old Style": "Vollkorn",
    "Book Antiqua": "Lora",
    "Comic Sans MS": "Caveat",
    "Angsana New": "Noto Sans",
    "Browallia New": "Noto Sans",
    "Cordia New": "Noto Sans",
    "DilleniaUPC": "Noto Sans",
    "Batang": "Noto Serif KR",
    "Dotum": "Noto Sans KR",
    "Gulim": "Noto Sans KR",
    "FangSong": "Noto Serif SC",
    "DaunPenh": "Noto Sans",
    "Gautami": "Noto Sans",
    # These have no Google fallback but the frontend declares them
    "Arial": "Arial",
    "Arial Black": "Arial Black",
    "Courier New": "Courier New",
    "Georgia": "Georgia",
    "Impact": "Impact",
    "Lucida Console": "Lucida Console",
    "Palatino Linotype": "Palatino Linotype",
    "Symbol": "Symbol",
    "Tahoma": "Tahoma",
    "Times New Roman": "Times New Roman",
    "Trebuchet MS": "Trebuchet MS",
    "Verdana": "Verdana",
    "Wingdings": "Wingdings",
}

# Combined set of all accepted font names (for fast lookup)
ALL_ACCEPTED_FONTS: set[str] = AVAILABLE_FONTS | set(MS_WORD_FONT_FALLBACKS.keys())

# Case-insensitive lookup: lowercase → canonical display name
_FONT_LOOKUP: dict[str, str] = {f.lower(): f for f in ALL_ACCEPTED_FONTS}


def validate_font_name(font_name: str) -> str:
    """Validate and normalize a font name.

    Returns the canonical font name if valid.
    Raises ValueError if the font is not available in the RL environment.
    """
    canonical = _FONT_LOOKUP.get(font_name.lower())
    if canonical is not None:
        return canonical
    raise ValueError(
        f"Font '{font_name}' is not available in the RL environment. "
        f"Use one of the {len(ALL_ACCEPTED_FONTS)} supported fonts. "
        f"Examples: Inter, Roboto, Lora, Merriweather, Open Sans, Times New Roman, Calibri."
    )


# ---------------------------------------------------------------------------
# Heading levels
# ---------------------------------------------------------------------------

ALLOWED_HEADING_LEVELS: set[int] = {1, 2, 3, 4}


def validate_heading_level(level: int) -> int:
    """Validate heading level. Returns level if valid, raises ValueError otherwise."""
    if level in ALLOWED_HEADING_LEVELS:
        return level
    raise ValueError(
        f"Heading level {level} is not supported. Allowed levels: 1, 2, 3, 4."
    )


# ---------------------------------------------------------------------------
# Paragraph styles
# ---------------------------------------------------------------------------

ALLOWED_PARAGRAPH_STYLES: set[str] = {
    "normal", "title", "subtitle", "no-spacing", "list-paragraph", "quote",
}

_STYLE_LOOKUP: dict[str, str] = {s.lower(): s for s in ALLOWED_PARAGRAPH_STYLES}
# Also accept human-friendly variations
_STYLE_LOOKUP.update({
    "no spacing": "no-spacing",
    "nospacing": "no-spacing",
    "list paragraph": "list-paragraph",
    "listparagraph": "list-paragraph",
    "heading 1": "normal",  # heading is a different block type, not a paragraph style
    "heading 2": "normal",
    "heading 3": "normal",
    "heading 4": "normal",
})


def validate_paragraph_style(style: str) -> str:
    """Validate and normalize a paragraph style name.

    Returns the canonical style name if valid.
    Raises ValueError if the style is not supported.
    """
    canonical = _STYLE_LOOKUP.get(style.lower())
    if canonical is not None:
        return canonical
    raise ValueError(
        f"Paragraph style '{style}' is not supported. "
        f"Allowed styles: {', '.join(sorted(ALLOWED_PARAGRAPH_STYLES))}."
    )


# ---------------------------------------------------------------------------
# Header styles (for insert_header_near_text)
# ---------------------------------------------------------------------------

ALLOWED_HEADER_STYLES: set[str] = {
    "Heading 1", "Heading 2", "Heading 3", "Heading 4",
}


def validate_header_style(header_style: str) -> int:
    """Validate header style and return the heading level.

    Accepts "Heading 1" through "Heading 4" (case-insensitive).
    Returns the integer level (1-4).
    Raises ValueError if invalid.
    """
    import re
    m = re.search(r'(\d+)', header_style)
    if m:
        level = int(m.group(1))
        if level in ALLOWED_HEADING_LEVELS:
            return level
    raise ValueError(
        f"Header style '{header_style}' is not supported. "
        f"Allowed styles: Heading 1, Heading 2, Heading 3, Heading 4."
    )


# ---------------------------------------------------------------------------
# List / bullet types
# ---------------------------------------------------------------------------

ALLOWED_BULLET_TYPES: set[str] = {"bullet", "number"}


def validate_bullet_type(bullet_type: str) -> str:
    """Validate bullet type. Returns type if valid, raises ValueError otherwise."""
    bt = bullet_type.lower().strip()
    # Accept common aliases
    if bt in ("numbered", "ordered", "decimal"):
        return "number"
    if bt in ("unordered", "bulleted"):
        return "bullet"
    if bt in ALLOWED_BULLET_TYPES:
        return bt
    raise ValueError(
        f"Bullet type '{bullet_type}' is not supported. Allowed types: bullet, number."
    )


# ---------------------------------------------------------------------------
# Insert position
# ---------------------------------------------------------------------------

ALLOWED_POSITIONS: set[str] = {"before", "after"}


def validate_position(position: str) -> str:
    """Validate insert position. Returns position if valid, raises ValueError otherwise."""
    p = position.lower().strip()
    if p in ALLOWED_POSITIONS:
        return p
    raise ValueError(
        f"Position '{position}' is not supported. Allowed positions: before, after."
    )


# ---------------------------------------------------------------------------
# Font size
# ---------------------------------------------------------------------------

MIN_FONT_SIZE = 1
MAX_FONT_SIZE = 400


def validate_font_size(font_size: int) -> int:
    """Validate font size is within allowed range."""
    if MIN_FONT_SIZE <= font_size <= MAX_FONT_SIZE:
        return font_size
    raise ValueError(
        f"Font size {font_size} is out of range. Allowed range: {MIN_FONT_SIZE}-{MAX_FONT_SIZE}pt."
    )


# ---------------------------------------------------------------------------
# Table styles (21 styles available in RL frontend)
# ---------------------------------------------------------------------------

ALLOWED_TABLE_STYLES: dict[str, str] = {
    # Plain tables
    "plain-table-1": "Table Grid",
    "plain-table-2": "Table Grid Light",
    "plain-table-3": "Plain Table 1",
    "plain-table-4": "Plain Table 2",
    "plain-table-5": "Plain Table 3",
    "plain-table-6": "Plain Table 4",
    "plain-table-7": "Plain Table 5",
    # Grid tables
    "grid-table-1": "Grid Table 1 Light - Accent 1",
    "grid-table-2": "Grid Table 2 - Accent 1",
    "grid-table-3": "Grid Table 3 - Accent 1",
    "grid-table-4": "Grid Table 4 - Accent 1",
    "grid-table-5": "Grid Table 5 Dark - Accent 1",
    "grid-table-6": "Grid Table 6 Colorful - Accent 1",
    "grid-table-7": "Grid Table 7 Colorful - Accent 1",
    # List tables
    "list-table-1": "List Table 1 Light - Accent 1",
    "list-table-2": "List Table 2 - Accent 1",
    "list-table-3": "List Table 3 - Accent 1",
    "list-table-4": "List Table 4 - Accent 1",
    "list-table-5": "List Table 5 Dark - Accent 1",
    "list-table-6": "List Table 6 Colorful - Accent 1",
    "list-table-7": "List Table 7 Colorful - Accent 1",
}

# Reverse lookup: display name → style ID
_TABLE_STYLE_LOOKUP: dict[str, str] = {}
for _id, _name in ALLOWED_TABLE_STYLES.items():
    _TABLE_STYLE_LOOKUP[_id.lower()] = _id
    _TABLE_STYLE_LOOKUP[_name.lower()] = _id


def validate_table_style(style: str) -> str:
    """Validate and normalize a table style.

    Accepts both style IDs (e.g. 'plain-table-1') and display names
    (e.g. 'Table Grid'). Returns the style ID.
    Raises ValueError if not supported.
    """
    canonical = _TABLE_STYLE_LOOKUP.get(style.lower())
    if canonical is not None:
        return canonical
    raise ValueError(
        f"Table style '{style}' is not supported. "
        f"Allowed styles: {', '.join(ALLOWED_TABLE_STYLES.values())}."
    )


# ---------------------------------------------------------------------------
# Page sizes
# ---------------------------------------------------------------------------

ALLOWED_PAGE_SIZES: dict[str, dict] = {
    "letter": {"name": "Letter", "width": 816, "height": 1056},
    "legal": {"name": "Legal", "width": 816, "height": 1344},
    "executive": {"name": "Executive", "width": 696, "height": 1008},
    "a4": {"name": "A4", "width": 794, "height": 1123},
    "a5": {"name": "A5", "width": 559, "height": 794},
}

_PAGE_SIZE_LOOKUP: dict[str, str] = {}
for _id, _info in ALLOWED_PAGE_SIZES.items():
    _PAGE_SIZE_LOOKUP[_id.lower()] = _id
    _PAGE_SIZE_LOOKUP[_info["name"].lower()] = _id


def validate_page_size(page_size: str) -> str:
    """Validate page size. Returns the page size ID."""
    canonical = _PAGE_SIZE_LOOKUP.get(page_size.lower())
    if canonical is not None:
        return canonical
    raise ValueError(
        f"Page size '{page_size}' is not supported. "
        f"Allowed sizes: {', '.join(info['name'] for info in ALLOWED_PAGE_SIZES.values())}."
    )
