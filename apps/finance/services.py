"""
The finance rules. Everything that changes a contract or an invoice goes through here, so the site owner's pages,
the public contract link, the daily run (engine.py) and the tests behave the same.

Billing periods follow the contract start: with a start on 15 Jan and quarterly billing the periods are
15 Jan - 14 Apr, 15 Apr - 14 Jul ... (computed from the start each time, so month ends never drift).
In advance: a period is invoiced on its first day. In arrears: on the day after it ends.
Prices are per month: an invoice charges the monthly price times the period's months (yearly: 12).
A property that joins or leaves inside a period, or is still in its free trial, is charged for its days only
(days covered / days in the period). One-time fees are invoiced when the contract is signed (or on their bill_on).
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .models import (ZERO, Billing, BillingEvent, BillingSettings, ChargeKind, Contract, ContractCharge, ContractLine,
                     CreditNote, Invoice, InvoiceLine, NumberSequence, Payment, new_token)

CENT = Decimal('0.01')


class FinanceError(ValueError):
    """A rule refused the change; the message is shown to the user."""


def q2(value) -> Decimal:
    return Decimal(value or 0).quantize(CENT, rounding=ROUND_HALF_UP)


def fmt_money(amount, currency: str) -> str:
    return f'{currency} {q2(amount):,.2f}'


def fmt_date(d) -> str:
    return d.strftime('%d %b %Y').lstrip('0') if d else ''


def today() -> date:
    return timezone.localdate()


# ---------------------------------------------------------------------------------------------- numbers, events
def next_number(prefix: str, when: date | None = None, width: int = 5) -> str:
    """INV-2026-00001: gapless per prefix and year, taken under a row lock (two invoices never share a number)."""
    year = (when or today()).year
    key = f'{prefix}-{year}'
    with transaction.atomic():
        seq, _ = NumberSequence.objects.select_for_update().get_or_create(key=key)
        seq.last += 1
        seq.save(update_fields=['last'])
    return f'{key}-{seq.last:0{width}d}'


def log(kind: str, message: str, *, contract=None, invoice=None, user=None, organization=None):
    org = organization or (invoice.organization if invoice else None) or (contract.organization if contract else None)
    BillingEvent.objects.create(kind=kind, message=message[:500], contract=contract, invoice=invoice,
                                organization=org, user=user if getattr(user, 'pk', None) else None)


# ---------------------------------------------------------------------------------------------- periods
def add_months(d: date, months: int) -> date:
    m = d.month - 1 + months
    y, m = d.year + m // 12, m % 12 + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def period_containing(anchor: date, months: int, day: date) -> tuple[date, date]:
    """The billing period (start, end) that holds `day`, periods counted from `anchor`."""
    if day < anchor:
        return anchor, add_months(anchor, months) - timedelta(days=1)
    n = ((day.year - anchor.year) * 12 + day.month - anchor.month) // months
    start = add_months(anchor, n * months)
    while start > day:
        n -= 1
        start = add_months(anchor, n * months)
    while add_months(anchor, (n + 1) * months) <= day:
        n += 1
        start = add_months(anchor, n * months)
    return start, add_months(anchor, (n + 1) * months) - timedelta(days=1)


def overlap_days(a1: date, a2: date, b1: date | None, b2: date | None) -> int:
    lo = max(a1, b1) if b1 else a1
    hi = min(a2, b2) if b2 else a2
    return max((hi - lo).days + 1, 0)


def next_period(contract: Contract) -> tuple[date, date] | None:
    """The next period to invoice, or None when the contract is not billing (not signed, or past its end)."""
    if contract.status not in Contract.LIVE or not contract.starts_on:
        return None
    start = contract.billed_until + timedelta(days=1) if contract.billed_until else contract.starts_on
    if contract.ends_on and start > contract.ends_on:
        return None
    p_start, p_end = period_containing(contract.starts_on, contract.billing_months, start)
    end = min(p_end, contract.ends_on) if contract.ends_on else p_end
    return start, end


def invoice_date_for(contract: Contract, period: tuple[date, date]) -> date:
    return period[0] if contract.billing_timing == Contract.Timing.ADVANCE else period[1] + timedelta(days=1)


def refresh_schedule(contract: Contract, save: bool = True) -> None:
    """Store when the next invoice is due (lists, notices, the daily run)."""
    period = next_period(contract)
    contract.next_invoice_on = invoice_date_for(contract, period) if period else None
    if save:
        contract.save(update_fields=['next_invoice_on', 'updated_at'])


def term_end(starts_on: date, term_months: int) -> date | None:
    return add_months(starts_on, term_months) - timedelta(days=1) if term_months else None


# ---------------------------------------------------------------------------------------------- line maths
@dataclass
class Draft:
    """An invoice line before it is saved."""
    description: str
    unit_price: Decimal
    quantity: Decimal = Decimal('1')
    kind: str = ChargeKind.OTHER
    detail: str = ''
    property_id: int | None = None
    discount_pct: Decimal = ZERO
    tax_rate: Decimal = ZERO
    contract_line_id: int | None = None
    contract_charge_id: int | None = None

    def amounts(self) -> tuple[Decimal, Decimal, Decimal]:
        gross = q2(Decimal(self.unit_price) * Decimal(self.quantity))
        net = q2(gross * (1 - Decimal(self.discount_pct) / 100))
        tax = q2(net * Decimal(self.tax_rate) / 100)
        return net, tax, net + tax


def compute_line(line: InvoiceLine) -> None:
    d = Draft(line.description, line.unit_price, line.quantity, discount_pct=line.discount_pct, tax_rate=line.tax_rate)
    line.net, line.tax, line.total = d.amounts()


def recalc(invoice: Invoice, save: bool = True) -> Invoice:
    """Totals from the lines (lines keep their own net / tax / total)."""
    lines = list(invoice.lines.all())
    gross = sum((q2(l.unit_price * l.quantity) for l in lines), ZERO)
    net = sum((l.net for l in lines), ZERO)
    invoice.subtotal = q2(gross)
    invoice.discount_total = q2(gross - net)
    invoice.tax_total = q2(sum((l.tax for l in lines), ZERO))
    invoice.total = q2(net + invoice.tax_total)
    if save:
        invoice.save(update_fields=['subtotal', 'discount_total', 'tax_total', 'total', 'updated_at'])
    return invoice


@dataclass
class Preview:
    """What a period would be invoiced: per invoice (key = property id or None), its lines."""
    period: tuple[date, date] | None
    invoice_on: date | None
    groups: dict = field(default_factory=dict)

    @property
    def total(self) -> Decimal:
        return q2(sum((d.amounts()[2] for lines in self.groups.values() for d in lines), ZERO))

    @property
    def net(self) -> Decimal:
        return q2(sum((d.amounts()[0] for lines in self.groups.values() for d in lines), ZERO))


def _period_label(start: date, end: date) -> str:
    return f'{fmt_date(start)} – {fmt_date(end)}'


def period_lines(contract: Contract, start: date, end: date) -> dict:
    """The lines of one billing period, grouped per invoice. Prorated by days where a property, a recurring fee or a
    free trial covers part of the period."""
    full_start, full_end = period_containing(contract.starts_on, contract.billing_months, start)
    days = (full_end - full_start).days + 1
    rate = contract.tax_rate
    out: dict = {}

    def key(prop_id):
        return prop_id if contract.invoice_per_property else None

    for line in contract.lines.filter(is_active=True).select_related('plan', 'property'):
        l_start = line.starts_on or contract.starts_on
        if line.free_until and line.free_until >= l_start:
            l_start = line.free_until + timedelta(days=1)
        covered = overlap_days(start, end, l_start, line.ends_on)
        if not covered:
            continue
        fraction = Decimal(covered) / Decimal(days)
        who = line.property.name if line.property_id else 'All properties'
        detail = _period_label(max(start, l_start), min(end, line.ends_on) if line.ends_on else end)
        if covered < days:
            detail += f' · {covered} of {days} days charged'
            if line.free_until and full_start <= line.free_until and line.free_until + timedelta(days=1) > start:
                detail += f' (free trial to {fmt_date(line.free_until)})'
        months = contract.billing_months   # prices are per month; an invoice covers the period's months
        a_month = fmt_money(line.price, contract.currency) + ' a month'
        times = f' × {months} months' if months > 1 else ''
        per_period = q2(line.price * months)
        if line.plan.per_room:
            detail += f' · {line.quantity.normalize():f} rooms × {a_month} per room{times}'
            # full period: rooms x price per room for the period; part period: one amount (rounding the price per room
            # first would be off by up to half a cent per room)
            unit, qty = (per_period, line.quantity) if covered == days else (q2(line.price * line.quantity * months * fraction), Decimal('1'))
        else:
            if months > 1:
                detail += f' · {a_month}{times}'
            unit, qty = (per_period if covered == days else q2(line.price * months * fraction)), Decimal('1')
        out.setdefault(key(line.property_id), []).append(Draft(
            description=f'{line.plan.name} subscription – {who}', unit_price=unit, quantity=qty,
            kind=ChargeKind.SUBSCRIPTION, detail=detail, property_id=line.property_id,
            discount_pct=line.discount_pct, tax_rate=rate, contract_line_id=line.pk))

    for ch in contract.charges.filter(billing=Billing.RECURRING).select_related('property'):
        covered = overlap_days(start, end, ch.starts_on or contract.starts_on, ch.ends_on)
        if not covered:
            continue
        fraction = Decimal(covered) / Decimal(days)
        months = contract.billing_months
        detail = _period_label(start, end) + (f' · {covered} of {days} days charged' if covered < days else '')
        if months > 1:
            detail += f' · {fmt_money(ch.amount, contract.currency)} a month × {months} months'
        if ch.property_id:
            detail = f'{ch.property.name} · {detail}'
        out.setdefault(key(ch.property_id), []).append(Draft(
            description=ch.description, unit_price=q2(ch.amount * months * fraction), quantity=ch.quantity, kind=ch.kind,
            detail=detail, property_id=ch.property_id, tax_rate=rate if ch.taxable else ZERO,
            contract_charge_id=ch.pk))
    return out


def preview_next(contract: Contract) -> Preview:
    """The next invoice(s) of a contract, without saving: for the contract page and the customer's notice."""
    probe = contract
    if contract.status not in Contract.LIVE:   # a draft: as if it were signed today (or on its start date)
        probe = Contract(**{f.attname: getattr(contract, f.attname) for f in Contract._meta.concrete_fields})
        probe.status = Contract.Status.ACTIVE
        probe.starts_on = contract.starts_on or today()
        probe.ends_on = contract.ends_on or term_end(probe.starts_on, contract.term_months)
    elif not contract.starts_on:
        return Preview(None, None)
    period = next_period(probe)
    if not period:
        return Preview(None, None)
    # the probe has the real contract's id, so its lines and charges are read through it
    return Preview(period, invoice_date_for(probe, period), period_lines(probe, *period))


