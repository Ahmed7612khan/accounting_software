# app/report_utils.py
import io
from decimal import Decimal
from datetime import datetime

import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

from xhtml2pdf import pisa
from django.http import HttpResponse
from django.template.loader import render_to_string


# ─────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────
def hex_to_argb(hex_color: str) -> str:
    """'#1a3c5e' → 'FF1A3C5E'"""
    if not hex_color:
        return 'FF1A3C5E'
    h = hex_color.lstrip('#')
    if len(h) == 3:
        h = ''.join(c * 2 for c in h)
    return 'FF' + h.upper()


def to_decimal(val):
    try:
        return Decimal(str(val or 0))
    except Exception:
        return Decimal(0)


# ─────────────────────────────────────────────────────────────
# EXCEL GENERATOR
# ─────────────────────────────────────────────────────────────
def build_report_excel(buf, rows, headers, title, company,
                       date_from, date_to, summary=None, col_widths=None,
                       grand_total=None):
    """
    rows     : list of list  (last column = amount if grand_total is None)
    headers  : list of str
    summary  : list of (label, value) tuples
    grand_total : explicit grand total (Decimal/int/float). If None, sums last column.
    """
    primary_hex = getattr(company, 'Color', '#1a3c5e') if company else '#1a3c5e'
    text_hex    = getattr(company, 'Text_Color', '#ffffff') if company else '#ffffff'
    primary_argb = hex_to_argb(primary_hex)
    text_argb    = hex_to_argb(text_hex)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = (title or 'Report')[:31]

    company_name = company.Company_Name   if company else 'Company'
    company_addr = company.address        if company else ''
    company_tel  = company.contact_phone  if company else ''

    header_fill = PatternFill('solid', fgColor=primary_argb)
    header_font = Font(bold=True, color=text_argb, size=14)
    sub_font    = Font(color=text_argb, size=9)
    col_font    = Font(bold=True, color=text_argb, size=9)
    normal_font = Font(size=9)
    bold_font   = Font(bold=True, size=9, color=primary_argb)
    grey_small  = Font(size=8, color='FF888888', italic=True)

    ncols = len(headers)
    row_num = 1

    # ── Company header ──────────────────────────────────────
    ws.merge_cells(start_row=row_num, start_column=1, end_row=row_num, end_column=ncols)
    c = ws.cell(row=row_num, column=1, value=company_name)
    c.font = header_font; c.fill = header_fill
    c.alignment = Alignment(horizontal='left', vertical='center', indent=1)
    ws.row_dimensions[row_num].height = 28
    row_num += 1

    ws.merge_cells(start_row=row_num, start_column=1, end_row=row_num, end_column=ncols)
    c = ws.cell(row=row_num, column=1,
                value=f'{title}   |   Period: {date_from or "—"}  to  {date_to or "—"}')
    c.font = sub_font; c.fill = header_fill
    c.alignment = Alignment(horizontal='left', vertical='center', indent=1)
    ws.row_dimensions[row_num].height = 18
    row_num += 1

    if company_addr or company_tel:
        ws.merge_cells(start_row=row_num, start_column=1, end_row=row_num, end_column=ncols)
        c = ws.cell(row=row_num, column=1,
                    value=f'{company_addr}   |   Tel: {company_tel}')
        c.font = sub_font; c.fill = header_fill
        c.alignment = Alignment(horizontal='left', vertical='center', indent=1)
        ws.row_dimensions[row_num].height = 16
        row_num += 1

    row_num += 1  # spacer

    # ── Summary ─────────────────────────────────────────────
    if summary:
        for label, value in summary:
            ws.merge_cells(start_row=row_num, start_column=1, end_row=row_num, end_column=2)
            c = ws.cell(row=row_num, column=1, value=label)
            c.font = grey_small
            c.alignment = Alignment(horizontal='left', indent=1)

            ws.merge_cells(start_row=row_num, start_column=3, end_row=row_num, end_column=ncols)
            c2 = ws.cell(row=row_num, column=3, value=str(value))
            c2.font = bold_font
            c2.alignment = Alignment(horizontal='left', indent=1)
            row_num += 1
        row_num += 1

    # ── Column headers ─────────────────────────────────────
    for i, h in enumerate(headers, start=1):
        c = ws.cell(row=row_num, column=i, value=h)
        c.font = col_font
        c.fill = header_fill
        c.alignment = Alignment(horizontal='center', vertical='center')
        width = col_widths[i-1] if col_widths and i-1 < len(col_widths) else 16
        ws.column_dimensions[get_column_letter(i)].width = width
    ws.row_dimensions[row_num].height = 20
    row_num += 1

    # ── Data rows ──────────────────────────────────────────
    for idx, row_data in enumerate(rows, start=1):
        bg = PatternFill('solid', fgColor='FFF9F9F9') if idx % 2 == 0 else PatternFill('solid', fgColor='FFFFFFFF')
        for col_i, val in enumerate(row_data, start=1):
            c = ws.cell(row=row_num, column=col_i, value=val)
            c.font = normal_font
            c.fill = bg
            c.alignment = Alignment(vertical='center', wrap_text=True)
            c.border = Border(bottom=Side(style='thin', color='FFEEEEEE'))
            if isinstance(val, (int, float, Decimal)) and col_i == ncols:
                c.number_format = '#,##0.00'
                c.alignment = Alignment(horizontal='right', vertical='center')
        ws.row_dimensions[row_num].height = 18
        row_num += 1

    # ── Grand total ────────────────────────────────────────
    if grand_total is None:
        # Sum last column if numeric
        total_val = sum(
            float(r[-1]) for r in rows
            if r and isinstance(r[-1], (int, float, Decimal))
        )
    else:
        total_val = float(grand_total)

    ws.merge_cells(start_row=row_num, start_column=1, end_row=row_num, end_column=ncols-1)
    c = ws.cell(row=row_num, column=1, value='GRAND TOTAL')
    c.font = Font(bold=True, size=11, color=text_argb)
    c.fill = header_fill
    c.alignment = Alignment(horizontal='right', vertical='center', indent=1)

    c2 = ws.cell(row=row_num, column=ncols, value=total_val)
    c2.font = Font(bold=True, size=11, color=text_argb)
    c2.fill = header_fill
    c2.alignment = Alignment(horizontal='right', vertical='center')
    c2.number_format = '#,##0.00'
    ws.row_dimensions[row_num].height = 22

    ws.freeze_panes = ws.cell(row=6, column=1)
    wb.save(buf)


