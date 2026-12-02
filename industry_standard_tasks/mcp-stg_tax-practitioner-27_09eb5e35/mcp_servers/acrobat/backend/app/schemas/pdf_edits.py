"""Schemas for the PDF edits store.

A document's editing state is a single JSON blob keyed by stable block id.
Each block id maps to a ``BlockEditPayload`` describing the user's text
overrides. Payload version 2 adds a parallel ``imageEdits`` map keyed by
image id (``xrefHash`` from the layout response) carrying move / resize /
delete / replace operations applied to embedded images.

Wire format (v2 in flight):

    {
        "edits":      { <block_id>: <BlockEditPayload> },
        "imageEdits": { <image_id>: <ImageEditPayload> }
    }

v1 requests (no ``imageEdits`` field) and v1-stored rows hydrate cleanly
to an empty image-edits map — ``EditsResponse.imageEdits`` defaults to ``{}``.

We use a model-level ``alias_generator`` for the new EditsResponse /
EditsUpsertRequest / image-edit payloads so the on-the-wire camelCase
matches the frontend without per-field alias declarations (which confuse
mypy's pydantic plugin during direct construction). BlockEditPayload keeps
its existing per-field aliases for backwards-compatibility with stored v1
rows whose fields are persisted under the camelCase keys.
"""

from __future__ import annotations

from typing import Literal, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def _to_camel(s: str) -> str:
    parts = s.split("_")
    return parts[0] + "".join(p.capitalize() for p in parts[1:])


class _CamelBase(BaseModel):
    model_config = ConfigDict(
        alias_generator=_to_camel,
        populate_by_name=True,
    )


class BlockRunPayload(BaseModel):
    """Per-range style override carried alongside BlockEditPayload.runs.

    ``size`` is in PDF points (matches BlockEditPayload.size). All fields
    other than start/end are optional — a run only declares the properties
    it overrides; everything else inherits from the block-level style.
    """

    start: int = Field(ge=0)
    end: int = Field(ge=0)
    bold: bool | None = None
    italic: bool | None = None
    underline: bool | None = None
    size: float | None = Field(default=None, gt=0)
    color: str | None = None
    font: str | None = None
    font_family: str | None = Field(default=None, alias="fontFamily")

    model_config = {
        "populate_by_name": True,
    }

    @model_validator(mode="after")
    def _check_range(self) -> "BlockRunPayload":
        # Half-open [start, end) — an empty run carries no meaning and is
        # almost certainly a serialization bug on the client; reject early
        # so corrupted payloads don't enter the rebake pipeline.
        if self.end <= self.start:
            raise ValueError(
                f"BlockRunPayload requires end > start (got start={self.start}, end={self.end})"
            )
        return self


class BlockEditPayload(BaseModel):
    """One block's edit overrides — mirrors the frontend BlockEdit type.

    ``font_family`` is the CSS font-family chain the editor renders with;
    ``content_html`` carries the per-run emphasis markup so reopening a block
    preserves bold/italic from the source PDF or the user's last edit. Both
    are optional so older sidecars round-trip cleanly.

    ``box_norm`` holds the user-resized bounding box as normalized
    [x0, y0, x1, y1] against the page's unrotated CSS dimensions. Absent on
    un-resized blocks; when present the rebake uses it as the insert_htmlbox
    target rect instead of the original LayoutBlock.bbox.

    ``runs`` carries per-character-range style overrides (bold a word,
    change a phrase's size). The rebake reads these via the regenerated
    ``content_html`` (PdfSceneEditableBlock serializes runs into inline
    style spans on save), so the backend itself doesn't need run-aware
    layout logic.
    """

    font: str
    font_family: str | None = Field(default=None, alias="fontFamily")
    size: float
    bold: bool
    italic: bool
    underline: bool
    color: str
    align: Literal["left", "center", "right", "justify"]
    line_height: float = Field(..., alias="lineHeight")
    paragraph_spacing: float = Field(..., alias="paragraphSpacing")
    horizontal_scale: float = Field(..., alias="horizontalScale")
    tracking: float
    content: str
    content_html: str | None = Field(default=None, alias="contentHtml")
    box_norm: tuple[float, float, float, float] | None = Field(
        default=None, alias="boxNorm"
    )
    runs: list[BlockRunPayload] | None = None

    model_config = {
        "populate_by_name": True,
    }

    @field_validator("box_norm")
    @classmethod
    def _check_box_norm(
        cls, value: tuple[float, float, float, float] | None
    ) -> tuple[float, float, float, float] | None:
        if value is None:
            return value
        _validate_norm_box(value, field="boxNorm")
        return value


def _validate_norm_box(value: tuple[float, float, float, float], *, field: str) -> None:
    # Each component is a fraction of the page's unrotated CSS dimensions and
    # must therefore fall in [0.0, 1.0]. We also require x0<x1 and y0<y1 so a
    # degenerate (zero-area) rect can't slip through and crash the rebake's
    # insert_htmlbox call later.
    for i, component in enumerate(value):
        if not (0.0 <= component <= 1.0):
            raise ValueError(
                f"{field}[{i}] must be within [0.0, 1.0] (got {component})"
            )
    x0, y0, x1, y1 = value
    if x1 <= x0 or y1 <= y0:
        raise ValueError(
            f"{field} must satisfy x0<x1 and y0<y1 (got ({x0}, {y0}, {x1}, {y1}))"
        )


class ImageTransformEdit(_CamelBase):
    """Move / resize an existing embedded image."""

    kind: Literal["transform"] = "transform"
    bbox_norm: tuple[float, float, float, float]

    @field_validator("bbox_norm")
    @classmethod
    def _check_bbox_norm(
        cls, value: tuple[float, float, float, float]
    ) -> tuple[float, float, float, float]:
        _validate_norm_box(value, field="bboxNorm")
        return value


class ImageDeleteEdit(_CamelBase):
    """Erase an embedded image during PDF rebake."""

    kind: Literal["delete"] = "delete"


class ImageReplaceEdit(_CamelBase):
    """Swap an embedded image's bytes for a different uploaded file."""

    kind: Literal["replace"] = "replace"
    bbox_norm: tuple[float, float, float, float]
    replace_file_id: str

    @field_validator("bbox_norm")
    @classmethod
    def _check_bbox_norm(
        cls, value: tuple[float, float, float, float]
    ) -> tuple[float, float, float, float]:
        _validate_norm_box(value, field="bboxNorm")
        return value


# Discriminated union — Pydantic dispatches on the ``kind`` field at parse
# time so a malformed entry returns a validation error instead of silently
# accepting unknown shapes.
ImageEditPayload = Union[
    ImageTransformEdit,
    ImageDeleteEdit,
    ImageReplaceEdit,
]


class EditsResponse(_CamelBase):
    """All edits for one file, returned by GET /api/files/{id}/edits."""

    file_id: str
    version: int
    edits: dict[str, BlockEditPayload]
    image_edits: dict[str, ImageEditPayload] = {}


class EditsUpsertRequest(_CamelBase):
    """Whole-document upsert — replaces the stored payload for the file."""

    edits: dict[str, BlockEditPayload]
    image_edits: dict[str, ImageEditPayload] = {}
