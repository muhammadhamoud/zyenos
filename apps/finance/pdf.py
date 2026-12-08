"""
PDFs of invoices, credit notes and contracts, drawn with reportlab (pure Python: works on any host, no browser or
system library needed). A4, the portal's Deep Sky Blue (#01579B). Built on request, never stored: an issued invoice
keeps every amount and both parties' details, so the PDF is the same each time.
Fonts are the built-in Helvetica (Latin script); names in other scripts need a TTF font registered here.
"""

from __future__ import annotations

from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .models import Billing, BillingSettings, Contract, CreditNote, Invoice
from .services import fmt_date, q2, seller_snapshot

BRAND = colors.HexColor('#01579B')
INK = colors.HexColor('#0B2236')
MUTED = colors.HexColor('#5D7083')
LINE = colors.HexColor('#DDE5EC')
SOFT = colors.HexColor('#EEF6FC')
GREEN = colors.HexColor('#0F8A5F')
RED = colors.HexColor('#C62828')

BASE = ParagraphStyle('base', fontName='Helvetica', fontSize=9, leading=12.5, textColor=INK)
SMALL = ParagraphStyle('small', parent=BASE, fontSize=7.8, leading=10.5, textColor=MUTED)
LABEL = ParagraphStyle('label', parent=SMALL, fontName='Helvetica-Bold', fontSize=7, leading=9, textColor=MUTED, spaceAfter=2)
BOLD = ParagraphStyle('bold', parent=BASE, fontName='Helvetica-Bold')
RIGHT = ParagraphStyle('right', parent=BASE, alignment=TA_RIGHT)
RIGHT_BOLD = ParagraphStyle('rightb', parent=BOLD, alignment=TA_RIGHT)
TITLE = ParagraphStyle('title', parent=BASE, fontName='Helvetica-Bold', fontSize=20, leading=24, textColor=BRAND, alignment=TA_RIGHT)
COMPANY = ParagraphStyle('company', parent=BASE, fontName='Helvetica-Bold', fontSize=14, leading=18, textColor=INK)
H2 = ParagraphStyle('h2', parent=BASE, fontName='Helvetica-Bold', fontSize=10.5, leading=14, textColor=BRAND, spaceBefore=10, spaceAfter=4)


def P(text, style=BASE):
    return Paragraph(escape(str(text or '')).replace('\n', '<br/>'), style)


def M(markup, style=BASE):
    """A paragraph with reportlab markup (<b>, <link>): every value inside must already be escape()d."""
    return Paragraph(markup, style)


def money(v) -> str:
    return f'{q2(v):,.2f}'


def _doc(buf, title):
    return SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                             bottomMargin=20 * mm, title=title, author='')


def _footer(seller: dict, ref: str):
    def draw(canvas, doc):
        canvas.saveState()
        canvas.setStrokeColor(LINE)
        canvas.line(18 * mm, 14 * mm, A4[0] - 18 * mm, 14 * mm)
        canvas.setFont('Helvetica', 7)
        canvas.setFillColor(MUTED)
        bits = [seller.get('legal_name') or seller.get('company_name') or '']
        if seller.get('tax_number'):
            bits.append(f'TRN {seller["tax_number"]}')
        if seller.get('registration_number'):
            bits.append(f'Licence {seller["registration_number"]}')
        canvas.drawString(18 * mm, 10 * mm, '  ·  '.join(b for b in bits if b))
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f'{ref}  ·  Page {doc.page}')
        canvas.restoreState()
    return draw


def _seller_block(seller: dict) -> list:
    lines = [P(seller.get('company_name') or '', COMPANY)]
    if seller.get('legal_name') and seller.get('legal_name') != seller.get('company_name'):
        lines.append(P(seller['legal_name'], SMALL))
    for key in ('address', 'country'):
        if seller.get(key):
            lines.append(P(seller[key], SMALL))
    contact = ' · '.join(x for x in (seller.get('email'), seller.get('phone'), seller.get('website')) if x)
    if contact:
        lines.append(P(contact, SMALL))
    if seller.get('tax_number'):
        lines.append(P(f'TRN: {seller["tax_number"]}', SMALL))
    return lines


