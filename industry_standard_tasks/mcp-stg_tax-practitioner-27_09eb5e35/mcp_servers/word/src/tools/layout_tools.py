"""Page layout tools that mirror the Layout ribbon.

Every control of the Layout ribbon saves through ``PATCH /api/documents/{id}/settings`` with
just the fields it changes (``saveSettingsToBackend`` in ``LayoutRibbon.tsx``); the backend
merges them into ``documents.metadata.settings``.  These tools send the same partial payloads
with the same value strings.
"""

from __future__ import annotations

import logging
from typing import Any

from ..adapters import ui_catalog as ui
from ..adapters.doc_session import describe, doc_metadata, ok, resolve_document, tool_errors
from ..client.backend_api import BackendAPI

logger = logging.getLogger(__name__)

# What the editor shows when a setting was never saved for a document.
_UI_DEFAULTS: dict[str, Any] = {
    "page_size_name": "Letter",
    "page_width": '8.5"',
    "page_height": '11"',
    "margin_top": '1"',
    "margin_bottom": '1"',
    "margin_left": '1"',
    "margin_right": '1"',
    "orientation": "portrait",
    "columns": 1,
    "page_color": "#FFFFFF",
    "page_border_style": "None",
    "line_number_mode": "None",
}


async def _patch(filename: str, patch: dict[str, Any], message: str) -> str:
    async with BackendAPI() as api:
        document = await resolve_document(api, filename)
        result = await api.update_settings(document["id"], patch)
    stored = result.get("settings") or {}
    return ok(
        message,
        **describe(document),
        changed=patch,
        settings={key: value for key, value in stored.items() if value is not None},
    )


@tool_errors
async def get_document_settings(filename: str) -> str:
    async with BackendAPI() as api:
        document = await resolve_document(api, filename)
        result = await api.get_settings(document["id"])
    stored = {key: value for key, value in (result.get("settings") or {}).items() if value is not None}
    effective = dict(_UI_DEFAULTS)
    effective.update(stored)
    return ok(
        "Page layout settings",
        **describe(document),
        settings=effective,
        stored_settings=stored,
        note="'settings' shows stored values with the editor's defaults filled in; 'stored_settings' is exactly what documents.metadata.settings holds.",
    )


@tool_errors
async def set_page_margins(
    filename: str,
    preset: str | None = None,
    top: float | str | None = None,
    bottom: float | str | None = None,
    left: float | str | None = None,
    right: float | str | None = None,
) -> str:
    custom = {"top": top, "bottom": bottom, "left": left, "right": right}
    has_custom = any(value is not None for value in custom.values())
    if preset is not None and has_custom:
        raise ValueError("Pass either preset or individual margins (top/bottom/left/right), not both")
    if preset is None and not has_custom:
        raise ValueError(
            "Pass preset ('Normal', 'Narrow', 'Moderate', 'Wide', 'Office 2003 Default') or at least one of "
            "top/bottom/left/right in inches"
        )
    if preset is not None:
        chosen = ui.resolve_margin_preset(preset)
        patch = {f"margin_{side}": chosen[side] for side in ("top", "bottom", "left", "right")}
        return await _patch(filename, patch, f"Margins set to the {chosen['name']} preset")

    # Custom Margins dialog: every side is written; sides not given keep their current value.
    async with BackendAPI() as api:
        document = await resolve_document(api, filename)
        current = dict(_UI_DEFAULTS)
        current.update({k: v for k, v in (doc_metadata(document).get("settings") or {}).items() if v is not None})
        inches: dict[str, float] = {}
        for side, value in custom.items():
            source = value if value is not None else current.get(f"margin_{side}", '1"')
            number = ui.parse_inches(source, side)
            if number < 0 or number > 22:
                raise ValueError(f"{side}={ui.js_number_str(number)} is out of range; margins are 0-22 inches")
            inches[side] = number
        page_width = ui.parse_inches(current.get("page_width") or '8.5"', "page_width")
        page_height = ui.parse_inches(current.get("page_height") or '11"', "page_height")
        max_horizontal = page_width - ui.MIN_CONTENT_AREA_IN
        max_vertical = page_height - ui.MIN_CONTENT_AREA_IN
        if inches["left"] + inches["right"] > max_horizontal or inches["top"] + inches["bottom"] > max_vertical:
            raise ValueError(
                "Margins are too large for the page: left+right must be at most "
                f"{ui.js_number_str(max_horizontal)}\" and top+bottom at most {ui.js_number_str(max_vertical)}\" "
                f"(page is {current.get('page_width')} x {current.get('page_height')}, and "
                f"{ui.js_number_str(ui.MIN_CONTENT_AREA_IN)}\" of content must remain)."
            )
        patch = {f"margin_{side}": ui.inches_str(inches[side]) for side in ("top", "bottom", "left", "right")}
        result = await api.update_settings(document["id"], patch)
    stored = {k: v for k, v in (result.get("settings") or {}).items() if v is not None}
    return ok("Custom margins applied", **describe(document), changed=patch, settings=stored)


