# /// script
# requires-python = ">=3.10"
# dependencies = ["openpyxl==3.1.5", "python-docx==1.2.0"]
# ///
"""Read the files a performer handed in, as plain data a grader and a check expression can use.

    parse_deliverables.py <folder of files> <evidence folder>

writes <evidence folder>/final_state.files.json and initial_state.files.json (empty: no file
existed before the work), each {"state": {"<file name>": {...}}}, next to the app snapshots.
The pipeline's replay demo calls `parse_dir` directly (core/files.py), so a shipped bundle's grader
and the demo's grader read exactly the same thing.

  .xlsx  {"type": "xlsx", "sheet_order": [...], "sheets": {"<name>": {"dimensions": "A1:F20",
          "cells": {"B2": {"value": 12.5, "formula": "=SUM(B3:B9)" or null, "number_format": "0.00",
          "bold": false}}, "tables": [{"name", "ref", "header": [...]}], "validations": [{"ref",
          "type", "formula1"}], "merged": ["A1:C1"], "freeze": "A2" or null, "hidden": false,
          "comments": {"C4": "text"}}}}
          A formula cell's `value` is what the file stores as its cached result (null when the
          file was written by a library that never calculated it); grade its `formula`.
  .docx  {"type": "docx", "text": "<all text>", "paragraphs": [{"text", "style", "bold", "italic",
          "strike"}], "headings": [{"level", "text"}], "tables": [[["cell", ...], ...]],
          "comments": [{"text", "author"}]}
  other  {"type": "<extension>", "bytes": n} (and "text" for .txt / .md / .csv)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

MAX_CELLS = 20000          # per sheet: a deliverable is a workpaper, not a data dump


def _xlsx(path: Path) -> dict:
    import openpyxl
    wf = openpyxl.load_workbook(path, data_only=False)
    try:
        wv = openpyxl.load_workbook(path, data_only=True)
    except Exception:                                   # noqa: BLE001 - cached values are optional
        wv = None
    out = {"type": "xlsx", "sheet_order": list(wf.sheetnames), "sheets": {}}
    for ws in wf.worksheets:
        vals = wv[ws.title] if wv is not None and ws.title in wv.sheetnames else None
        cells, n, links = {}, 0, {}
        for row in ws.iter_rows():
            for c in row:
                if c.hyperlink is not None:             # a native hyperlink: its target, or its in-workbook location
                    links[c.coordinate] = c.hyperlink.target or c.hyperlink.location or ""
                if c.value is None:
                    continue
                n += 1
                if n > MAX_CELLS:
                    break
                formula = c.value if isinstance(c.value, str) and c.value.startswith("=") else None
                value = (vals[c.coordinate].value if vals is not None else None) if formula else c.value
                cells[c.coordinate] = {"value": value if isinstance(value, (int, float, bool, str)) or value is None else str(value),
                                       "formula": formula, "number_format": c.number_format,
                                       "bold": bool(c.font and c.font.bold)}
        tables = [{"name": t.name, "ref": t.ref,
                   "header": [ws[c.coordinate].value for c in ws[t.ref][0]] if t.ref else [],
                   "filter": t.autoFilter is not None}
                  for t in ws.tables.values()]
        dv = [{"ref": str(v.sqref), "type": v.type, "formula1": v.formula1}
              for v in (ws.data_validations.dataValidation if ws.data_validations else [])]
        comments = {c.coordinate: c.comment.text for row in ws.iter_rows() for c in row if c.comment}
        out["sheets"][ws.title] = {"dimensions": ws.dimensions, "cells": cells, "tables": tables, "validations": dv,
                                   "merged": [str(r) for r in ws.merged_cells.ranges], "freeze": ws.freeze_panes,
                                   "hidden": ws.sheet_state != "visible", "comments": comments,
                                   "autofilter": ws.auto_filter.ref or None, "hyperlinks": links,
                                   "cut": n > MAX_CELLS}
    return out


def _docx(path: Path) -> dict:
    import docx
    d = docx.Document(str(path))
    paras, heads = [], []
    for p in d.paragraphs:
        text = p.text
        if not text.strip():
            continue
        style = p.style.name if p.style is not None else ""
        runs = [r for r in p.runs if r.text.strip()]
        paras.append({"text": text, "style": style,
                      "bold": bool(runs) and all(bool(r.bold) for r in runs),
                      "italic": bool(runs) and all(bool(r.italic) for r in runs),
                      "strike": bool(runs) and all(bool(r.font.strike) for r in runs)})
        if style.lower().startswith("heading") or style == "Title":
            level = int(style.split()[-1]) if style.split()[-1].isdigit() else 0
            heads.append({"level": level, "text": text})
    tables = [[[c.text for c in row.cells] for row in t.rows] for t in d.tables]
    comments = []
    try:
        comments = [{"text": c.text, "author": c.author} for c in d.comments]
    except Exception:                                   # noqa: BLE001 - a file without a comments part
        pass
    links, notes = [], []
    try:                                                # hyperlinks (python-docx >= 1.2) and footnotes (from the package)
        for p in d.paragraphs:
            links += [{"text": h.text, "address": h.address} for h in getattr(p, "hyperlinks", [])]
        import re, zipfile
        with zipfile.ZipFile(str(path)) as z:
            if "word/footnotes.xml" in z.namelist():
                xml = z.read("word/footnotes.xml").decode("utf-8", "replace")
                for m in re.finditer(r"<w:footnote\b([^>]*)>(.*?)</w:footnote>", xml, re.S):
                    if "w:type=" not in m.group(1):     # separators carry a type; real footnotes do not
                        text = "".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", m.group(2))).strip()
                        if text:
                            notes.append(text)
    except Exception:                                   # noqa: BLE001 - optional parts
        pass
    body = "\n".join(p["text"] for p in paras)
    cells = "\n".join(" | ".join(r) for t in tables for r in t)
    return {"type": "docx", "text": body + ("\n" + cells if cells else ""), "paragraphs": paras, "headings": heads,
            "tables": tables, "comments": comments, "hyperlinks": links, "footnotes": notes}


def parse_file(path: Path) -> dict:
    """One handed-in file as data; a file that cannot be read says so instead of failing the run."""
    ext = path.suffix.lower().lstrip(".")
    try:
        if ext in ("xlsx", "xlsm"):
            return _xlsx(path)
        if ext == "docx":
            return _docx(path)
        out = {"type": ext, "bytes": path.stat().st_size}
        if ext in ("txt", "md", "csv"):
            out["text"] = path.read_text(errors="replace")[:200000]
        return out
    except Exception as e:                              # noqa: BLE001
        return {"type": ext, "error": f"{type(e).__name__}: {str(e)[:300]}"}


def parse_dir(folder: Path) -> dict:
    """{file name: parsed} for every file directly in `folder` ({} when it does not exist)."""
    folder = Path(folder)
    if not folder.is_dir():
        return {}
    return {p.name: parse_file(p) for p in sorted(folder.iterdir()) if p.is_file() and not p.name.startswith((".", "~$"))}


if __name__ == "__main__":
    src, dest = Path(sys.argv[1]), Path(sys.argv[2])
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "initial_state.files.json").write_text(json.dumps({"state": {}}))
    (dest / "final_state.files.json").write_text(json.dumps({"state": parse_dir(src)}, default=str))
    print(f"parsed {len(parse_dir(src))} file(s) from {src}")