def _meta_table(rows) -> Table:
    t = Table([[P(k, SMALL), P(v, RIGHT_BOLD)] for k, v in rows], colWidths=[32 * mm, 42 * mm])
    t.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP'), ('BOTTOMPADDING', (0, 0), (-1, -1), 1.5),
                           ('TOPPADDING', (0, 0), (-1, -1), 1.5), ('LEFTPADDING', (0, 0), (-1, -1), 0),
                           ('RIGHTPADDING', (0, 0), (-1, -1), 0)]))
    return t


def _logo(max_w=46 * mm, max_h=16 * mm):
    """The document logo (branding.pdf_logo), scaled to fit the box keeping its shape; None if it cannot be read."""
    from .branding import pdf_logo
    try:
        src = pdf_logo()
        w, h = ImageReader(src).getSize()
        if hasattr(src, 'seek'):
            src.seek(0)
        k = min(max_w / w, max_h / h)
        img = Image(src, width=w * k, height=h * k)
        img.hAlign = 'LEFT'
        return img
    except Exception:   # a broken upload must never stop an invoice
        return None


def _header(seller: dict, title: str, meta_rows) -> Table:
    right = [P(title, TITLE), Spacer(1, 4), _meta_table(meta_rows)]
    logo = _logo()
    left = ([logo, Spacer(1, 5)] if logo else []) + _seller_block(seller)
    t = Table([[left, right]], colWidths=[96 * mm, 78 * mm])
    t.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP'), ('LEFTPADDING', (0, 0), (-1, -1), 0),
                           ('RIGHTPADDING', (0, 0), (-1, -1), 0)]))
    return t


def _boxes(left_title, left, right_title, right) -> Table:
    t = Table([[[P(left_title, LABEL)] + left, [P(right_title, LABEL)] + right]], colWidths=[87 * mm, 87 * mm])
    t.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP'), ('BACKGROUND', (0, 0), (-1, -1), SOFT),
                           ('BOX', (0, 0), (0, 0), 0.6, LINE), ('BOX', (1, 0), (1, 0), 0.6, LINE),
                           ('LEFTPADDING', (0, 0), (-1, -1), 8), ('RIGHTPADDING', (0, 0), (-1, -1), 8),
                           ('TOPPADDING', (0, 0), (-1, -1), 7), ('BOTTOMPADDING', (0, 0), (-1, -1), 8)]))
    return t


def _stamp(text: str, color) -> Table:
    t = Table([[M(f'<font color="{color.hexval().replace("0x", "#")}"><b>{escape(text)}</b></font>', BASE)]])
    t.setStyle(TableStyle([('BOX', (0, 0), (-1, -1), 1.2, color), ('LEFTPADDING', (0, 0), (-1, -1), 8),
                           ('RIGHTPADDING', (0, 0), (-1, -1), 8)]))
    t.hAlign = 'RIGHT'
    return t


def _bank(seller: dict) -> list:
    rows = [(k, seller.get(f)) for k, f in (('Bank', 'bank_name'), ('Account name', 'bank_account_name'),
                                            ('Account no.', 'bank_account_number'), ('IBAN', 'iban'), ('SWIFT', 'swift'),
                                            ('Bank address', 'bank_address')) if seller.get(f)]
    out = []
    if rows:
        out.append(P('PAYMENT DETAILS', LABEL))
        t = Table([[P(k, SMALL), P(v, BOLD)] for k, v in rows], colWidths=[28 * mm, 70 * mm])
        t.setStyle(TableStyle([('LEFTPADDING', (0, 0), (-1, -1), 0), ('TOPPADDING', (0, 0), (-1, -1), 1),
                               ('BOTTOMPADDING', (0, 0), (-1, -1), 1)]))
        t.hAlign = 'LEFT'
        out.append(t)
    if seller.get('payment_link'):
        out += [Spacer(1, 4), M(f'Pay online: <link href="{escape(seller["payment_link"])}" color="#01579B">{escape(seller["payment_link"])}</link>', BASE)]
    return out