# ---------------------------------------------------------------------------------------------- invoices
def bill_to_from(contract: Contract | None, organization) -> dict:
    org = organization
    return {
        'bill_to_name': (contract.billing_name if contract and contract.billing_name else (org.legal_name or org.name)),
        'bill_to_address': (contract.billing_address if contract and contract.billing_address else org.address),
        'bill_to_tax_number': (contract.billing_tax_number if contract and contract.billing_tax_number else org.tax_number),
        'bill_to_email': (contract.billing_email if contract and contract.billing_email else (org.contact_email or org.signatory_email)),
        'bill_to_cc': contract.billing_cc if contract else '',
        'purchase_order': contract.purchase_order if contract else '',
    }


def seller_snapshot(s: BillingSettings | None = None) -> dict:
    s = s or BillingSettings.get()
    from apps.core.siteinfo.services import get_site_info
    site = get_site_info()
    return {
        'company_name': s.company_name or site.company_name or site.site_name, 'legal_name': s.legal_name,
        'address': s.address, 'country': s.country, 'tax_number': s.tax_number,
        'registration_number': s.registration_number, 'email': s.email, 'phone': s.phone, 'website': s.website,
        'bank_name': s.bank_name, 'bank_account_name': s.bank_account_name,
        'bank_account_number': s.bank_account_number, 'iban': s.iban, 'swift': s.swift,
        'bank_address': s.bank_address, 'payment_link': s.payment_link, 'tax_name': s.tax_name,
    }