# ─────────────────────────────────────────────────────────────
# PDF GENERATOR
# ─────────────────────────────────────────────────────────────
def build_report_pdf(buf, rows, headers, title, company,
                     date_from, date_to, summary=None, grand_total=None):
    primary_hex = getattr(company, 'Color', '#1a3c5e') if company else '#1a3c5e'
    text_hex    = getattr(company, 'Text_Color', '#ffffff') if company else '#ffffff'

    if grand_total is None:
        total_val = sum(
            float(r[-1]) for r in rows
            if r and isinstance(r[-1], (int, float, Decimal))
        )
    else:
        total_val = float(grand_total)

    html = render_to_string('admin/reports/report_pdf_template.html', {
        'company'      : company,
        'title'        : title,
        'date_from'    : date_from or '—',
        'date_to'      : date_to or '—',
        'headers'      : headers,
        'rows'         : rows,
        'summary'      : summary or [],
        'grand_total'  : total_val,
        'primary_color': primary_hex,
        'text_color'   : text_hex,
        'now'          : datetime.now(),
    })

    pisa.CreatePDF(io.BytesIO(html.encode('utf-8')), dest=buf, encoding='utf-8')

    
# ─────────────────────────────────────────────────────────────
# ONE-CALL EXPORTER (Excel / PDF)
# ─────────────────────────────────────────────────────────────
def export_report(request, *, kind, rows, headers, title,
                  company, date_from, date_to,
                  summary=None, col_widths=None, filename_prefix='Report' , grand_total=None): 
    """
    kind = 'excel'  OR  'pdf'
    Returns HttpResponse with file.
    """
    buf = io.BytesIO()

    if kind == 'excel':
        build_report_excel(buf, rows, headers, title, company,
                           date_from, date_to, summary, col_widths,
                           grand_total=grand_total) 
        buf.seek(0)
        resp = HttpResponse(
            buf.read(),
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        resp['Content-Disposition'] = f'attachment; filename="{filename_prefix}_{date_from}_{date_to}.xlsx"'
        return resp

    # PDF
    build_report_pdf(buf, rows, headers, title, company,
                     date_from, date_to, summary,
                     grand_total=grand_total) 
    buf.seek(0)
    resp = HttpResponse(buf.read(), content_type='application/pdf')
    resp['Content-Disposition'] = f'attachment; filename="{filename_prefix}_{date_from}_{date_to}.pdf"'
    return resp