# ---------------------------------------------------------------------------------------------- invoice
def invoice_pdf(inv: Invoice) -> bytes:
    seller = inv.seller or seller_snapshot()
    tax_name = seller.get('tax_name') or 'VAT'
    title = 'TAX INVOICE' if inv.tax_total and seller.get('tax_number') else 'INVOICE'
    if inv.status == Invoice.Status.DRAFT:
        title = 'DRAFT INVOICE'
    meta = [('Invoice no.', inv.number or f'Draft {inv.pk}'), ('Issue date', fmt_date(inv.issue_date) or '–'),
            ('Due date', fmt_date(inv.due_date) or '–')]
    if inv.purchase_order:
        meta.append(('PO number', inv.purchase_order))
    buf = BytesIO()
    doc = _doc(buf, inv.label)
    story = [_header(seller, title, meta), Spacer(1, 10)]

    bill = [P(inv.bill_to_name, BOLD)]
    if inv.bill_to_address:
        bill.append(P(inv.bill_to_address, SMALL))
    if inv.bill_to_tax_number:
        bill.append(P(f'TRN: {inv.bill_to_tax_number}', SMALL))
    if inv.bill_to_email:
        bill.append(P(inv.bill_to_email, SMALL))
    info = []
    if inv.period_start:
        info.append(M(f'Service period: <b>{fmt_date(inv.period_start)} – {fmt_date(inv.period_end)}</b>', BASE))
    if inv.contract_id:
        info.append(M(f'Contract: <b>{escape(inv.contract.number)}</b>', BASE))
    if inv.property_id:
        info.append(M(f'Property: <b>{escape(inv.property.name)}</b>', BASE))
    info.append(M(f'Currency: <b>{escape(inv.currency)}</b>', BASE))
    story += [_boxes('BILL TO', bill, 'DETAILS', info), Spacer(1, 12)]

    head = ['Description', 'Qty', 'Unit price', 'Disc.', f'{tax_name} %', f'Amount ({inv.currency})']
    rows = [[P(h, ParagraphStyle('th', parent=SMALL, fontName='Helvetica-Bold', textColor=colors.white,
                                 alignment=TA_RIGHT if i else 0)) for i, h in enumerate(head)]]
    for line in inv.lines.all():
        desc = [P(line.description, BOLD)] + ([P(line.detail, SMALL)] if line.detail else [])
        rows.append([desc, P(f'{line.quantity.normalize():f}', RIGHT), P(money(line.unit_price), RIGHT),
                     P(f'{line.discount_pct.normalize():f}%' if line.discount_pct else '–', RIGHT),
                     P(f'{line.tax_rate.normalize():f}%' if line.tax_rate else '–', RIGHT), P(money(line.net), RIGHT)])
    t = Table(rows, colWidths=[78 * mm, 14 * mm, 24 * mm, 14 * mm, 16 * mm, 28 * mm], repeatRows=1)
    t.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, 0), BRAND), ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                           ('LINEBELOW', (0, 1), (-1, -1), 0.4, LINE), ('TOPPADDING', (0, 0), (-1, -1), 5),
                           ('BOTTOMPADDING', (0, 0), (-1, -1), 5), ('LEFTPADDING', (0, 0), (-1, -1), 5),
                           ('RIGHTPADDING', (0, 0), (-1, -1), 5)]))
    story += [t, Spacer(1, 8)]

    totals = [('Subtotal', money(inv.subtotal))]
    if inv.discount_total:
        totals.append(('Discount', f'-{money(inv.discount_total)}'))
    totals.append((f'{tax_name}', money(inv.tax_total)))
    totals.append((f'Total ({inv.currency})', money(inv.total)))
    if inv.amount_paid:
        totals.append(('Paid', f'-{money(inv.amount_paid)}'))
    if inv.amount_credited:
        totals.append(('Credited', f'-{money(inv.amount_credited)}'))
    if inv.amount_paid or inv.amount_credited:
        totals.append(('Balance due', money(inv.balance)))
    tt = Table([[P(k, RIGHT), P(v, RIGHT_BOLD)] for k, v in totals], colWidths=[40 * mm, 32 * mm])
    style = [('LINEABOVE', (0, -1), (-1, -1), 1, BRAND), ('TOPPADDING', (0, 0), (-1, -1), 2.5),
             ('BOTTOMPADDING', (0, 0), (-1, -1), 2.5), ('RIGHTPADDING', (0, 0), (-1, -1), 5)]
    tt.setStyle(TableStyle(style))
    tt.hAlign = 'RIGHT'
    story.append(tt)

    stamp = {Invoice.Status.PAID: ('PAID', GREEN), Invoice.Status.VOID: ('VOID', RED)}.get(inv.status)
    if not stamp and inv.is_overdue:
        stamp = (f'OVERDUE · {inv.days_overdue} DAYS', RED)
    if stamp:
        story += [Spacer(1, 6), _stamp(*stamp)]

    bottom = _bank(seller)
    from . import notify, stripe_pay
    if stripe_pay.can_pay(inv):
        url = escape(notify.public_url(inv))
        bottom += [Spacer(1, 4), M(f'<b>Pay by card:</b> <link href="{url}" color="#01579B">{url}</link>', BASE)]
    if inv.status != Invoice.Status.VOID and bottom:
        story += [Spacer(1, 14), KeepTogether(bottom)]
    for heading, text in (('NOTES', inv.notes), ('TERMS', inv.terms)):
        if text:
            story += [Spacer(1, 10), P(heading, LABEL), P(text, SMALL)]
    credits = list(inv.credit_notes.all())
    if credits:
        story += [Spacer(1, 10), P('CREDIT NOTES', LABEL)]
        story += [P(f'{c.number} · {fmt_date(c.issued_on)} · {inv.currency} {money(c.amount)} · {c.reason}', SMALL) for c in credits]
    doc.build(story, onFirstPage=_footer(seller, inv.label), onLaterPages=_footer(seller, inv.label))
    return buf.getvalue()


