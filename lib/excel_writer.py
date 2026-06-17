from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.utils import get_column_letter

HEADER_FILL = PatternFill(start_color="305496", end_color="305496", fill_type="solid")
HEADER_FONT = Font(bold=True, color="FFFFFF", size=11)
HEADER_ALIGN = Alignment(horizontal="center", vertical="center", wrap_text=True)
CELL_ALIGN = Alignment(vertical="top", wrap_text=True)
THIN = Side(border_style="thin", color="CCCCCC")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def new_workbook():
    wb = Workbook()
    wb.remove(wb.active)
    return wb


def add_table_sheet(wb, title, headers, rows, col_widths=None):
    ws = wb.create_sheet(title=title[:31])
    for c, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=c, value=h)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = HEADER_ALIGN
        cell.border = BORDER
    for r, row in enumerate(rows, 2):
        for c, val in enumerate(row, 1):
            cell = ws.cell(row=r, column=c, value=val)
            cell.alignment = CELL_ALIGN
            cell.border = BORDER
    ws.freeze_panes = "A2"
    if col_widths:
        for i, w in enumerate(col_widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w
    else:
        for i, h in enumerate(headers, 1):
            ws.column_dimensions[get_column_letter(i)].width = max(12, min(40, len(str(h)) + 4))
    ws.row_dimensions[1].height = 30
    return ws


def add_heatmap(ws, start_row, start_col, end_row, end_col, min_color="F8696B", mid_color="FFEB84", max_color="63BE7B"):
    rule = ColorScaleRule(
        start_type="min", start_color=min_color,
        mid_type="percentile", mid_value=50, mid_color=mid_color,
        end_type="max", end_color=max_color,
    )
    rng = f"{get_column_letter(start_col)}{start_row}:{get_column_letter(end_col)}{end_row}"
    ws.conditional_formatting.add(rng, rule)


def add_text_block_sheet(wb, title, blocks):
    ws = wb.create_sheet(title=title[:31])
    r = 1
    for heading, body in blocks:
        cell = ws.cell(row=r, column=1, value=heading)
        cell.font = Font(bold=True, size=12, color="305496")
        r += 1
        for line in str(body).split("\n"):
            ws.cell(row=r, column=1, value=line).alignment = Alignment(wrap_text=True, vertical="top")
            r += 1
        r += 1
    ws.column_dimensions["A"].width = 120
    return ws
