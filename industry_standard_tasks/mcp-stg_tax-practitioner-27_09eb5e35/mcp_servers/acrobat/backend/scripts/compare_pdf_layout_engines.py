"""Compare PDF layout/scene extractors on one document.

This is intentionally a diagnostic script, not app runtime. It lets us test
the current PyMuPDF-based scene extractor against optional third-party
partitioners such as unstructured.io without making the editor depend on a
heavy ML/OCR stack.

Usage from ``backend/``:

    PYTHONPATH=. uv run python scripts/compare_pdf_layout_engines.py \
      data/seed_uploads/Experience_Certificate_Previous_Co.pdf

If ``unstructured`` is installed, add:

    --unstructured --strategy hi_res
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from app.services.pdf_layout import analyze_pdf


def _bbox_from_unstructured_coordinates(raw: Any) -> list[float] | None:
    if not isinstance(raw, dict):
        return None
    points = raw.get("points")
    if not points:
        return None
    try:
        xs = [float(p[0]) for p in points]
        ys = [float(p[1]) for p in points]
    except (TypeError, ValueError, IndexError):
        return None
    return [min(xs), min(ys), max(xs), max(ys)]


def _pymupdf_summary(pdf_path: Path) -> dict[str, Any]:
    layout = analyze_pdf(pdf_path, "compare")
    pages: list[dict[str, Any]] = []
    for page in layout.pages:
        blocks = []
        for block in page.blocks:
            text = "".join(span.text for span in block.spans)
            dominant = max(block.spans, key=lambda s: len(s.text), default=None)
            blocks.append(
                {
                    "id": block.id,
                    "role": block.role,
                    "bbox": [round(v, 2) for v in block.bbox],
                    "text": text,
                    "font": dominant.font if dominant else "",
                    "size": round(dominant.size, 2) if dominant else 0,
                    "span_count": len(block.spans),
                    "char_count": sum(len(span.chars) for span in block.spans),
                }
            )
        pages.append(
            {
                "page": page.page,
                "width": page.width,
                "height": page.height,
                "blocks": blocks,
            }
        )
    return {"engine": "pymupdf_scene", "version": layout.version, "pages": pages}


def _unstructured_summary(pdf_path: Path, strategy: str) -> dict[str, Any]:
    try:
        from unstructured.partition.pdf import partition_pdf
    except ImportError as exc:
        return {
            "engine": "unstructured",
            "strategy": strategy,
            "available": False,
            "error": str(exc),
        }

    elements = partition_pdf(filename=str(pdf_path), strategy=strategy)
    out: list[dict[str, Any]] = []
    for element in elements:
        metadata = {}
        if hasattr(element, "metadata"):
            try:
                metadata = element.metadata.to_dict()
            except Exception:
                metadata = {}
        text = str(element)
        coords = metadata.get("coordinates")
        out.append(
            {
                "type": element.__class__.__name__,
                "page": metadata.get("page_number"),
                "bbox": _bbox_from_unstructured_coordinates(coords),
                "text": text,
            }
        )
    return {
        "engine": "unstructured",
        "strategy": strategy,
        "available": True,
        "elements": out,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf", type=Path)
    parser.add_argument(
        "--unstructured",
        action="store_true",
        help="Also run unstructured.partition_pdf if the optional package is installed.",
    )
    parser.add_argument(
        "--strategy",
        default="fast",
        choices=["auto", "fast", "hi_res", "ocr_only"],
        help="Unstructured partition_pdf strategy.",
    )
    parser.add_argument("--indent", type=int, default=2)
    args = parser.parse_args()

    if not args.pdf.is_file():
        parser.error(f"PDF path does not exist or is not a file: {args.pdf}")

    result: dict[str, Any] = {"pdf": str(args.pdf), "engines": [_pymupdf_summary(args.pdf)]}
    if args.unstructured:
        result["engines"].append(_unstructured_summary(args.pdf, args.strategy))
    print(json.dumps(result, indent=args.indent, ensure_ascii=False))


if __name__ == "__main__":
    main()
