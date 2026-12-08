"""
Statement of account for one organization: every issued invoice (debit), payment and credit note (credit) in a date
range, with the opening balance, a running balance and the closing balance, one section per currency, plus the
ageing of what is still open. Used by the PDF (pdf.statement_pdf), Finance (site owner) and Billing (customers,
limited to the invoices they may see: access.visible_invoices).

Drafts and void invoices are left out (a void invoice was never owed); their payments, if any, too.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from .models import ZERO, CreditNote, Invoice, Payment
from .services import q2, today

AGEING = [('current', 'Not yet due'), ('1_30', '1–30 days'), ('31_60', '31–60 days'), ('61_90', '61–90 days'), ('90_plus', 'Over 90 days')]


@dataclass
class Entry:
    on: date
    kind: str          # invoice | credit | payment
    ref: str
    description: str
    debit: Decimal = ZERO
    credit: Decimal = ZERO
    balance: Decimal = ZERO
    token: str = ''


@dataclass
class Section:
    currency: str
    opening: Decimal = ZERO
    entries: list[Entry] = field(default_factory=list)
    ageing: dict = field(default_factory=dict)

    @property
    def invoiced(self) -> Decimal:
        return q2(sum((e.debit for e in self.entries), ZERO))

    @property
    def received(self) -> Decimal:
        return q2(sum((e.credit for e in self.entries), ZERO))

    @property
    def closing(self) -> Decimal:
        return q2(self.opening + self.invoiced - self.received)


@dataclass
class Statement:
    start: date | None
    end: date
    sections: list[Section]


def _bucket(due: date | None, on: date) -> str:
    late = (on - due).days if due else 0
    if late <= 0:
        return 'current'
    return '1_30' if late <= 30 else '31_60' if late <= 60 else '61_90' if late <= 90 else '90_plus'


def build(invoices, start: date | None = None, end: date | None = None) -> Statement:
    """`invoices`: the invoice queryset the reader may see (one organization). `start` None = from the beginning."""
    end = end or today()
    invoices = invoices.exclude(status__in=[Invoice.Status.DRAFT, Invoice.Status.VOID]).filter(issue_date__isnull=False)
    raw: list[tuple[str, Entry]] = []
    for inv in invoices.select_related('property'):
        what = inv.get_kind_display()
        if inv.period_start and inv.period_end:
            what += f', {inv.period_start:%d %b %Y} – {inv.period_end:%d %b %Y}'
        if inv.property_id:
            what += f' ({inv.property.name})'
        raw.append((inv.currency, Entry(inv.issue_date, 'invoice', inv.label, what, debit=inv.total, token=inv.public_token)))
    for p in Payment.objects.filter(invoice__in=invoices).select_related('invoice'):
        raw.append((p.invoice.currency, Entry(p.paid_on, 'payment', p.reference or p.get_method_display(),
                                              f'Payment for {p.invoice.label} ({p.get_method_display().lower()})', credit=p.amount)))
    for cn in CreditNote.objects.filter(invoice__in=invoices).select_related('invoice'):
        raw.append((cn.invoice.currency, Entry(cn.issued_on, 'credit', cn.number, f'Credit note on {cn.invoice.label}: {cn.reason}',
                                               credit=cn.amount, token=cn.public_token)))
    order = {'invoice': 0, 'credit': 1, 'payment': 2}
    raw.sort(key=lambda r: (r[1].on, order[r[1].kind], r[1].ref))

    sections: dict[str, Section] = {}
    for cur, e in raw:
        if e.on > end:
            continue
        sec = sections.setdefault(cur, Section(cur))
        if start and e.on < start:
            sec.opening += e.debit - e.credit
        else:
            sec.entries.append(e)
    for sec in sections.values():
        bal = sec.opening = q2(sec.opening)
        for e in sec.entries:
            bal += e.debit - e.credit
            e.balance = q2(bal)
        sec.ageing = {k: ZERO for k, _ in AGEING}
    # ageing: what is open today (balances as they are now, by how late each invoice is)
    for inv in invoices.filter(status__in=Invoice.OPEN):
        if inv.currency in sections and inv.issue_date <= end:
            sections[inv.currency].ageing[_bucket(inv.due_date, today())] += inv.balance
    return Statement(start, end, [sections[k] for k in sorted(sections)])
