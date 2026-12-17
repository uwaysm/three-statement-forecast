"""Create a self-contained, formatted workbook snapshot."""

from io import BytesIO

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.worksheet import Worksheet

from .models import RATES, Case
from .reports import DRIVER_LABELS, TOTALS, assumptions, statements
from .scenarios import Projections, comparison_table

AUD = '"A$"#,##0;[Red]("A$"#,##0);"-"'
NAVY = "17334B"
TEAL = "087863"


def _fill(colour: str) -> PatternFill:
    return PatternFill("solid", fgColor=colour)


def _sheet(book: Workbook, title: str, subtitle: str, headers: list[str]) -> Worksheet:
    sheet = book.create_sheet(title)
    sheet.sheet_view.showGridLines = False
    sheet.freeze_panes = "B5"
    for row, text in enumerate((title, subtitle), start=1):
        sheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=len(headers))
        cell = sheet.cell(row, 1, text)
        cell.data_type = "s"  # Keep imported company names as literal text.
        cell.font = Font(size=16 if row == 1 else 10, bold=row == 1, color=NAVY)
        cell.alignment = Alignment(wrap_text=True, vertical="center")
        sheet.row_dimensions[row].height = 32
    for col, header in enumerate(headers, start=1):
        cell = sheet.cell(4, col, header)
        cell.fill = _fill("587082" if header.endswith("Actual") else TEAL)
        cell.font = Font(bold=True, color="FFFFFF")
        sheet.column_dimensions[cell.column_letter].width = 35 if col == 1 else 22
    sheet.row_dimensions[4].height = 22
    return sheet


def _matrix(sheet: Worksheet, table: pd.DataFrame) -> None:
    for row, (key, values) in enumerate(table.iterrows(), start=5):
        sheet.cell(row, 1, DRIVER_LABELS.get(key, key))
        fmt = "0.0%" if key in RATES else "General" if key in {"dso", "dio", "dpo"} else AUD
        for col, value in enumerate(values, start=2):
            if pd.isna(value):
                continue
            cell = sheet.cell(row, col, value)
            if sheet.title == "Checks":
                cell.fill = _fill("D0F1E4" if value == "Pass" else "FFD8D2")
                cell.font = Font(bold=True, color=TEAL if value == "Pass" else "AD261A")
            else:
                cell.number_format = fmt
        if key in TOTALS:
            for cell in sheet[row]:
                cell.fill = _fill("E3EFF3")
                cell.font = Font(bold=True, color=NAVY)


def workbook(case: Case, results: Projections, scenario: str = "base") -> bytes:
    """Show selected statements alongside all scenarios' assumptions and results."""
    book = Workbook()
    book.remove(book.active)
    label = f"{case.company} · {case.description}"
    tables = {"Assumptions": assumptions(case), **statements(case.history, results[scenario])}
    for title, table in tables.items():
        sheet = _sheet(book, title, f"{label} · {scenario.title()} case", ["AUD", *table.columns])
        _matrix(sheet, table)
        if title == "Assumptions":
            sheet.cell(3, 1, "Interest uses opening term debt and revolver balances.")
    comparison = comparison_table(results)
    sheet = _sheet(book, "Scenario comparison", label, list(comparison.columns))
    for row, values in enumerate(comparison.itertuples(index=False, name=None), start=5):
        for col, value in enumerate(values, start=1):
            cell = sheet.cell(row, col, value)
            if col >= 3:
                cell.number_format = AUD
            if values[0] == scenario.title():
                cell.fill = _fill("E3EFF3")
    sheet.auto_filter.ref = f"A4:F{sheet.max_row}"
    stream = BytesIO()
    book.save(stream)
    return stream.getvalue()
