"""Shapes and text boxes floating over the grid."""

from __future__ import annotations

import html
import random
import re
import time
from typing import Any

from mcp.server.fastmcp import FastMCP

from excel_mcp.errors import ExcelToolError
from excel_mcp.model import SheetModel, parse_metadata
from excel_mcp.tools._common import additive, destructive

SHAPE_TYPES: tuple[str, ...] = (
    "textbox", "line", "line-arrow", "line-double-arrow", "elbow-connector", "elbow-arrow-connector",
    "elbow-double-arrow-connector", "curved-connector", "curved-arrow-connector",
    "curved-double-arrow-connector", "rectangle", "rounded-rectangle", "snip-single-corner",
    "snip-same-side-corner", "snip-diagonal-corner", "snip-and-round-single-corner",
    "round-single-corner", "round-same-side-corner", "round-diagonal-corner", "ellipse",
    "isosceles-triangle", "right-triangle", "parallelogram", "trapezoid", "diamond", "pentagon",
    "hexagon", "heptagon", "octagon", "decagon", "dodecagon", "pie", "chord", "teardrop", "frame",
    "half-frame", "l-shape", "diagonal-stripe", "cross", "plaque", "cube", "bevel", "donut",
    "no-symbol", "arc", "block-arc", "folded-corner", "smiley-face", "heart", "lightning-bolt",
    "sun", "moon", "cloud", "double-bracket", "double-brace", "left-bracket", "right-bracket",
    "left-brace", "right-brace", "right-arrow", "left-arrow", "up-arrow", "down-arrow",
    "left-right-arrow", "up-down-arrow", "quad-arrow", "chevron", "notched-right-arrow",
    "striped-right-arrow", "u-turn-arrow", "curved-right-arrow", "curved-left-arrow",
    "pentagon-arrow", "left-up-arrow", "bent-arrow", "bent-up-arrow", "curved-up-arrow",
    "curved-down-arrow", "circular-arrow", "left-right-up-arrow", "arrow-callout-right",
    "arrow-callout-down", "arrow-callout-left", "arrow-callout-up", "arrow-callout-left-right",
    "arrow-callout-up-down", "arrow-callout-quad", "equation-plus", "equation-minus",
    "equation-multiply", "equation-divide", "equation-equal", "equation-not-equal",
    "flowchart-process", "flowchart-alternate-process", "flowchart-decision", "flowchart-data",
    "flowchart-predefined-process", "flowchart-document", "flowchart-terminator",
    "flowchart-preparation", "flowchart-connector", "flowchart-stored-data", "flowchart-delay",
    "flowchart-summing-junction", "flowchart-display", "flowchart-internal-storage",
    "flowchart-multi-document", "flowchart-manual-input", "flowchart-manual-operation",
    "flowchart-off-page-connector", "flowchart-punched-card", "flowchart-punched-tape",
    "flowchart-or", "flowchart-collate", "flowchart-sort", "flowchart-extract", "flowchart-merge",
    "flowchart-magnetic-disk", "flowchart-direct-access", "flowchart-sequential-access",
    "explosion1", "explosion2", "star4", "star5", "star6", "star7", "star8", "star10", "star12",
    "star16", "star24", "star32", "up-ribbon", "down-ribbon", "curved-up-ribbon",
    "curved-down-ribbon", "wave", "double-wave", "horizontal-scroll", "vertical-scroll",
    "callout-rect", "rounded-rect-callout", "callout-oval", "callout-cloud", "callout-line-1",
    "callout-line-2", "callout-line-3", "callout-line-1-accent", "callout-line-2-accent",
    "callout-line-3-accent", "callout-line-1-border-accent", "callout-line-2-border-accent",
    "callout-line-3-border-accent", "callout-line-1-no-border", "callout-line-2-no-border",
    "callout-line-3-no-border",
)
_BASE36: str = "0123456789abcdefghijklmnopqrstuvwxyz"
_DISPLAY: dict[str, str] = {
    "textbox": "TextBox", "rectangle": "Rectangle", "rounded-rectangle": "Rounded Rectangle",
    "ellipse": "Oval", "diamond": "Diamond", "isosceles-triangle": "Isosceles Triangle",
    "right-triangle": "Right Triangle", "parallelogram": "Parallelogram", "trapezoid": "Trapezoid",
    "pentagon": "Pentagon", "hexagon": "Hexagon", "heptagon": "Heptagon", "octagon": "Octagon",
    "decagon": "Decagon", "dodecagon": "Dodecagon", "cross": "Cross", "heart": "Heart",
    "cloud": "Cloud", "sun": "Sun", "moon": "Moon", "arc": "Arc", "cube": "Cube", "donut": "Donut",
    "frame": "Frame", "plaque": "Plaque", "bevel": "Bevel",
}