def create_invoice(organization, *, contract=None, property=None, kind=Invoice.Kind.MANUAL, lines=(), user=None,
                   period=None, currency=None) -> Invoice:
    """A draft invoice with these lines (Draft objects)."""
    s = BillingSettings.get()
    inv = Invoice.objects.create(
        organization=organization, contract=contract, property=property, kind=kind,
        currency=currency or (contract.currency if contract else s.currency),
        period_start=period[0] if period else None, period_end=period[1] if period else None,
        notes=s.invoice_notes, terms=s.invoice_terms, created_by=user, updated_by=user,
        **bill_to_from(contract, organization))
    for i, d in enumerate(lines, 1):
        net, tax, total = d.amounts()
        InvoiceLine.objects.create(
            invoice=inv, sort_order=i * 10, kind=d.kind, description=d.description[:255], detail=d.detail[:255],
            property_id=d.property_id, quantity=d.quantity, unit_price=q2(d.unit_price), discount_pct=d.discount_pct,
            tax_rate=d.tax_rate, net=net, tax=tax, total=total, contract_line_id=d.contract_line_id,
            contract_charge_id=d.contract_charge_id)
    recalc(inv)
    log('created', f'Invoice drafted ({inv.get_kind_display().lower()}).', invoice=inv, contract=contract, user=user)
    return inv


@transaction.atomic
def issue_invoice(inv: Invoice, *, user=None, issue_date: date | None = None, send: bool = True) -> Invoice:
    """Give the draft its number and dates, freeze our details on it, and (by default) e-mail it."""
    original, inv = inv, Invoice.objects.select_for_update().get(pk=inv.pk)
    if inv.status != Invoice.Status.DRAFT:
        raise FinanceError('Only a draft can be issued.')
    if not inv.lines.exists():
        raise FinanceError('Add at least one line first.')
    s = BillingSettings.get()
    inv.issue_date = issue_date or today()
    terms = inv.contract.payment_terms_days if inv.contract_id else s.payment_terms_days
    if not inv.due_date or inv.due_date < inv.issue_date:
        inv.due_date = inv.issue_date + timedelta(days=terms)
    inv.number = next_number(s.invoice_prefix, inv.issue_date)
    inv.seller = seller_snapshot(s)
    recalc(inv, save=False)
    inv.status = Invoice.Status.PAID if inv.total <= ZERO else Invoice.Status.ISSUED
    if inv.status == Invoice.Status.PAID:
        inv.paid_at = timezone.now()
    inv.updated_by = user if getattr(user, 'pk', None) else inv.updated_by
    inv.save()
    log('issued', f'Issued {inv.number} for {fmt_money(inv.total, inv.currency)}, due {fmt_date(inv.due_date)}.',
        invoice=inv, contract=inv.contract, user=user)
    if send:
        from . import notify
        transaction.on_commit(lambda: notify.invoice_issued(inv.pk))
    original.refresh_from_db()
    return inv


