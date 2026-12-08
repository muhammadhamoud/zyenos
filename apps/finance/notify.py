"""
Who hears about billing, and how: a bell notification for the customer's Owners / Admins (access.recipients) and the
site team, and an e-mail to the contract's billing contact (with the invoice PDF attached). Every function takes ids,
because it runs after the transaction commits. E-mails follow BillingSettings.send_emails; a failed e-mail is logged
on the invoice / contract and never undoes the billing.
"""

from __future__ import annotations

import logging
from datetime import timedelta

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone

from . import access
from .models import BillingSettings, Contract, Invoice
from .services import fmt_date, fmt_money, log, preview_next

logger = logging.getLogger(__name__)

CUSTOMER_LINK = '/app/billing'


def public_url(obj) -> str:
    name = 'finance:invoice' if isinstance(obj, Invoice) else 'finance:contract'
    return settings.SITE_URL + reverse(name, kwargs={'token': obj.public_token})


def pdf_url(obj) -> str:
    name = 'finance:invoice-pdf' if isinstance(obj, Invoice) else 'finance:contract-pdf'
    return settings.SITE_URL + reverse(name, kwargs={'token': obj.public_token})


def _bell(users, *, title: str, message: str, link: str, level: str = 'info'):
    from apps.notifications.inbox.models import Notification
    Notification.objects.bulk_create([
        Notification(recipient=u, title=title[:140], message=message, link_url=link[:255], level=level)
        for u in {u.pk: u for u in users if u is not None and u.is_active}.values()])


def _card(inv: Invoice) -> bool:
    from .stripe_pay import can_pay
    return can_pay(inv)


def _logo_url() -> str:
    from .branding import logo_url
    return logo_url(absolute=True)


def _site_team():
    from apps.usermanagement.users.models import User
    return list(User.objects.filter(is_superuser=True, is_active=True))


def _addresses(primary: str, cc: str) -> tuple[list[str], list[str]]:
    to = [primary] if primary else []
    more = [a.strip() for a in (cc or '').replace(';', ',').split(',') if a.strip() and a.strip() != primary]
    return to, more


def _mail(*, to: list[str], cc: list[str], subject: str, heading: str, paragraphs: list[str], rows: list[tuple],
          primary: tuple | None = None, secondary: tuple | None = None, attachment: tuple | None = None) -> bool:
    if not to or not BillingSettings.get().send_emails:
        return False
    from apps.core.siteinfo.services import get_site_info
    site = get_site_info()
    ctx = {'app_name': site.site_name, 'app_slogan': site.slogan, 'heading': heading, 'paragraphs': paragraphs,
           'rows': rows, 'primary_url': primary[1] if primary else '', 'primary_label': primary[0] if primary else '',
           'secondary_url': secondary[1] if secondary else '', 'secondary_label': secondary[0] if secondary else '',
           'billing': BillingSettings.get(), 'logo_url': _logo_url()}
    msg = EmailMultiAlternatives(subject=subject, body=render_to_string('emails/finance.txt', ctx),
                                 from_email=settings.DEFAULT_FROM_EMAIL, to=to, cc=cc, bcc=settings.FINANCE_BCC)
    msg.attach_alternative(render_to_string('emails/finance.html', ctx), 'text/html')
    if attachment:
        msg.attach(*attachment)
    try:
        msg.send()
    except Exception:   # SMTP down: billing goes on, the history says the e-mail failed
        logger.exception('Finance e-mail "%s" to %s failed', subject, to)
        return False
    return True


def _invoice_rows(inv: Invoice) -> list[tuple]:
    rows = [('Invoice', inv.label), ('Amount', fmt_money(inv.total, inv.currency))]
    if inv.balance != inv.total:
        rows.append(('Balance', fmt_money(inv.balance, inv.currency)))
    rows.append(('Due', fmt_date(inv.due_date)))
    if inv.period_start:
        rows.append(('Period', f'{fmt_date(inv.period_start)} – {fmt_date(inv.period_end)}'))
    if inv.property_id:
        rows.append(('Property', inv.property.name))
    return rows