def shape_display_name(shape_type: str) -> str:
    """Port of ``getShapeTypeDisplayName``."""
    if shape_type in _DISPLAY:
        return _DISPLAY[shape_type]
    if shape_type.startswith("line"):
        return "Line"
    if "connector" in shape_type:
        return "Connector"
    if "arrow" in shape_type and "callout" not in shape_type:
        return "Arrow"
    if shape_type.startswith("flowchart-"):
        return "Flowchart"
    if shape_type.startswith("star"):
        return "Star"
    if shape_type.startswith("explosion"):
        return "Explosion"
    if "callout" in shape_type:
        return "Callout"
    if "ribbon" in shape_type:
        return "Ribbon"
    if "wave" in shape_type:
        return "Wave"
    if "scroll" in shape_type:
        return "Scroll"
    if shape_type.startswith("equation-"):
        return "Equation"
    if shape_type.startswith(("snip-", "round-")):
        return "Rectangle"
    return " ".join(word[:1].upper() + word[1:] for word in shape_type.split("-"))


def text_to_html(text: str) -> str:
    """``plainTextToTextboxHtml``: escaped text with ``<br>`` line breaks."""
    return html.escape(text, quote=True).replace("\n", "<br>") if text else ""


def register(mcp: FastMCP) -> None:
    @mcp.tool(annotations=additive("Insert Shape"))
    async def insert_shape(
        sheet_id: str,
        shape_type: str,
        text: str | None = None,
        x: int = 100,
        y: int = 100,
        width: int = 150,
        height: int = 150,
    ) -> dict[str, Any]:
        """Insert a shape or text box on a sheet (Insert > Shapes).

        `shape_type` is the shape's id as used by the app, e.g. 'rectangle',
        'rounded-rectangle', 'ellipse', 'diamond', 'right-arrow', 'star5', 'heart',
        'flowchart-process', 'callout-rect', 'line', or 'textbox' for a text box (an
        unknown type is rejected with the full list). The shape is placed at pixel
        position (`x`, `y`) from the sheet's top-left corner, 150 x 150 pixels by default,
        and named like "Rectangle 3". Optional `text` is written inside the shape.
        Returns the new shape's id.
        """
        kind: str = (shape_type or "").strip().lower().replace("_", "-").replace(" ", "-")
        if kind not in SHAPE_TYPES:
            raise ExcelToolError(
                f"shape_type: '{shape_type}' is not a shape the app offers. Valid types: {', '.join(SHAPE_TYPES)}."
            )
        if width <= 0 or height <= 0 or x < 0 or y < 0:
            raise ExcelToolError("x and y must be 0 or greater, width and height greater than 0 (pixels).")
        model = await SheetModel.load(sheet_id)
        workbook = await model.workbook()
        highest: int = 0
        for sheet in workbook["sheets"]:
            for existing in parse_metadata(sheet.get("metadata_json")).get("shapes") or []:
                match = re.search(r"\s(\d+)$", str(existing.get("name", "")))
                if match:
                    highest = max(highest, int(match.group(1)))
        layers = [int(s.get("zIndex") or 1) for s in model.meta.get("shapes") or []]
        layers += [int(i.get("zIndex") or 1) for i in model.meta.get("images") or []
                   if i.get("placement") == "overCells" or not i.get("cellAnchor")]
        shape: dict[str, Any] = {
            "id": f"shape-{int(time.time() * 1000)}-{''.join(random.choice(_BASE36) for _ in range(7))}",
            "name": f"{shape_display_name(kind)} {highest + 1}",
            "type": kind,
            "position": {"x": x, "y": y, "width": width, "height": height},
            "zIndex": (max(layers) if layers else 0) + 1,
        }
        if kind == "textbox":
            shape.update({"text": "", "textHtml": "", "textFontFamily": "Aptos Narrow",
                          "textFontSize": 11, "textColor": "#323130"})
        shape["textHorizontalAlign"] = "left"
        if kind == "textbox":
            shape.update({"textVerticalAlign": "middle", "fill": "#ffffff"})
        if text:
            shape["text"], shape["textHtml"] = text, text_to_html(text)
        model.items("shapes").append(shape)
        await model.save_metadata()
        return {"sheet_id": sheet_id, "shape_id": shape["id"], "name": shape["name"], "type": kind,
                "position": shape["position"], "text": shape.get("text")}

    @mcp.tool(annotations=destructive("Set Shape Text"))
    async def set_shape_text(sheet_id: str, shape_id: str, text: str) -> dict[str, Any]:
        """Add or replace the text inside a shape or text box (double-click the shape and type).

        `shape_id` comes from insert_shape or list_sheet_objects. An empty `text` clears it.
        """
        model = await SheetModel.load(sheet_id)
        shape = model.find_item("shapes", shape_id, "shape_id", "shape")
        shape["text"], shape["textHtml"] = text or "", text_to_html(text or "")
        await model.save_metadata()
        return {"sheet_id": sheet_id, "shape_id": shape_id, "name": shape.get("name"), "text": shape["text"]}
