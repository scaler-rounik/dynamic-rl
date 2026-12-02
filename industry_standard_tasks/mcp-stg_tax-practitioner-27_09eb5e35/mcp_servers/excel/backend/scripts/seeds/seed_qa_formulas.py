"""Seed QA formula test data into the 'Book' workbook.

Adds sheets with cell values and formulas to verify formula engine fixes.
Each sheet tests a specific group of formulas.
"""

from app.models import Cell, Sheet
from app.utils.cell_utils import calculate_content_hash
from scripts.seeds.seed_common import SEED_TIMESTAMP, deterministic_id


def _add_cell(
    db,  # type: ignore[no-untyped-def]
    sheet_id: str,
    row: int,
    col: int,
    value: str | int | float | bool | None,
    data_type: str = "string",
    formula: str | None = None,
    display_value: str | None = None,
) -> None:
    """Add a single cell to the sheet."""
    str_val: str | None = str(value) if value is not None else None
    if formula:
        data_type = "formula"
    cell = Cell(
        sheet_id=sheet_id,
        row=row,
        col=col,
        value=str_val,
        formula=formula,
        display_value=display_value,
        data_type=data_type,
        content_hash=calculate_content_hash(str_val or "", formula),
        updated_at=SEED_TIMESTAMP,
    )
    db.add(cell)