def void_invoice(inv: Invoice, reason: str, user=None) -> Invoice:
    if inv.status == Invoice.Status.VOID:
        raise FinanceError('Already void.')
    if inv.amount_paid > ZERO:
        raise FinanceError('It has payments: remove them first, or give a credit note instead.')
    with transaction.atomic():
        if inv.status == Invoice.Status.DRAFT:   # a draft is simply deleted; its one-time fees can be billed again
            ContractCharge.objects.filter(invoice=inv).update(invoice=None)
            _rewind(inv)
            log('deleted', f'Draft invoice {inv.pk} deleted: {reason or "no reason given"}.', contract=inv.contract,
                organization=inv.organization, user=user)
            inv.delete()
            return inv
        inv.status = Invoice.Status.VOID
        inv.voided_at = timezone.now()
        inv.void_reason = reason[:255]
        inv.save(update_fields=['status', 'voided_at', 'void_reason', 'updated_at'])
        ContractCharge.objects.filter(invoice=inv).update(invoice=None)
        _rewind(inv)
        log('void', f'Voided: {reason or "no reason given"}.', invoice=inv, contract=inv.contract, user=user)
    return inv


def _rewind(inv: Invoice) -> None:
    """A voided / deleted subscription invoice that was the contract's latest period: bill that period again."""
    c = inv.contract
    if c and inv.kind == Invoice.Kind.SUBSCRIPTION and inv.period_end and c.billed_until == inv.period_end:
        others = c.invoices.filter(kind=Invoice.Kind.SUBSCRIPTION, period_start=inv.period_start).exclude(
            pk=inv.pk).exclude(status=Invoice.Status.VOID)
        if not others.exists():
            c.billed_until = inv.period_start - timedelta(days=1) if inv.period_start > c.starts_on else None
            refresh_schedule(c, save=False)
            c.save(update_fields=['billed_until', 'next_invoice_on', 'updated_at'])


def settle(inv: Invoice) -> Invoice:
    """Paid / credited amounts and the status from the payments and credit notes."""
    inv.amount_paid = q2(sum((p.amount for p in inv.payments.all()), ZERO))
    inv.amount_credited = q2(sum((c.amount for c in inv.credit_notes.all()), ZERO))
    if inv.status in (Invoice.Status.DRAFT, Invoice.Status.VOID):
        inv.save(update_fields=['amount_paid', 'amount_credited', 'updated_at'])
        return inv
    if inv.amount_paid + inv.amount_credited >= inv.total:
        if inv.status != Invoice.Status.PAID:
            inv.paid_at = timezone.now()
        inv.status = Invoice.Status.PAID
    else:
        inv.status = Invoice.Status.PARTIAL if inv.amount_paid + inv.amount_credited > ZERO else Invoice.Status.ISSUED
        inv.paid_at = None
    inv.save(update_fields=['amount_paid', 'amount_credited', 'status', 'paid_at', 'updated_at'])
    return inv


def record_payment(inv: Invoice, amount, *, paid_on=None, method=Payment.Method.BANK, reference='', notes='', user=None) -> Payment:
    amount = q2(amount)
    if inv.status not in Invoice.OPEN:
        raise FinanceError('Payments are recorded on issued, unpaid invoices.')
    if amount <= ZERO:
        raise FinanceError('The amount must be more than zero.')
    if amount > inv.balance:
        raise FinanceError(f'More than the balance ({fmt_money(inv.balance, inv.currency)}).')
    with transaction.atomic():
        p = Payment.objects.create(invoice=inv, amount=amount, paid_on=paid_on or today(), method=method,
                                   reference=reference[:120], notes=notes[:255], created_by=user)
        settle(inv)
        log('payment', f'Payment of {fmt_money(amount, inv.currency)} recorded ({p.get_method_display()}'
            f'{", " + reference if reference else ""}).', invoice=inv, contract=inv.contract, user=user)
        if inv.status == Invoice.Status.PAID:
            log('paid', 'Paid in full.', invoice=inv, contract=inv.contract, user=user)
            _resume_if_clear(inv.contract, user)
    if inv.status == Invoice.Status.PAID:
        from . import notify
        transaction.on_commit(lambda: notify.invoice_paid(inv.pk))
    return p


def delete_payment(p: Payment, user=None) -> None:
    inv = p.invoice
    with transaction.atomic():
        p.delete()
        if inv.status == Invoice.Status.PAID:
            inv.status = Invoice.Status.ISSUED
        settle(inv)
        log('payment_removed', f'Payment of {fmt_money(p.amount, inv.currency)} removed.', invoice=inv,
            contract=inv.contract, user=user)


def credit_invoice(inv: Invoice, amount, reason: str, user=None) -> CreditNote:
    amount = q2(amount)
    if inv.status not in Invoice.OPEN and inv.status != Invoice.Status.PAID:
        raise FinanceError('Credit notes are given on issued invoices.')
    if amount <= ZERO or amount > inv.total - inv.amount_credited:
        raise FinanceError(f'Between 0 and {fmt_money(inv.total - inv.amount_credited, inv.currency)}.')
    if not reason.strip():
        raise FinanceError('Give a reason: it is printed on the credit note.')
    s = BillingSettings.get()
    tax = q2(amount * inv.tax_total / inv.total) if inv.total else ZERO
    with transaction.atomic():
        cn = CreditNote.objects.create(number=next_number(s.credit_note_prefix), invoice=inv, amount=amount, tax=tax,
                                       reason=reason[:255], created_by=user)
        was_paid = inv.status == Invoice.Status.PAID
        settle(inv)
        log('credit', f'Credit note {cn.number}: {fmt_money(amount, inv.currency)} ({reason}).', invoice=inv,
            contract=inv.contract, user=user)
        if not was_paid and inv.status == Invoice.Status.PAID:
            _resume_if_clear(inv.contract, user)
    return cn