def credit_note_pdf(cn: CreditNote) -> bytes:
    inv = cn.invoice
    seller = inv.seller or seller_snapshot()
    tax_name = seller.get('tax_name') or 'VAT'
    buf = BytesIO()
    doc = _doc(buf, cn.number)
    story = [_header(seller, 'CREDIT NOTE', [('Credit note no.', cn.number), ('Date', fmt_date(cn.issued_on)),
                                              ('For invoice', inv.label)]), Spacer(1, 10)]
    bill = [P(inv.bill_to_name, BOLD)] + ([P(inv.bill_to_address, SMALL)] if inv.bill_to_address else []) + \
        ([P(f'TRN: {inv.bill_to_tax_number}', SMALL)] if inv.bill_to_tax_number else [])
    story += [_boxes('CREDITED TO', bill, 'REASON', [P(cn.reason)]), Spacer(1, 12)]
    tt = Table([[P('Amount before tax', RIGHT), P(money(cn.amount - cn.tax), RIGHT_BOLD)],
                [P(tax_name, RIGHT), P(money(cn.tax), RIGHT_BOLD)],
                [P(f'Total credited ({inv.currency})', RIGHT), P(money(cn.amount), RIGHT_BOLD)]],
               colWidths=[50 * mm, 32 * mm])
    tt.setStyle(TableStyle([('LINEABOVE', (0, -1), (-1, -1), 1, BRAND)]))
    tt.hAlign = 'RIGHT'
    story.append(tt)
    doc.build(story, onFirstPage=_footer(seller, cn.number), onLaterPages=_footer(seller, cn.number))
    return buf.getvalue()


# ---------------------------------------------------------------------------------------------- contract
def _months(n: int) -> str:
    return f'{n} month{"s" if n != 1 else ""}'


def _totals_text(c: Contract) -> list[str]:
    """The subscriptions and recurring fees a month, per invoice and for the term (before tax and free trials)."""
    from .services import contract_totals, fmt_money
    t = contract_totals(c)
    if not t['month']:
        return []
    out = f'Together: {fmt_money(t["month"], c.currency)} a month'
    if t['months'] > 1:
        out += f', {fmt_money(t["invoice"], c.currency)} an invoice ({_months(t["months"])})'
    if t['term']:
        out += f', {fmt_money(t["term"], c.currency)} for the term ({_months(t["term_months"])})'
    return [out + ', before tax and free trial days.']


