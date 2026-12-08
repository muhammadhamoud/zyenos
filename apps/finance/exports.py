"""
Excel exports for the accountant (Finance > Invoices > Export): one workbook for a date range with the sheets
Invoices, Invoice lines (revenue by type, tax per line), Payments, Credit notes and Summary (per month and currency).

Invoices and their lines are chosen by issue date, payments by payment date and credit notes by their date. Drafts are
left out; void invoices are listed (status Void, amounts kept) so the numbering has no gaps.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from io import BytesIO

from .models import ZERO, CreditNote, Invoice, InvoiceLine, Payment


def _f(v) -> float | None:
    return None if v is None else float(v)


def workbook(start: date, end: date, organization=None) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    from apps.core.common.excel_theme import PRIMARY, WHITE

    head_fill, head_font = PatternFill('solid', fgColor=PRIMARY), Font(bold=True, color=WHITE)
    wb = Workbook()
    first = True

    def sheet(title: str, cols: list[tuple[str, int, str]], rows):
        nonlocal first
        ws = wb.active if first else wb.create_sheet()
        first = False
        ws.title = title
        ws.append([c[0] for c in cols])
        for i, (_, width, fmt) in enumerate(cols, start=1):
            cell = ws.cell(row=1, column=i)
            cell.fill, cell.font, cell.alignment = head_fill, head_font, Alignment(horizontal='center', wrap_text=True)
            ws.column_dimensions[get_column_letter(i)].width = width
        n = 1
        for r in rows:
            ws.append(r)
            n += 1
        for i, (_, _, fmt) in enumerate(cols, start=1):
            if fmt:
                for (cell,) in ws.iter_rows(min_row=2, max_row=n, min_col=i, max_col=i):
                    cell.number_format = fmt
        ws.freeze_panes = 'B2'
        if n > 1:
            ws.auto_filter.ref = f'A1:{get_column_letter(len(cols))}{n}'
        return ws

    M, D, P = '#,##0.00', 'yyyy-mm-dd', '0.00'
    inv_qs = (Invoice.objects.exclude(status=Invoice.Status.DRAFT).filter(issue_date__range=(start, end))
              .select_related('organization', 'property', 'contract').order_by('issue_date', 'number'))
    pay_qs = Payment.objects.filter(paid_on__range=(start, end)).select_related('invoice__organization').order_by('paid_on', 'id')
    cn_qs = CreditNote.objects.filter(issued_on__range=(start, end)).select_related('invoice__organization').order_by('issued_on', 'number')
    if organization is not None:
        inv_qs = inv_qs.filter(organization=organization)
        pay_qs = pay_qs.filter(invoice__organization=organization)
        cn_qs = cn_qs.filter(invoice__organization=organization)
    invoices = list(inv_qs)

    sheet('Invoices', [
        ('Invoice', 16, ''), ('Issue date', 12, D), ('Due date', 12, D), ('Status', 11, ''), ('Organization', 28, ''),
        ('Property', 24, ''), ('Contract', 14, ''), ('Type', 14, ''), ('Period from', 12, D), ('Period to', 12, D),
        ('Currency', 9, ''), ('Subtotal', 13, M), ('Discount', 12, M), ('Net', 13, M), ('Tax', 12, M), ('Total', 13, M),
        ('Paid', 13, M), ('Credited', 12, M), ('Balance', 13, M), ('Days overdue', 9, '0'), ('Customer TRN', 18, ''),
        ('PO number', 14, ''), ('Void reason', 24, ''),
    ], ([i.label, i.issue_date, i.due_date, 'Overdue' if i.is_overdue else i.get_status_display(), i.organization.name,
         i.property.name if i.property_id else '', i.contract.number if i.contract_id else '', i.get_kind_display(),
         i.period_start, i.period_end, i.currency, _f(i.subtotal), _f(i.discount_total),
         _f(i.subtotal - i.discount_total), _f(i.tax_total), _f(i.total), _f(i.amount_paid), _f(i.amount_credited),
         _f(i.balance) if i.status != Invoice.Status.VOID else 0, i.days_overdue, i.bill_to_tax_number, i.purchase_order,
         i.void_reason] for i in invoices))

    lines = (InvoiceLine.objects.filter(invoice__in=inv_qs).select_related('invoice', 'property')
             .order_by('invoice__issue_date', 'invoice__number', 'sort_order', 'id'))
    sheet('Invoice lines', [
        ('Invoice', 16, ''), ('Issue date', 12, D), ('Status', 10, ''), ('Type', 16, ''), ('Description', 36, ''),
        ('Detail', 30, ''), ('Property', 22, ''), ('Currency', 9, ''), ('Quantity', 9, P), ('Unit price', 12, M),
        ('Discount %', 10, P), ('Net', 13, M), ('Tax rate %', 10, P), ('Tax', 12, M), ('Total', 13, M),
    ], ([l.invoice.label, l.invoice.issue_date, l.invoice.get_status_display(), l.get_kind_display(), l.description,
         l.detail, l.property.name if l.property_id else '', l.invoice.currency, _f(l.quantity), _f(l.unit_price),
         _f(l.discount_pct), _f(l.net), _f(l.tax_rate), _f(l.tax), _f(l.total)] for l in lines))

    payments = list(pay_qs)
    sheet('Payments', [
        ('Paid on', 12, D), ('Invoice', 16, ''), ('Organization', 28, ''), ('Currency', 9, ''), ('Amount', 13, M),
        ('Method', 14, ''), ('Reference', 22, ''), ('Notes', 30, ''),
    ], ([p.paid_on, p.invoice.label, p.invoice.organization.name, p.invoice.currency, _f(p.amount),
         p.get_method_display(), p.reference, p.notes] for p in payments))

    credits = list(cn_qs)
    sheet('Credit notes', [
        ('Credit note', 16, ''), ('Date', 12, D), ('Invoice', 16, ''), ('Organization', 28, ''), ('Currency', 9, ''),
        ('Net', 13, M), ('Tax', 12, M), ('Total', 13, M), ('Reason', 36, ''),
    ], ([c.number, c.issued_on, c.invoice.label, c.invoice.organization.name, c.invoice.currency,
         _f(c.amount - c.tax), _f(c.tax), _f(c.amount), c.reason] for c in credits))

    # Summary: per month and currency, invoiced (net, tax, total; void left out), credited, received
    summ: dict = defaultdict(lambda: defaultdict(lambda: ZERO))
    for i in invoices:
        if i.status == Invoice.Status.VOID:
            continue
        s = summ[(i.issue_date.strftime('%Y-%m'), i.currency)]
        s['net'] += i.subtotal - i.discount_total
        s['tax'] += i.tax_total
        s['total'] += i.total
        s['count'] += 1
    for c in credits:
        s = summ[(c.issued_on.strftime('%Y-%m'), c.invoice.currency)]
        s['credit_net'] += c.amount - c.tax
        s['credit_tax'] += c.tax
    for p in payments:
        summ[(p.paid_on.strftime('%Y-%m'), p.invoice.currency)]['received'] += p.amount
    sheet('Summary', [
        ('Month', 10, ''), ('Currency', 9, ''), ('Invoices', 9, '0'), ('Invoiced net', 14, M), ('Invoiced tax', 13, M),
        ('Invoiced total', 14, M), ('Credited net', 13, M), ('Credited tax', 12, M), ('Net revenue', 14, M),
        ('Output tax due', 14, M), ('Received', 14, M),
    ], ([m, cur, int(s['count']), _f(s['net']), _f(s['tax']), _f(s['total']), _f(s['credit_net']), _f(s['credit_tax']),
         _f(s['net'] - s['credit_net']), _f(s['tax'] - s['credit_tax']), _f(s['received'])]
        for (m, cur), s in sorted(summ.items())))
    wb.move_sheet('Summary', offset=-4)

    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def filename(start: date, end: date, organization=None) -> str:
    who = f'_{organization.code}' if organization is not None and organization.code else ''
    return f'finance{who}_{start:%Y%m%d}-{end:%Y%m%d}.xlsx'