# ---------------------------------------------------------------------------------------------- contracts
def new_contract(organization, *, user=None, **fields) -> Contract:
    s = BillingSettings.get()
    org = organization
    defaults = dict(
        currency=s.currency, payment_terms_days=s.payment_terms_days, tax_rate=s.tax_rate, terms=s.contract_terms,
        billing_name=org.legal_name or org.name, billing_email=org.contact_email or org.signatory_email,
        billing_address=org.address, billing_tax_number=org.tax_number,
    )
    defaults.update({k: v for k, v in fields.items() if v is not None})
    c = Contract.objects.create(number=next_number(s.contract_prefix, width=4), organization=org,
                                created_by=user, updated_by=user, **defaults)
    log('created', f'Contract {c.number} drafted.', contract=c, user=user)
    return c


def contract_totals(contract: Contract) -> dict:
    """What the active subscriptions and recurring fees come to, before tax and trials: a month, each invoice (the
    billing period's months) and the whole term."""
    month = ZERO
    for line in contract.lines.filter(is_active=True):
        month += q2(line.amount * (1 - line.discount_pct / 100))
    for ch in contract.charges.filter(billing=Billing.RECURRING):
        month += q2(ch.amount * ch.quantity)
    return {'month': q2(month), 'invoice': q2(month * contract.billing_months),
            'term': q2(month * contract.term_months) if contract.term_months else None,
            'months': contract.billing_months, 'term_months': contract.term_months}


def plan_rooms(contract: Contract, property=None) -> int:
    """The rooms a per-room plan charges for: the property's total rooms, or every active property's for a line that
    covers the whole organization."""
    if property is not None:
        return property.total_rooms or 0
    return sum(contract.organization.properties.filter(is_active=True).values_list('total_rooms', flat=True))


def add_line(contract: Contract, *, plan, property=None, price=None, discount_pct=ZERO, starts_on=None,
             with_fees: bool = True, rooms=None, user=None) -> ContractLine:
    """A property (or the whole organization) on a plan. With `with_fees`, the plan's setup and integration fees are
    added as one-time charges, and its trial as free days. A per-room plan charges `rooms` rooms (default: the
    property's total rooms)."""
    if contract.status in (Contract.Status.ENDED, Contract.Status.CANCELLED):
        raise FinanceError('This contract has ended.')
    if property is not None and property.organization_id != contract.organization_id:
        raise FinanceError('The property belongs to another organization.')
    if contract.lines.filter(property=property, plan=plan, is_active=True).exists():
        raise FinanceError('This property is already on this plan.')
    quantity = Decimal('1')
    if plan.per_room:
        quantity = Decimal(str(rooms)) if rooms not in (None, '') else Decimal(plan_rooms(contract, property))
        if quantity <= 0:
            who = property.name if property is not None else 'this organization'
            raise FinanceError(f'{plan.name} is priced per room: give the number of rooms ({who} has none recorded).')
    if contract.status in Contract.EDITABLE and not contract.lines.exists():
        # the first plan of a draft sets how it is billed (changed on the contract afterwards if needed)
        contract.billing_months, contract.currency = plan.billing_months, plan.currency
        contract.save(update_fields=['billing_months', 'currency', 'updated_at'])
    if price in (None, ''):   # the plan's price a month
        price = plan.price
    start = starts_on or (today() if contract.is_live else None)
    line = ContractLine.objects.create(
        contract=contract, property=property, plan=plan, price=q2(price), quantity=quantity,
        discount_pct=discount_pct or ZERO, starts_on=start,
        free_until=((start or contract.starts_on or today()) + timedelta(days=plan.trial_days - 1)) if plan.trial_days else None)
    if with_fees:
        for kind, amount, label in ((ChargeKind.SETUP, plan.setup_fee, 'Setup fee'),
                                    (ChargeKind.INTEGRATION, plan.integration_fee, 'Integration fee')):
            if amount and amount > ZERO:
                ContractCharge.objects.create(
                    contract=contract, property=property, kind=kind, billing=Billing.ONE_TIME, amount=q2(amount),
                    description=f'{label} – {property.name if property else "organization"} ({plan.name})',
                    bill_on=today() if contract.is_live else None)
    who = property.name if property else 'the whole organization'
    per = f' per room × {quantity.normalize():f} rooms' if plan.per_room else ''
    log('line_added', f'{who} added on {plan.name} at {fmt_money(line.price, contract.currency)}{per} a month.',
        contract=contract, user=user)
    if contract.is_live:
        from . import access
        access.apply_contract(contract)
    return line


