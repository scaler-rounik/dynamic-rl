"""Font-name handling ported from the frontend editor.

Sources: ``frontend/lib/pdf/fontDisplay.ts`` and ``frontend/lib/pdf/loadGoogleFont.ts``.
The PDF text editor stores two values per edited block: ``font`` (a display label
such as "Helvetica") and ``fontFamily`` (the CSS chain the overlay renders with).
Both are computed in the browser, so the same rules are reproduced here.
"""

from __future__ import annotations

import re

_SUBSET_PREFIX_RE = re.compile(r"^[A-Z]{6}\+")

_STYLE_SUFFIX_RE = re.compile(
    r"[-,_\s](?:UltraLightOblique|UltraLightItalic|ExtraLightOblique|ExtraLightItalic|"
    r"SemiBoldOblique|ExtraBoldOblique|UltraBoldOblique|RegularOblique|MediumOblique|"
    r"RegularItalic|SemiBoldItalic|ExtraBoldItalic|UltraBoldItalic|UltraLight|ExtraLight|"
    r"MediumItalic|BlackOblique|UltraBold|ExtraBold|LightOblique|BoldOblique|ThinOblique|"
    r"BookOblique|DemiOblique|BlackItalic|LightItalic|ThinItalic|BookItalic|DemiItalic|"
    r"BoldItalic|SemiBold|Condensed|Extended|InlineMT|Regular|Oblique|Italic|Medium|Narrow|"
    r"Heavy|Light|Black|Roman|Book|Bold|Demi|Thin|Wide|PSMT|Std|MT|PS)\Z",
    re.IGNORECASE,
)
_TRAILING_TAG_RE = re.compile(r"(?:InlineMT|PSMT|Std|MT|PS|MS)\Z")

_KEY_SUFFIX_RE = re.compile(
    r"(?:[-_,]?(?:UltraLight|ExtraLight|SemiBold|ExtraBold|Hairline|Condensed|Expanded|"
    r"Oblique|Italic|Regular|Medium|Light|Black|Roman|Bold|Thin|Pro|Std|MT|PS))+\Z",
    re.IGNORECASE,
)

# (pattern, bundled family) in the frontend's order - first match wins.
_KNOWN_MAP: list[tuple[re.Pattern[str], str]] = [
    (re.compile(p, re.IGNORECASE), family)
    for p, family in [
        (r"^(source[-_ ]?code[-_ ]?pro|sourcecodepro)", "Source Code Pro"),
        (r"^(jetbrains[-_ ]?mono|jetbrainsmono)", "JetBrains Mono"),
        (r"^(ibm[-_ ]?plex[-_ ]?mono|ibmplexmono)", "IBM Plex Mono"),
        (r"^(roboto[-_ ]?mono|robotomono)", "Roboto Mono"),
        (r"(consolas|menlo|monaco|inconsolata)", "Inconsolata"),
        (r"(courier|mono)", "Roboto Mono"),
        (r"^(times([-_ ]?new[-_ ]?roman)?|tnr|tinos|liberation[-_ ]?serif)", "Tinos"),
        (r"^(cambria|caladea|liberation[-_ ]?cambria)", "Caladea"),
        (r"^(georgia|gelasio)", "Gelasio"),
        (r"^(garamond|ebgaramond|eb[-_ ]?garamond|adobegaramond)", "EB Garamond"),
        (r"^(palatino|pt[-_ ]?serif)", "PT Serif"),
        (r"^(baskerville|libre[-_ ]?baskerville)", "Libre Baskerville"),
        (r"^(bodoni|playfair)", "Playfair Display"),
        (r"^(merriweather)", "Merriweather"),
        (r"^(lora)", "Lora"),
        (r"^(aktiv[-_ ]?grotesk|aktivgrotesk|inter)", "Inter"),
        (r"^(helvetica|arial|liberation[-_ ]?sans|nimbus[-_ ]?san[ls]?)", "Inter"),
        (r"^(calibri|carlito)", "Carlito"),
        (r"^(verdana|geneva|tahoma|dejavu[-_ ]?sans)", "Inter"),
        (r"^(roboto)(?!_?(mono|slab|condensed))", "Roboto"),
        (r"^(roboto[-_ ]?slab|robotoslab)", "Roboto Slab"),
        (r"^(roboto[-_ ]?condensed|robotocondensed)", "Roboto"),
        (r"^(open[-_ ]?sauce[-_ ]?one|opensauceone)", "Open Sans"),
        (r"^(open[-_ ]?sans|opensans)", "Open Sans"),
        (r"^(lato)", "Lato"),
        (r"^(montserrat)", "Montserrat"),
        (r"^(raleway)", "Raleway"),
        (r"^(poppins)", "Poppins"),
        (r"^(nunito|nunito[-_ ]?sans|nunitosans)", "Nunito"),
        (r"^(public[-_ ]?sans|publicsans)", "Public Sans"),
        (r"^(work[-_ ]?sans|worksans)", "Work Sans"),
        (r"^(source[-_ ]?sans([-_ ]?pro|3)?|sourcesans)", "Source Sans 3"),
        (r"^(source[-_ ]?serif([-_ ]?pro|4)?|sourceserif)", "Source Serif 4"),
        (r"^(ibm[-_ ]?plex[-_ ]?sans|ibmplexsans)", "IBM Plex Sans"),
        (r"^(ibm[-_ ]?plex[-_ ]?serif|ibmplexserif)", "IBM Plex Serif"),
        (r"^(avenir|nunito[-_ ]?sans|avenir[-_ ]?next)", "Nunito Sans"),
        (r"^(futura|jost)", "Jost"),
        (r"^(optima|spectral)", "Source Serif 4"),
        (r"^(myriad)", "Source Sans 3"),
        (r"^(gotham|montserrat)", "Montserrat"),
        (r"^(proxima[-_ ]?nova|proximanova)", "Montserrat"),
        (r"^(segoe([-_ ]?ui)?|selawik|fira[-_ ]?sans|firasans)", "Fira Sans"),
        (r"^(questrial)", "Questrial"),
        (r"^(barlow|barlow[-_ ]?condensed)", "Barlow"),
    ]
]