# ---------------------------------------------------------------------------------------------- invoices
def send_invoice(inv: Invoice, *, subject_prefix: str = '', user=None, to: str = '') -> bool:
    """E-mail an invoice with its PDF and public link (also *Send again* on the invoice page)."""
    from .pdf import invoice_pdf
    to_list, cc = _addresses(to or inv.bill_to_email, '' if to else inv.bill_to_cc)
    seller = inv.seller.get('company_name') or 'us'
    ok = _mail(
        to=to_list, cc=cc, subject=f'{subject_prefix}Invoice {inv.label} from {seller}: {fmt_money(inv.balance or inv.total, inv.currency)}',
        heading=f'{subject_prefix}Invoice {inv.label}',
        paragraphs=[f'Hello {inv.bill_to_name},',
                    f'Please find your invoice {inv.label} for {fmt_money(inv.total, inv.currency)}, due on {fmt_date(inv.due_date)}. '
                    'You can view and download it with the button below, no sign-in needed; the PDF is attached as well.']
                   + (['You can also pay it by card on the same page.'] if _card(inv) else []),
        rows=_invoice_rows(inv), primary=('View invoice', public_url(inv)), secondary=('Download PDF', pdf_url(inv)),
        attachment=(f'{inv.label}.pdf', invoice_pdf(inv), 'application/pdf'))
    if ok:
        inv.sent_at = timezone.now()
        inv.save(update_fields=['sent_at', 'updated_at'])
        log('emailed', f'E-mailed to {", ".join(to_list + cc)}.', invoice=inv, contract=inv.contract, user=user)
    elif to_list and BillingSettings.get().send_emails:
        log('email_failed', f'E-mail to {", ".join(to_list)} failed: check the mail settings.', invoice=inv, contract=inv.contract, user=user)
    return ok


def invoice_issued(pk: int) -> None:
    inv = Invoice.objects.select_related('organization', 'property', 'contract').filter(pk=pk).first()
    if not inv:
        return
    _bell(access.recipients(inv.organization, inv.property), title=f'New invoice {inv.label}',
          message=f'{fmt_money(inv.total, inv.currency)} due on {fmt_date(inv.due_date)}. Open Billing to view or download it.',
          link=CUSTOMER_LINK)
    send_invoice(inv)


def invoice_paid(pk: int) -> None:
    inv = Invoice.objects.select_related('organization', 'property').filter(pk=pk).first()
    if not inv:
        return
    _bell(access.recipients(inv.organization, inv.property), title=f'Invoice {inv.label} paid',
          message=f'Thank you: {fmt_money(inv.total, inv.currency)} received in full.', link=CUSTOMER_LINK, level='success')
    to, cc = _addresses(inv.bill_to_email, inv.bill_to_cc)
    _mail(to=to, cc=cc, subject=f'Payment received: invoice {inv.label}', heading='Thank you for your payment',
          paragraphs=[f'Hello {inv.bill_to_name},', f'We have received payment in full for invoice {inv.label}.'],
          rows=[('Invoice', inv.label), ('Paid', fmt_money(inv.amount_paid, inv.currency))],
          primary=('View invoice', public_url(inv)))


def reminder(pk: int, kind: str) -> None:
    """kind 'before': due soon; 'overdue': past its due date."""
    inv = Invoice.objects.select_related('organization', 'property', 'contract').filter(pk=pk).first()
    if not inv:
        return
    today = timezone.localdate()
    if kind == 'before':
        title, text = f'Invoice {inv.label} is due on {fmt_date(inv.due_date)}', 'A friendly reminder that this invoice is due soon.'
    else:
        days = (today - inv.due_date).days
        title, text = f'Invoice {inv.label} is {days} day{"s" if days != 1 else ""} overdue', \
            'Our records show this invoice is still open. If you have already paid, please ignore this message or send us the payment reference.'
    inv.reminders_sent += 1
    inv.last_reminder_on = today
    inv.save(update_fields=['reminders_sent', 'last_reminder_on', 'updated_at'])
    log('reminder', f'Reminder sent ({"due soon" if kind == "before" else "overdue"}).', invoice=inv, contract=inv.contract)
    _bell(access.recipients(inv.organization, inv.property), title=title,
          message=f'{fmt_money(inv.balance, inv.currency)} open. {text}', link=CUSTOMER_LINK,
          level='warning' if kind == 'overdue' else 'info')
    to, cc = _addresses(inv.bill_to_email, inv.bill_to_cc)
    _mail(to=to, cc=cc, subject=f'Reminder: {title}', heading=title, paragraphs=[f'Hello {inv.bill_to_name},', text],
          rows=_invoice_rows(inv), primary=('View and pay', public_url(inv)), secondary=('Download PDF', pdf_url(inv)))