def add_new_property(property_obj) -> list[str]:
    """A property just created joins its organization's active contracts: on each plan a contract has property by
    property, from today, at the price most of that plan's lines carry (rooms: the property's own). One-time fees are
    left for the site team. Its reports switch on through add_line. A per-room plan is skipped while the property
    has no rooms recorded. The site team is told either way. Returns what was done, for the log."""
    import logging
    from collections import Counter
    from . import notify
    if not property_obj.is_active:
        return []
    done, skipped = [], []
    for c in Contract.objects.filter(organization_id=property_obj.organization_id, status=Contract.Status.ACTIVE):
        lines = list(c.lines.filter(is_active=True).select_related('plan'))
        whole = {l.plan_id for l in lines if l.property_id is None}   # covered already by an organization-wide line
        by_plan: dict = {}
        for l in lines:
            if l.property_id and l.plan_id not in whole:
                by_plan.setdefault(l.plan_id, []).append(l)
        for plan_lines in by_plan.values():
            plan = plan_lines[0].plan
            price = Counter((l.price, l.discount_pct) for l in plan_lines).most_common(1)[0][0]
            try:
                line = add_line(c, plan=plan, property=property_obj, price=price[0], discount_pct=price[1], with_fees=False)
                n = f' × {line.quantity.normalize():f} rooms' if plan.per_room else ''
                done.append(f'{c.number} on {plan.name} at {fmt_money(line.price, c.currency)}{n} a month')
            except FinanceError as exc:
                skipped.append(f'{c.number} on {plan.name}: {exc}')
            except Exception:   # never stop a property from being created
                logging.getLogger(__name__).exception('Adding property %s to %s failed', property_obj.pk, c.number)
                skipped.append(f'{c.number} on {plan.name}: could not be added, add it by hand')
    if done or skipped:
        msg = (f'{property_obj.name} was created: ' + ('added to ' + '; '.join(done) + '.' if done else 'not added to a contract.')
               + (' Add by hand: ' + '; '.join(skipped) + '.' if skipped else '') + ' One-time fees were not added.')
        transaction.on_commit(lambda: notify._bell(notify._site_team(), title=f'New property: {property_obj.name}',
                                                   message=msg, link='/app/finance/contracts',
                                                   level='warning' if skipped else 'info'))
    return done + skipped


def end_line(line: ContractLine, ends_on: date | None = None, user=None) -> None:
    """Take a property off a contract: it is billed up to ends_on, then its reports are switched off."""
    c = line.contract
    if c.status in Contract.EDITABLE:
        ContractCharge.objects.filter(contract=c, property=line.property, invoice__isnull=True,
                                      billing=Billing.ONE_TIME).delete() if line.property_id else None
        line.delete()
        log('line_removed', f'{line} removed.', contract=c, user=user)
        return
    line.ends_on = ends_on or today()
    line.is_active = line.ends_on >= today()
    line.save(update_fields=['ends_on', 'is_active', 'updated_at'])
    log('line_ended', f'{line} ends on {fmt_date(line.ends_on)}.', contract=c, user=user)
    from . import access
    access.sync_contract(c)


def send_for_signature(contract: Contract, user=None) -> Contract:
    if contract.status not in Contract.EDITABLE:
        raise FinanceError('Only a draft can be sent for signature.')
    _check_ready(contract)
    contract.status = Contract.Status.SENT
    contract.sent_at = timezone.now()
    contract.save(update_fields=['status', 'sent_at', 'updated_at'])
    log('sent', f'Sent for signature to {contract.billing_email or "the customer"}.', contract=contract, user=user)
    from . import notify
    transaction.on_commit(lambda: notify.contract_sent(contract.pk))
    return contract


def _check_ready(contract: Contract) -> None:
    if not contract.lines.filter(is_active=True).exists():
        raise FinanceError('Add at least one property on a plan first.')
    if not contract.billing_email:
        raise FinanceError('Give the billing e-mail first: invoices are sent there.')


@transaction.atomic
def sign_contract(contract: Contract, *, name: str, title: str = '', email: str = '', signed_on: date | None = None,
                  via: str = 'team', ip: str | None = None, user=None) -> Contract:
    """Signed: the reports open, one-time fees are invoiced, and billing starts (the first period at once when it is
    billed in advance and has started)."""
    original = contract
    contract = Contract.objects.select_for_update().get(pk=contract.pk)
    if contract.status not in Contract.EDITABLE:
        raise FinanceError('This contract is not waiting for a signature.')
    if not name.strip():
        raise FinanceError('Give the name of the person who signs.')
    _check_ready(contract)
    signed_on = signed_on or today()
    contract.status = Contract.Status.ACTIVE
    contract.signed_on = signed_on
    contract.signed_by_name, contract.signed_by_title = name.strip()[:160], title.strip()[:120]
    contract.signed_by_email = email.strip()[:254]
    contract.signed_via, contract.signed_ip = via, ip
    contract.starts_on = contract.starts_on or signed_on
    if not contract.ends_on:
        contract.ends_on = term_end(contract.starts_on, contract.term_months)
    contract.save()
    for line in contract.lines.filter(free_until__isnull=False, starts_on__isnull=True):
        line.free_until = contract.starts_on + timedelta(days=line.plan.trial_days - 1)
        line.save(update_fields=['free_until', 'updated_at'])
    by = f'{contract.signed_by_name}{", " + contract.signed_by_title if contract.signed_by_title else ""}'
    log('signed', f'Signed by {by} on {fmt_date(signed_on)} ({"online" if via == "online" else "recorded by the site team"}).',
        contract=contract, user=user)
    from . import access
    access.apply_contract(contract)
    bill_one_time(contract, user=user)
    refresh_schedule(contract)
    from . import engine
    engine.bill_contract(contract, upto=today(), user=user)
    from . import notify
    transaction.on_commit(lambda: notify.contract_signed(contract.pk))
    if original is not contract:
        original.refresh_from_db()   # the caller's copy follows
    return contract