def _plan_inclusions(plan) -> list[tuple[str, list[str], bool]]:
    """What a plan opens, by report group: (group name, its report names, whole group?). A whole-group item lists the
    group's active reports; single-report items are gathered under their own group. Groups in their sort order."""
    groups: dict[int, dict] = {}
    for item in plan.items.all():
        g = item.report_group if item.report_group_id else item.report.report_group
        entry = groups.setdefault(g.pk, {'group': g, 'whole': False, 'reports': []})
        if item.report_group_id:
            entry['whole'] = True
        else:
            entry['reports'].append(item.report)
    out = []
    for e in sorted(groups.values(), key=lambda e: (e['group'].sort_order, e['group'].name)):
        if e['whole']:
            reports = [r for r in e['group'].reports.all() if r.is_active]
        else:
            reports = sorted(e['reports'], key=lambda r: (r.sort_order, r.name))
        out.append((e['group'].name, [r.name for r in reports], e['whole']))
    return out


def contract_pdf(c: Contract) -> bytes:
    seller = seller_snapshot(BillingSettings.get())
    org = c.organization
    buf = BytesIO()
    doc = _doc(buf, c.number)
    status = c.get_status_display()
    story = [_header(seller, 'DRAFT AGREEMENT' if c.status == Contract.Status.DRAFT else 'AGREEMENT', [('Contract no.', c.number), ('Status', status),
                                            ('Start', fmt_date(c.starts_on) or 'On signature'),
                                            ('End', fmt_date(c.ends_on) or f'{c.term_months} months')]),
             Spacer(1, 6), P(c.title, ParagraphStyle('ct', parent=COMPANY, fontSize=12.5)), Spacer(1, 6)]
    provider = [P(seller.get('legal_name') or seller.get('company_name'), BOLD)] + \
        ([P(seller['address'], SMALL)] if seller.get('address') else []) + \
        ([P(f'TRN: {seller["tax_number"]}', SMALL)] if seller.get('tax_number') else [])
    customer = [P(org.legal_name or org.name, BOLD)] + ([P(org.address, SMALL)] if org.address else []) + \
        ([P(f'Licence: {org.registration_number}', SMALL)] if org.registration_number else []) + \
        ([P(f'TRN: {org.tax_number}', SMALL)] if org.tax_number else [])
    story += [_boxes('PROVIDER', provider, 'CUSTOMER', customer)]

    story.append(P('1. Subscriptions', H2))
    head = ['Property', 'Plan', 'From', f'Price a month ({c.currency})', 'Discount']
    rows = [[P(h, ParagraphStyle('th', parent=SMALL, fontName='Helvetica-Bold', textColor=colors.white)) for h in head]]
    lines = list(c.lines.select_related('plan', 'property').prefetch_related(
        'plan__items__report_group__reports', 'plan__items__report__report_group'))
    for line in lines:
        rows.append([P(line.property.name if line.property_id else 'All properties of the organization', BOLD),
                     P(line.plan.name), P(fmt_date(line.starts_on or c.starts_on) or 'Start'),
                     M(f'{money(line.amount)}<br/><font size="7" color="#64748b">{line.rooms_label} × {money(line.price)}</font>'
                       if line.plan.per_room else money(line.price), RIGHT), P(f'{line.discount_pct.normalize():f}%' if line.discount_pct else '–', RIGHT)])
    t = Table(rows, colWidths=[52 * mm, 40 * mm, 24 * mm, 36 * mm, 22 * mm], repeatRows=1)
    t.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, 0), BRAND), ('LINEBELOW', (0, 1), (-1, -1), 0.4, LINE),
                           ('VALIGN', (0, 0), (-1, -1), 'TOP')]))
    story.append(t)

    plans = {line.plan_id: line.plan for line in lines}
    if plans:
        story.append(P('2. What each plan includes', H2))
        th = ParagraphStyle('th', parent=SMALL, fontName='Helvetica-Bold', textColor=colors.white)
        for plan in plans.values():
            block = [P(plan.name, BOLD), Spacer(1, 2)]
            groups = _plan_inclusions(plan)
            if groups:
                rows = [[P('Report group', th), P('Reports included', th)]]
                for name, reports, whole in groups:
                    label = M(f'<b>{escape(name)}</b>' + ('' if whole else '<br/><font size="7" color="#64748b">Selected reports only</font>'), BASE)
                    listed = [P(f'• {r}', SMALL) for r in reports] or [P('All reports of the group', SMALL)]
                    rows.append([label, listed])
                t = Table(rows, colWidths=[58 * mm, 116 * mm], repeatRows=1)
                t.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, 0), BRAND), ('LINEBELOW', (0, 1), (-1, -1), 0.4, LINE),
                                       ('VALIGN', (0, 0), (-1, -1), 'TOP')]))
                block.append(t)
            else:
                block.append(P('Reports as agreed.', SMALL))
            features = [x.strip() for x in plan.features.splitlines() if x.strip()]
            if features:
                block += [Spacer(1, 3)] + [P(f'• {f}', SMALL) for f in features]
            story += [KeepTogether(block), Spacer(1, 6)]

    charges = list(c.charges.select_related('property'))
    if charges:
        story.append(P('3. Fees', H2))
        rows = [[P(h, ParagraphStyle('th', parent=SMALL, fontName='Helvetica-Bold', textColor=colors.white))
                 for h in ('Fee', 'Billed', 'Qty', f'Amount ({c.currency})')]]
        for ch in charges:
            rows.append([P(ch.description), P('Once' if ch.billing == Billing.ONE_TIME else 'Every month'),
                         P(f'{ch.quantity.normalize():f}', RIGHT), P(money(ch.amount), RIGHT)])
        t = Table(rows, colWidths=[96 * mm, 30 * mm, 16 * mm, 32 * mm], repeatRows=1)
        t.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, 0), BRAND), ('LINEBELOW', (0, 1), (-1, -1), 0.4, LINE)]))
        story.append(t)

    story.append(P('4. Billing', H2))
    tax_name = seller.get('tax_name') or 'VAT'
    for text in (
        f'Prices are per month. Billing period: {c.get_billing_months_display().lower()}, invoiced '
        f'{c.get_billing_timing_display().lower()}; each invoice covers {_months(c.billing_months)} of the monthly prices.',
        *_totals_text(c),
        f'Payment terms: {c.payment_terms_days} days from the invoice date. Prices exclude {tax_name}, charged at {c.tax_rate.normalize():f}%.',
        f'Term: {c.term_months} months{", renewed automatically for the same term unless ended in writing before its end" if c.auto_renew else ""}.',
        'Properties added or removed during a period are charged for their days in it. One-time fees are invoiced on signature.',
        f'Invoices are sent to {c.billing_email or "the billing contact"}' + (f' (PO {c.purchase_order})' if c.purchase_order else '') + '.',
    ):
        story.append(P(f'• {text}', BASE))
    if c.terms:
        story += [P('5. Terms and conditions', H2), P(c.terms, SMALL)]

    story.append(P('Signatures', H2))
    if c.signed_on:
        signed = (f'Signed for the customer by <b>{escape(c.signed_by_name)}</b>'
                  f'{", " + escape(c.signed_by_title) if c.signed_by_title else ""} on {fmt_date(c.signed_on)}'
                  f'{" (accepted online" + (", IP " + escape(c.signed_ip) if c.signed_ip else "") + ")" if c.signed_via == "online" else ""}.')
        story.append(M(signed, BASE))
    else:
        sig = Table([[P('For the provider', LABEL), P('For the customer', LABEL)],
                     [Spacer(1, 18), Spacer(1, 18)],
                     [P('Name, title, date', SMALL), P(f'{escape(org.signatory_name or "Name")}, title, date', SMALL)]],
                    colWidths=[87 * mm, 87 * mm])
        sig.setStyle(TableStyle([('LINEBELOW', (0, 1), (-1, 1), 0.6, MUTED)]))
        story.append(sig)
    doc.build(story, onFirstPage=_footer(seller, c.number), onLaterPages=_footer(seller, c.number))
    return buf.getvalue()