# Fonts offered by the Format Text panel's Font dropdown (FormatTextSection.tsx).
FONT_OPTIONS = [
    "Arial", "Arial Black", "Helvetica", "Verdana", "Tahoma", "Trebuchet MS", "Geneva",
    "Lucida Sans", "Times New Roman", "Georgia", "Palatino", "Garamond", "Cambria",
    "Courier New", "Courier", "Consolas", "Monaco", "Comic Sans MS", "Impact",
    "Brush Script MT",
]
SIZE_OPTIONS = [8, 9, 10, 11, 12, 14, 16, 18, 20, 22, 24, 26, 28, 36, 48, 72]
LINE_SPACING_OPTIONS = [1, 1.2, 1.4, 1.5, 2, 2.5, 3]
PARAGRAPH_SPACING_OPTIONS = [0, 5, 10, 15, 20, 30, 40, 50, 100]
HORIZONTAL_SCALE_OPTIONS = [80, 85, 90, 95, 100, 105, 110, 115, 120]
TRACKING_OPTIONS = [-1, -0.75, -0.5, -0.25, -0.1, 0, 0.1, 0.25, 0.5, 0.75, 1, 2]


def clean_font_display_name(raw: str | None) -> str:
    """"ABCDEF+MinionPro-Regular" -> "Minion Pro"; "" when there is no name."""
    if not raw:
        return ""
    name = _SUBSET_PREFIX_RE.sub("", raw)
    for _ in range(6):
        stripped = _TRAILING_TAG_RE.sub("", _STYLE_SUFFIX_RE.sub("", name))
        if stripped == name:
            break
        name = stripped
    name = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name)
    name = re.sub(r"[-_]+", " ", name)
    name = re.sub(r"\s+", " ", name).strip()
    return name


def _normalize_font_key(font: str) -> str:
    if not font:
        return ""
    return _KEY_SUFFIX_RE.sub("", _SUBSET_PREFIX_RE.sub("", font)).strip()


def _heuristic_fallback(raw_font: str) -> str | None:
    lower = raw_font.lower()
    if re.search(r"(mono|courier|consolas|menlo|monaco|code)", lower):
        return "Roboto Mono"
    if re.search(r"(sans|grotesk|grotesque|gothic|helv|arial|verd|tahoma|geneva|condensed)", lower):
        return "Inter"
    if re.search(r"(serif|antiqua|roman|times|book|garamond|georgia|baskerville|caslon|didot)", lower):
        return "Tinos"
    return None


def preload_font_for(raw_font: str, hint: dict[str, bool] | None = None) -> str | None:
    """The bundled substitute family the editor picks for a PDF font name."""
    key = _normalize_font_key(raw_font)
    if key:
        for pattern, family in _KNOWN_MAP:
            if pattern.search(key):
                return family
    heuristic = _heuristic_fallback(raw_font)
    if heuristic:
        return heuristic
    if hint is None:
        return None
    if hint.get("isMono"):
        return "Roboto Mono"
    if hint.get("isSerif"):
        return "Tinos"
    return "Inter"


def _escape_css_family(name: str) -> str:
    return name.replace("\\", "\\\\").replace("'", "\\'")


def build_font_family_chain(display_name: str, hint: dict[str, bool] | None = None) -> str:
    """CSS font-family chain anchored on ``display_name`` (``buildFontFamilyChain``)."""
    trimmed = display_name.strip()
    if not trimmed:
        if hint and hint.get("isMono"):
            return "'Courier New', Courier, monospace"
        if hint and hint.get("isSerif"):
            return "'Times New Roman', Times, serif"
        return "Helvetica, Arial, sans-serif"
    google = preload_font_for(trimmed, hint)
    lower = trimmed.lower()
    if hint is not None:
        generic = "monospace" if hint.get("isMono") else "serif" if hint.get("isSerif") else "sans-serif"
    elif re.search(r"(mono|courier|consolas|menlo)", lower):
        generic = "monospace"
    elif re.search(r"(serif|times|garamond|georgia|baskerville|caslon|book)", lower):
        generic = "serif"
    else:
        generic = "sans-serif"
    safe = _escape_css_family(trimmed)
    if google:
        return f"'{_escape_css_family(google)}', '{safe}', {generic}"
    return f"'{safe}', {generic}"