def drafts_to_review(contract_pk: int, n: int) -> None:
    c = Contract.objects.filter(pk=contract_pk).select_related('organization').first()
    if c:
        _bell(_site_team(), title=f'{n} invoice draft{"s" if n != 1 else ""} to review',
              message=f'{c.number} {c.organization.name}: issue them on Finance > Invoices.',
              link='/app/finance/invoices?status=draft')


# ---------------------------------------------------------------------------------------------- contracts
def upcoming_invoice(contract_pk: int) -> None:
    """The customer's review of the next billing cycle, `notice_days` before it is invoiced."""
    c = Contract.objects.filter(pk=contract_pk).select_related('organization').first()
    if not c:
        return
    p = preview_next(c)
    if not p.period:
        return
    n_props = c.lines.filter(is_active=True).count()
    summary = (f'{fmt_money(p.total, c.currency)} for {fmt_date(p.period[0])} – {fmt_date(p.period[1])}'
               f' ({n_props} subscription{"s" if n_props != 1 else ""}).')
    _bell(access.recipients(c.organization), title=f'Your next invoice on {fmt_date(p.invoice_on)}',
          message=f'About {summary} Review your billing cycle and tell us of any change before then.', link=CUSTOMER_LINK)
    to, cc = _addresses(c.billing_email, c.billing_cc)
    rows = [('Billing date', fmt_date(p.invoice_on)), ('Period', f'{fmt_date(p.period[0])} – {fmt_date(p.period[1])}'),
            ('Estimated total', fmt_money(p.total, c.currency)), ('Contract', c.number)]
    _mail(to=to, cc=cc, subject=f'Your next invoice on {fmt_date(p.invoice_on)}', heading='Your upcoming invoice',
          paragraphs=[f'Hello {c.billing_name},',
                      f'Your next invoice will be issued on {fmt_date(p.invoice_on)}. Please review the billing cycle below and '
                      'let us know before then if anything should change (properties, plans, billing contact or PO number).'],
          rows=rows, primary=('View contract', public_url(c)))
    log('notice', f'Upcoming invoice notice sent: {summary}', contract=c)


def renewal_notice(contract_pk: int) -> None:
    """`renewal_notice_days` before the term ends: will it renew (and at what uplift) or end? To the customer's Owners /
    Admins, the billing contact and the site team (who may want to call the customer first)."""
    c = Contract.objects.filter(pk=contract_pk).select_related('organization').first()
    if not c or not c.ends_on:
        return
    end = fmt_date(c.ends_on)
    pct = c.renewal_uplift_pct or 0
    if c.auto_renew:
        title = f'Contract {c.number} renews on {fmt_date(c.ends_on + timedelta(days=1))}'
        text = (f'Your subscription renews automatically for another {c.term_months} months after {end}'
                + (f', with prices {pct.normalize():f}% higher from then on' if pct else ' at the same prices') + '.')
        ask = 'If you want to change or end it, please tell us before that date.'
    else:
        title = f'Contract {c.number} ends on {end}'
        text = f'Your subscription ends on {end} and its reports will then stop.'
        ask = 'To keep them, please tell us before that date and we will renew it.'
    _bell(access.recipients(c.organization), title=title, message=f'{text} {ask}', link=CUSTOMER_LINK)
    _bell(_site_team(), title=title, message=f'{c.organization.name}: {text}', link=f'/app/finance/contracts/{c.pk}')
    to, cc = _addresses(c.billing_email, c.billing_cc)
    rows = [('Contract', c.number), ('Organization', c.organization.name), ('Term ends', end),
            ('After that', 'Renews automatically' if c.auto_renew else 'Ends')]
    if c.auto_renew and pct:
        rows.append(('Price change', f'+{pct.normalize():f}%'))
    _mail(to=to, cc=cc, subject=title, heading=title, paragraphs=[f'Hello {c.billing_name},', text, ask],
          rows=rows, primary=('View contract', public_url(c)))
    log('notice', f'Renewal notice sent: {text}', contract=c)