@tool_errors
async def set_page_orientation(filename: str, orientation: str) -> str:
    value = (orientation or "").strip().lower()
    if value not in ("portrait", "landscape"):
        raise ValueError(f"orientation={orientation!r} must be 'portrait' or 'landscape'")
    return await _patch(filename, {"orientation": value}, f"Orientation set to {value}")


@tool_errors
async def set_page_size(
    filename: str,
    size: str | None = None,
    width_in: float | None = None,
    height_in: float | None = None,
) -> str:
    has_custom = width_in is not None or height_in is not None
    if size is not None and str(size).strip().lower() == "custom":
        size = None
        if not has_custom:
            raise ValueError("A custom size needs width_in and height_in (inches)")
    if size is not None and has_custom:
        raise ValueError("Pass either size (a preset) or width_in + height_in (a custom size), not both")
    if size is not None:
        chosen = ui.resolve_page_size_preset(size)
        patch = {"page_size_name": chosen["name"], "page_width": chosen["width"], "page_height": chosen["height"]}
        return await _patch(filename, patch, f"Page size set to {chosen['name']}")
    if width_in is None or height_in is None:
        raise ValueError(
            "Pass size ('Letter', 'Legal', 'Executive', 'A4', 'A5') or both width_in and height_in for a custom size"
        )
    dims: dict[str, float] = {}
    for name, value in (("width_in", width_in), ("height_in", height_in)):
        number = ui.parse_inches(value, name)
        if number < ui.CUSTOM_PAGE_SIZE_MIN_IN or number > ui.CUSTOM_PAGE_SIZE_MAX_IN:
            raise ValueError(
                f"{name}={ui.js_number_str(number)} is out of range; the custom page size dialog accepts "
                f"{ui.js_number_str(ui.CUSTOM_PAGE_SIZE_MIN_IN)}-{ui.js_number_str(ui.CUSTOM_PAGE_SIZE_MAX_IN)} inches"
            )
        dims[name] = number
    patch = {
        "page_size_name": "Custom",
        "page_width": ui.inches_str(dims["width_in"]),
        "page_height": ui.inches_str(dims["height_in"]),
    }
    return await _patch(filename, patch, "Custom page size applied")


@tool_errors
async def set_page_color(filename: str, color: str) -> str:
    if ui.is_no_color(color) or (isinstance(color, str) and color.strip().lower() == "white"):
        # "No Color" in the Page Color dropdown saves white
        value = "#ffffff"
    else:
        value = ui.normalize_text_color(color, "color")
    return await _patch(filename, {"page_color": value}, f"Page color set to {value}")


@tool_errors
async def set_page_border(
    filename: str,
    placement: str | None = None,
    weight: float | str | None = None,
    line_style: str | None = None,
    color: str | None = None,
) -> str:
    if placement is None and weight is None and line_style is None and color is None:
        raise ValueError("Pass at least one of placement, weight, line_style, color")
    patch: dict[str, Any] = {}
    if placement is not None:
        key = placement.strip().lower()
        if key not in ui.PAGE_BORDER_PLACEMENTS:
            raise ValueError(
                f"placement={placement!r} is not supported. Use 'Box' (all 4 sides), 'Top', 'Bottom', 'Left', "
                "'Right' or 'None'."
            )
        patch["page_border_style"] = ui.PAGE_BORDER_PLACEMENTS[key]
        if patch["page_border_style"] != "None":
            # Clicking a placement in the Page Borders menu always saves line style 'solid' with it.
            patch["page_border_line_style"] = "solid"
    if weight is not None:
        patch["page_border_weight"] = ui.resolve_page_border_weight(weight)
    if line_style is not None:
        style = line_style.strip().lower()
        if style not in ui.PAGE_BORDER_LINE_STYLES:
            raise ValueError(
                f"line_style={line_style!r} is not offered. Page border styles: {', '.join(ui.PAGE_BORDER_LINE_STYLES)}."
            )
        # chosen in the Style sub-menu, i.e. after the placement click reset it to solid
        patch["page_border_line_style"] = style
    if color is not None:
        patch["page_border_color"] = ui.normalize_any_hex_color(color, "color")
    return await _patch(filename, patch, "Page border updated")


@tool_errors
async def set_line_numbering(filename: str, mode: str) -> str:
    key = (mode or "").strip().lower()
    if key not in ui.LINE_NUMBER_MODES:
        raise ValueError(f"mode={mode!r} is not supported. Use 'None', 'Continuous' or 'RestartEachPage'.")
    value = ui.LINE_NUMBER_MODES[key]
    return await _patch(filename, {"line_number_mode": value}, f"Line numbering set to {value}")