# ---------------------------------------------------------------------------------------------- statement of account
def statement_pdf(org, st, *, scope_note: str = '') -> bytes:
    """`st`: statement.build(...). One table per currency: opening balance, entries with running balance, closing
    balance, then the ageing of what is still open and the bank details."""
    from .statement import AGEING
    seller = seller_snapshot(BillingSettings.get())
    buf = BytesIO()
    ref = f'Statement {org.code or org.name}'
    doc = _doc(buf, ref)
    period = f'{fmt_date(st.start)} – {fmt_date(st.end)}' if st.start else f'Up to {fmt_date(st.end)}'
    story = [_header(seller, 'STATEMENT', [('Date', fmt_date(st.end)), ('Period', period),
                                           ('Account', org.code or str(org.pk))]), Spacer(1, 10)]
    customer = [P(org.legal_name or org.name, BOLD)] + ([P(org.address, SMALL)] if org.address else []) + \
        ([P(f'TRN: {org.tax_number}', SMALL)] if org.tax_number else [])
    summary = [M(f'<b>{escape(s.currency)} {money(s.closing)}</b> {"owed" if s.closing > 0 else "in credit" if s.closing < 0 else "– settled"}',
                 BASE) for s in st.sections] or [P('No transactions.')]
    story += [_boxes('ACCOUNT', customer, 'BALANCE AT ' + fmt_date(st.end).upper(), summary)]
    if scope_note:
        story += [Spacer(1, 4), P(scope_note, SMALL)]

    th = ParagraphStyle('th', parent=SMALL, fontName='Helvetica-Bold', textColor=colors.white)
    thr = ParagraphStyle('thr', parent=th, alignment=TA_RIGHT)
    for sec in st.sections:
        story.append(P(f'Transactions in {sec.currency}', H2))
        rows = [[P('Date', th), P('Reference', th), P('Description', th), P('Debit', thr), P('Credit', thr), P('Balance', thr)]]
        rows.append([P(fmt_date(st.start) if st.start else ''), P(''), P('Opening balance', BOLD), P(''), P(''), P(money(sec.opening), RIGHT_BOLD)])
        for e in sec.entries:
            rows.append([P(fmt_date(e.on)), P(e.ref), P(e.description, SMALL), P(money(e.debit) if e.debit else '', RIGHT),
                         P(money(e.credit) if e.credit else '', RIGHT), P(money(e.balance), RIGHT)])
        rows.append([P(fmt_date(st.end)), P(''), P('Closing balance', BOLD), P(money(sec.invoiced), RIGHT_BOLD),
                     P(money(sec.received), RIGHT_BOLD), P(money(sec.closing), RIGHT_BOLD)])
        t = Table(rows, colWidths=[21 * mm, 30 * mm, 63 * mm, 20 * mm, 20 * mm, 20 * mm], repeatRows=1)
        t.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, 0), BRAND), ('LINEBELOW', (0, 1), (-1, -2), 0.4, LINE),
                               ('BACKGROUND', (0, 1), (-1, 1), SOFT), ('BACKGROUND', (0, -1), (-1, -1), SOFT),
                               ('LINEABOVE', (0, -1), (-1, -1), 1, BRAND), ('VALIGN', (0, 0), (-1, -1), 'TOP')]))
        story.append(t)
        if any(sec.ageing.values()):
            head = [P(label, thr) for _, label in AGEING] + [P('Open now', thr)]
            vals = [P(money(sec.ageing[k]), RIGHT) for k, _ in AGEING] + [P(money(sum(sec.ageing.values())), RIGHT_BOLD)]
            a = Table([head, vals], colWidths=[29 * mm] * 6)
            a.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, 0), MUTED), ('BOX', (0, 0), (-1, -1), 0.4, LINE)]))
            story += [Spacer(1, 6), KeepTogether([P(f'Open invoices by age ({sec.currency})', LABEL), a])]
    if any(s.closing > 0 for s in st.sections):
        story += [Spacer(1, 10)] + _bank(seller)
    doc.build(story, onFirstPage=_footer(seller, ref), onLaterPages=_footer(seller, ref))
    return buf.getvalue()