def contract_sent(pk: int) -> None:
    c = Contract.objects.filter(pk=pk).select_related('organization').first()
    if not c:
        return
    to, cc = _addresses(c.billing_email, c.billing_cc)
    if c.organization.signatory_email and c.organization.signatory_email not in to + cc:
        cc.append(c.organization.signatory_email)
    _mail(to=to, cc=cc, subject=f'Contract {c.number} ready for your signature', heading=f'{c.title}',
          paragraphs=[f'Hello {c.organization.signatory_name or c.billing_name},',
                      'Your agreement is ready. Please review it and sign it online with the button below; '
                      'you can also download it as a PDF.'],
          rows=[('Contract', c.number), ('Organization', c.organization.name)],
          primary=('Review and sign', public_url(c)), secondary=('Download PDF', pdf_url(c)))
    _bell(access.recipients(c.organization), title=f'Contract {c.number} ready to sign',
          message='Your agreement has been sent to your signatory for review and signature.', link=CUSTOMER_LINK)


def contract_signed(pk: int) -> None:
    c = Contract.objects.filter(pk=pk).select_related('organization').first()
    if not c:
        return
    _bell(_site_team(), title=f'Contract {c.number} signed', level='success',
          message=f'{c.organization.name}: signed by {c.signed_by_name}. Reports are on and billing has started.',
          link=f'/app/finance/contracts/{c.pk}')
    _bell(access.recipients(c.organization), title=f'Contract {c.number} signed', level='success',
          message='Thank you. Your reports are now available; invoices will follow the billing cycle on the Billing page.',
          link=CUSTOMER_LINK)
    to, cc = _addresses(c.billing_email, c.billing_cc)
    _mail(to=to, cc=cc, subject=f'Contract {c.number} signed', heading='Welcome aboard',
          paragraphs=[f'Hello {c.billing_name},', 'Thank you for signing. Your reports are now available, and a copy of '
                      'the signed agreement is linked below.'],
          rows=[('Contract', c.number), ('Signed by', c.signed_by_name), ('Signed on', fmt_date(c.signed_on)),
                ('Starts', fmt_date(c.starts_on)), ('Next invoice', fmt_date(c.next_invoice_on) or '–')],
          primary=('View contract', public_url(c)), secondary=('Download PDF', pdf_url(c)))


def contract_status(pk: int, what: str) -> None:
    c = Contract.objects.filter(pk=pk).select_related('organization').first()
    if not c:
        return
    texts = {
        'suspended': ('suspended', 'Your reports are paused until the open invoices are settled.', 'warning'),
        'resumed': ('active again', 'Thank you: your reports are available again.', 'success'),
        'ended': ('ended', 'Your subscription has ended and its reports are no longer available.', 'info'),
    }
    word, text, level = texts[what]
    _bell(access.recipients(c.organization), title=f'Contract {c.number} {word}', message=text, link=CUSTOMER_LINK, level=level)
    to, cc = _addresses(c.billing_email, c.billing_cc)
    _mail(to=to, cc=cc, subject=f'Contract {c.number} {word}', heading=f'Your contract is {word}',
          paragraphs=[f'Hello {c.billing_name},', text], rows=[('Contract', c.number), ('Organization', c.organization.name)],
          primary=('View contract', public_url(c)))