def bill_one_time(contract: Contract, *, on: date | None = None, user=None) -> list[Invoice]:
    """One-time fees that are due (bill_on empty or reached) and not billed yet: one invoice (per property when the
    contract asks for it)."""
    on = on or today()
    due = [c for c in contract.charges.filter(billing=Billing.ONE_TIME, invoice__isnull=True).select_related('property')
           if not c.bill_on or c.bill_on <= on]
    if not due:
        return []
    groups: dict = {}
    for ch in due:
        groups.setdefault(ch.property_id if contract.invoice_per_property else None, []).append(ch)
    s = BillingSettings.get()
    out = []
    for prop_id, charges in groups.items():
        lines = [Draft(description=ch.description, unit_price=ch.amount, quantity=ch.quantity, kind=ch.kind,
                       detail=ch.property.name if ch.property_id else '', property_id=ch.property_id,
                       tax_rate=contract.tax_rate if ch.taxable else ZERO, contract_charge_id=ch.pk) for ch in charges]
        prop = charges[0].property if prop_id else None
        inv = create_invoice(contract.organization, contract=contract, property=prop, kind=Invoice.Kind.ONE_TIME,
                             lines=lines, user=user)
        ContractCharge.objects.filter(pk__in=[c.pk for c in charges]).update(invoice=inv)
        if s.auto_issue:
            issue_invoice(inv, user=user, send=s.send_emails)
        out.append(inv)
    return out


def suspend_contract(contract: Contract, reason: str, user=None) -> Contract:
    if contract.status != Contract.Status.ACTIVE:
        raise FinanceError('Only an active contract can be suspended.')
    contract.status = Contract.Status.SUSPENDED
    contract.suspended_at = timezone.now()
    contract.end_reason = reason[:255]
    contract.save(update_fields=['status', 'suspended_at', 'end_reason', 'updated_at'])
    log('suspended', f'Suspended: {reason}. Reports switched off; billing continues.', contract=contract, user=user)
    from . import access, notify
    access.revoke_contract(contract)
    _pause_properties(contract, user=user)
    transaction.on_commit(lambda: notify.contract_status(contract.pk, 'suspended'))
    return contract


def resume_contract(contract: Contract, user=None) -> Contract:
    if contract.status != Contract.Status.SUSPENDED:
        raise FinanceError('Only a suspended contract can be resumed.')
    contract.status = Contract.Status.ACTIVE
    contract.suspended_at = None
    contract.end_reason = ''
    contract.save(update_fields=['status', 'suspended_at', 'end_reason', 'updated_at'])
    log('resumed', 'Resumed: reports switched on again.', contract=contract, user=user)
    _unpause_properties(contract, user=user)
    from . import access, notify
    access.apply_contract(contract)
    transaction.on_commit(lambda: notify.contract_status(contract.pk, 'resumed'))
    return contract


def _contract_properties(contract: Contract):
    """The properties a contract covers: those on its active lines, or all of the organization's for a line that
    covers the whole organization."""
    from apps.properties.core.models import Property
    lines = contract.lines.filter(is_active=True)
    if lines.filter(property__isnull=True).exists():
        return Property.objects.filter(organization_id=contract.organization_id)
    return Property.objects.filter(pk__in=lines.values('property_id'))


def _pause_properties(contract: Contract, user=None) -> None:
    """Suspended: its properties are switched off (inactive), except one another active contract still covers.
    Remembered on the contract, so resuming switches on only these."""
    others = Contract.objects.filter(organization_id=contract.organization_id, status=Contract.Status.ACTIVE)         .exclude(pk=contract.pk)
    other_lines = ContractLine.objects.filter(contract__in=others, is_active=True)
    if other_lines.filter(property__isnull=True).exists():
        return   # another active contract covers the whole organization
    kept = set(other_lines.values_list('property_id', flat=True))
    props = [p for p in _contract_properties(contract).filter(is_active=True) if p.pk not in kept]
    for p in props:
        p.is_active = False
        p.save(update_fields=['is_active', 'updated_at'])
    contract.paused_properties = [p.pk for p in props]
    contract.save(update_fields=['paused_properties', 'updated_at'])
    if props:
        log('suspended', f'Properties switched off: {", ".join(p.name for p in props)}.', contract=contract, user=user)


def _unpause_properties(contract: Contract, user=None) -> None:
    from apps.properties.core.models import Property
    props = list(Property.objects.filter(pk__in=contract.paused_properties or [], is_active=False))
    for p in props:
        p.is_active = True
        p.save(update_fields=['is_active', 'updated_at'])
    contract.paused_properties = []
    contract.save(update_fields=['paused_properties', 'updated_at'])
    if props:
        log('resumed', f'Properties switched on again: {", ".join(p.name for p in props)}.', contract=contract, user=user)