def seed_qa_formulas(db) -> None:  # type: ignore[no-untyped-def]
    """Seed QA formula test sheets into the 'Book' workbook."""
    # Find the 'Book' workbook
    wb_id: str = deterministic_id("workbook", "default", "Book")

    # Check if QA sheet already exists
    qa_sheet_id: str = deterministic_id("sheet", "qa", "Book", "QA-Formulas")
    existing: Sheet | None = db.query(Sheet).filter(Sheet.id == qa_sheet_id).first()
    if existing:
        print("    ✓ QA formula test sheet already exists, skipping")
        return

    # Get current sheet count for index
    sheet_count: int = db.query(Sheet).filter(Sheet.workbook_id == wb_id).count()

    sheet = Sheet(
        id=qa_sheet_id,
        workbook_id=wb_id,
        name="QA-Formulas",
        sheet_index=sheet_count,
    )
    db.add(sheet)
    db.flush()

    sid: str = qa_sheet_id

    # ── Row 0: Header ──
    _add_cell(db, sid, 0, 0, "Test Case")
    _add_cell(db, sid, 0, 1, "Input / Data")
    _add_cell(db, sid, 0, 2, "Formula")
    _add_cell(db, sid, 0, 3, "Expected")

    # ── SUM with invalid text "--10" → #VALUE! ──
    _add_cell(db, sid, 1, 0, "SUM invalid text")
    _add_cell(db, sid, 1, 2, None, formula='=SUM("--10")')
    _add_cell(db, sid, 1, 3, "#VALUE!")

    # ── SUMIFS mismatched dimensions → #VALUE! ──
    # Data: A=Apple,Banana,Apple,Cherry  C=10,20,30,40
    _add_cell(db, sid, 2, 0, "SUMIFS dim mismatch")
    # Col E = criteria, Col F = values (use rows 2-5 for data, row 6 for formula)
    _add_cell(db, sid, 2, 4, "Apple")
    _add_cell(db, sid, 3, 4, "Banana")
    _add_cell(db, sid, 4, 4, "Apple")
    _add_cell(db, sid, 5, 4, "Cherry")
    _add_cell(db, sid, 2, 5, 10, data_type="number")
    _add_cell(db, sid, 3, 5, 20, data_type="number")
    _add_cell(db, sid, 4, 5, 30, data_type="number")
    _add_cell(db, sid, 5, 5, 40, data_type="number")
    _add_cell(db, sid, 2, 2, None, formula='=SUMIFS(F3:F5, E3:E6, "Apple")')
    _add_cell(db, sid, 2, 3, "#VALUE!")

    # ── SUMPRODUCT with double unary ──
    _add_cell(db, sid, 6, 0, "SUMPRODUCT --")
    _add_cell(db, sid, 6, 4, "Apple")
    _add_cell(db, sid, 7, 4, "Banana")
    _add_cell(db, sid, 8, 4, "Apple")
    _add_cell(db, sid, 6, 5, 10, data_type="number")
    _add_cell(db, sid, 7, 5, 20, data_type="number")
    _add_cell(db, sid, 8, 5, 30, data_type="number")
    _add_cell(db, sid, 6, 2, None, formula='=SUMPRODUCT(--(E7:E9="Apple"), F7:F9)')
    _add_cell(db, sid, 6, 3, "40")

    # ── COUNT with errors → 0 ──
    _add_cell(db, sid, 9, 0, "COUNT errors → 0")
    _add_cell(db, sid, 9, 4, "#DIV/0!", data_type="error")
    _add_cell(db, sid, 10, 4, "#N/A", data_type="error")
    _add_cell(db, sid, 11, 4, "#VALUE!", data_type="error")
    _add_cell(db, sid, 9, 2, None, formula="=COUNT(E10:E12)")
    _add_cell(db, sid, 9, 3, "0")

    # ── COUNTA with errors → 3 ──
    _add_cell(db, sid, 12, 0, "COUNTA with errors")
    _add_cell(db, sid, 12, 4, 10, data_type="number")
    _add_cell(db, sid, 13, 4, "#DIV/0!", data_type="error")
    _add_cell(db, sid, 14, 4, 30, data_type="number")
    _add_cell(db, sid, 12, 2, None, formula="=COUNTA(E13:E15)")
    _add_cell(db, sid, 12, 3, "3")

    # ── COUNTIF with error criteria ──
    _add_cell(db, sid, 15, 0, 'COUNTIF "#DIV/0!"')
    _add_cell(db, sid, 15, 4, 10, data_type="number")
    _add_cell(db, sid, 16, 4, "#DIV/0!", data_type="error")
    _add_cell(db, sid, 17, 4, 10, data_type="number")
    _add_cell(db, sid, 15, 2, None, formula='=COUNTIF(E16:E18, "#DIV/0!")')
    _add_cell(db, sid, 15, 3, "1")

    # ── IF blank comparison ──
    _add_cell(db, sid, 18, 0, "IF blank cell")
    # E19 intentionally left empty
    _add_cell(db, sid, 18, 2, None, formula='=IF(E19="","Blank","Not Blank")')
    _add_cell(db, sid, 18, 3, "Blank")

    # ── IFS empty string → #VALUE! ──
    _add_cell(db, sid, 19, 0, 'IFS "" → #VALUE!')
    _add_cell(db, sid, 19, 2, None, formula='=IFS("","Yes", TRUE,"No")')
    _add_cell(db, sid, 19, 3, "#VALUE!")

    # ── IFS whitespace → #VALUE! ──
    _add_cell(db, sid, 20, 0, 'IFS " " → #VALUE!')
    _add_cell(db, sid, 20, 2, None, formula='=IFS(" ","Yes", TRUE,"No")')
    _add_cell(db, sid, 20, 3, "#VALUE!")

    # ── AND blank cell → TRUE ──
    _add_cell(db, sid, 21, 0, "AND blank=0")
    # E22 intentionally left empty
    _add_cell(db, sid, 21, 2, None, formula="=AND(E22=0)")
    _add_cell(db, sid, 21, 3, "TRUE")

    # ── VLOOKUP empty result → 0 ──
    _add_cell(db, sid, 22, 0, "VLOOKUP empty → 0")
    _add_cell(db, sid, 22, 4, 10, data_type="number")
    # F23 intentionally left empty
    _add_cell(db, sid, 22, 2, None, formula='=IFERROR(VLOOKUP(10,E23:F27,2,FALSE),"Not Found")')
    _add_cell(db, sid, 22, 3, "0")

    # ── INDIRECT empty cell → 0 ──
    _add_cell(db, sid, 23, 0, "INDIRECT empty → 0")
    _add_cell(db, sid, 23, 2, None, formula='=IFERROR(INDIRECT("Z10000"),"Error")')
    _add_cell(db, sid, 23, 3, "0")

    # ── ABS array spill ──
    _add_cell(db, sid, 24, 0, "ABS array spill")
    _add_cell(db, sid, 24, 2, None, formula="=ABS({-10,20,-30})")
    _add_cell(db, sid, 24, 3, "10, 20, 30")

    # ── LEN array spill ──
    _add_cell(db, sid, 25, 0, "LEN array spill")
    _add_cell(db, sid, 25, 2, None, formula='=LEN({"Hi","Hello"})')
    _add_cell(db, sid, 25, 3, "2, 5")

    # ── LEFT array spill ──
    _add_cell(db, sid, 26, 0, "LEFT array spill")
    _add_cell(db, sid, 26, 2, None, formula='=LEFT({"Hello","World"}, 2)')
    _add_cell(db, sid, 26, 3, "He, Wo")

    # ── LOWER with CHAR(10) ──
    _add_cell(db, sid, 27, 0, "LOWER + CHAR(10)")
    _add_cell(db, sid, 27, 2, None, formula='=LOWER("HELLO"&CHAR(10)&"WORLD")')
    _add_cell(db, sid, 27, 3, "hello\\nworld")

    # ── IFNA array literal ──
    _add_cell(db, sid, 28, 0, "IFNA array")
    _add_cell(db, sid, 28, 2, None, formula='=IFNA({1,#N/A,3},"Error")')
    _add_cell(db, sid, 28, 3, "1, Error, 3")

    db.flush()
    print(f"    ✓ Created QA formula test sheet (id={qa_sheet_id})")