def delete_contract(contract: Contract, user=None) -> str:
    """Clean-up: a draft or cancelled contract goes for good (with its lines, fees and history). A signed one is ended,
    not deleted, and one that has invoices stays (they are accounting records)."""
    if contract.status not in (Contract.Status.DRAFT, Contract.Status.CANCELLED):
        raise FinanceError('Only a draft or cancelled contract can be deleted. A sent one is cancelled first; '
                           'a signed one is ended.')
    if contract.invoices.exists():
        raise FinanceError('This contract has invoices: it is kept with them.')
    number, org = contract.number, contract.organization
    contract.delete()
    log('deleted', f'Contract {number} deleted.', organization=org, user=user)
    return number


def _resume_if_clear(contract: Contract | None, user=None) -> None:
    """A contract suspended for non-payment opens again once nothing is overdue."""
    if not contract or contract.status != Contract.Status.SUSPENDED or not contract.end_reason.startswith('Overdue'):
        return
    if not contract.invoices.filter(status__in=Invoice.OPEN, due_date__lt=today()).exists():
        resume_contract(contract, user=user)


def end_contract(contract: Contract, *, ends_on: date | None = None, reason: str = '', user=None) -> Contract:
    """End now (or on a date: it stays active until then and is billed up to it). Ending now invoices what is still
    unbilled up to the end first, e.g. the last period of a contract billed in arrears."""
    if contract.status not in Contract.LIVE:
        raise FinanceError('Only a signed contract can be ended.')
    ends_on = ends_on or today()
    contract.ends_on = ends_on
    contract.auto_renew = False
    contract.end_reason = reason[:255]
    contract.save()
    if ends_on <= today():
        # the final invoice: whatever is still unbilled up to the end (an in-arrears contract's last period)
        from .engine import bill_contract
        bill_contract(contract, upto=ends_on + timedelta(days=1), user=user)
        contract.status = Contract.Status.ENDED
        contract.ended_on = ends_on
    contract.save()
    refresh_schedule(contract)
    log('ended' if contract.status == Contract.Status.ENDED else 'end_set',
        f'{"Ended" if contract.status == Contract.Status.ENDED else "Will end"} on {fmt_date(ends_on)}'
        f'{": " + reason if reason else ""}.', contract=contract, user=user)
    if contract.status == Contract.Status.ENDED:
        from . import access, notify
        access.revoke_contract(contract)
        transaction.on_commit(lambda: notify.contract_status(contract.pk, 'ended'))
    return contract


def cancel_contract(contract: Contract, reason: str = '', user=None) -> Contract:
    if contract.status not in Contract.EDITABLE:
        raise FinanceError('A signed contract is ended, not cancelled.')
    contract.status = Contract.Status.CANCELLED
    contract.end_reason = reason[:255]
    contract.save(update_fields=['status', 'end_reason', 'updated_at'])
    log('cancelled', f'Cancelled{": " + reason if reason else ""}.', contract=contract, user=user)
    return contract


def apply_uplift(contract: Contract, from_day: date) -> Decimal:
    """Raise the prices of the subscriptions and recurring fees that carry on past `from_day` by the contract's
    renewal uplift %. Returns the % applied (0: nothing changed). Invoices already issued keep their prices."""
    pct = contract.renewal_uplift_pct or Decimal('0')
    if pct <= 0:
        return Decimal('0')
    factor = 1 + pct / 100
    carry_on = Q(ends_on__isnull=True) | Q(ends_on__gte=from_day)
    for line in contract.lines.filter(carry_on, is_active=True):
        line.price = q2(line.price * factor)
        line.save(update_fields=['price', 'updated_at'])
    for ch in contract.charges.filter(carry_on, billing=Billing.RECURRING):
        ch.amount = q2(ch.amount * factor)
        ch.save(update_fields=['amount', 'updated_at'])
    return pct


def renew_contract(contract: Contract, months: int | None = None, user=None, *, uplift: bool = False) -> Contract:
    """Extend the term by `months` (default: the contract's term). `uplift`: also raise prices by the contract's
    renewal uplift % (the daily run's automatic renewal does; a manual renewal only when asked)."""
    if contract.status not in Contract.LIVE and contract.status != Contract.Status.ENDED:
        raise FinanceError('Only a signed contract can be renewed.')
    months = months or contract.term_months or 12
    base = contract.ends_on or today()
    new_start = base + timedelta(days=1)
    contract.ends_on = add_months(new_start, months) - timedelta(days=1)
    if contract.status == Contract.Status.ENDED:
        contract.status = Contract.Status.ACTIVE
        contract.ended_on = None
        from . import access
        access.apply_contract(contract)
    contract.save()
    raised = apply_uplift(contract, new_start) if uplift else Decimal('0')
    refresh_schedule(contract)
    extra = f' Prices raised by {raised.normalize():f}%.' if raised else ''
    log('renewed', f'Renewed for {months} months, to {fmt_date(contract.ends_on)}.{extra}', contract=contract, user=user)
    return contract


def reset_link(obj) -> None:
    """A new public link (the old one stops working), e.g. after it was sent to the wrong person."""
    obj.public_token = new_token()
    obj.save(update_fields=['public_token', 'updated_at'])
