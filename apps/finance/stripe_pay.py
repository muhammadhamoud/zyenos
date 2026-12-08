"""
Card payments with Stripe Checkout: the customer presses *Pay by card* on the public invoice page, pays on Stripe's
own page (cards, Apple Pay / Google Pay, 3-D Secure) and comes back; the payment is recorded on the invoice.

No Stripe library: the REST API through `requests`, and the webhook signature checked here (HMAC-SHA256), so the
server needs no new package.

Settings (.env):
    STRIPE_SECRET_KEY       sk_live_... / sk_test_...   (empty: card payments are off)
    STRIPE_WEBHOOK_SECRET   whsec_...                   the endpoint secret of  <SITE_URL>/billing/stripe/webhook/

A payment is recorded once, whichever comes first: the webhook (checkout.session.completed, or
async_payment_succeeded) or the customer's return to the invoice page (the session is read back from Stripe), so it
also works where Stripe cannot reach the server (a laptop). OnlinePayment.session_id is unique: never twice.
If the invoice was meanwhile paid in another way, the part above the balance is not recorded, and the site team is
told to refund it in Stripe.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import time
from decimal import ROUND_HALF_UP, Decimal

import requests
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import Invoice, OnlinePayment, Payment

logger = logging.getLogger(__name__)
API = 'https://api.stripe.com/v1'
TIMEOUT = 20
# minor units per currency unit (Stripe): no decimals, or three (the last digit must be 0); others: 100
ZERO_DECIMAL = {'BIF', 'CLP', 'DJF', 'GNF', 'JPY', 'KMF', 'KRW', 'MGA', 'PYG', 'RWF', 'UGX', 'VND', 'VUV', 'XAF', 'XOF', 'XPF'}
THREE_DECIMAL = {'BHD', 'JOD', 'KWD', 'OMR', 'TND'}
WEBHOOK_TOLERANCE = 300   # seconds


class StripeError(Exception):
    pass


def enabled() -> bool:
    """Card payments are on: a secret key is set and the billing settings allow them."""
    from .models import BillingSettings
    return bool(getattr(settings, 'STRIPE_SECRET_KEY', '')) and BillingSettings.get().card_payments


def can_pay(inv: Invoice) -> bool:
    return enabled() and inv.status in Invoice.OPEN and inv.balance > 0


def to_minor(amount: Decimal, currency: str) -> int:
    cur = currency.upper()
    one = Decimal('1')
    if cur in ZERO_DECIMAL:
        return int(amount.quantize(one, ROUND_HALF_UP))
    if cur in THREE_DECIMAL:
        return int((amount * 100).quantize(one, ROUND_HALF_UP)) * 10
    return int((amount * 100).quantize(one, ROUND_HALF_UP))


def from_minor(value: int, currency: str) -> Decimal:
    cur = currency.upper()
    if cur in ZERO_DECIMAL:
        return Decimal(value)
    return (Decimal(value) / (1000 if cur in THREE_DECIMAL else 100)).quantize(Decimal('0.01'))


def _call(method: str, path: str, data: dict | None = None) -> dict:
    try:
        r = requests.request(method, API + path, data=data, auth=(settings.STRIPE_SECRET_KEY, ''), timeout=TIMEOUT)
    except requests.RequestException as exc:
        logger.warning('Stripe %s %s failed: %s', method, path, exc)
        raise StripeError('The card payment page could not be reached. Try again in a moment.') from exc
    body = r.json() if r.content else {}
    if r.status_code >= 400:
        msg = (body.get('error') or {}).get('message') or f'Stripe answered {r.status_code}.'
        logger.warning('Stripe %s %s: %s %s', method, path, r.status_code, msg)
        raise StripeError(msg)
    return body


def start_checkout(inv: Invoice) -> str:
    """A Checkout Session for the invoice's balance; returns the address of Stripe's payment page."""
    from . import notify
    if not can_pay(inv):
        raise StripeError('This invoice cannot be paid by card.')
    amount = inv.balance
    page = notify.public_url(inv)
    data = {
        'mode': 'payment',
        'success_url': page + '?paid={CHECKOUT_SESSION_ID}',
        'cancel_url': page + '?cancelled=1',
        'client_reference_id': str(inv.pk),
        'metadata[invoice_id]': str(inv.pk),
        'metadata[invoice_number]': inv.label,
        'payment_intent_data[metadata][invoice_id]': str(inv.pk),
        'payment_intent_data[metadata][invoice_number]': inv.label,
        'payment_intent_data[description]': f'Invoice {inv.label}',
        'line_items[0][quantity]': '1',
        'line_items[0][price_data][currency]': inv.currency.lower(),
        'line_items[0][price_data][unit_amount]': str(to_minor(amount, inv.currency)),
        'line_items[0][price_data][product_data][name]': f'Invoice {inv.label}',
        'line_items[0][price_data][product_data][description]': inv.organization.name[:200],
    }
    if inv.bill_to_email:
        data['customer_email'] = inv.bill_to_email.split(',')[0].strip()
    s = _call('POST', '/checkout/sessions', data)
    OnlinePayment.objects.create(invoice=inv, provider='stripe', session_id=s['id'], amount=amount, currency=inv.currency)
    return s['url']


def confirm_session(session_id: str) -> OnlinePayment | None:
    """The customer came back from Stripe: read the session and record it if paid (the webhook may not have come)."""
    op = OnlinePayment.objects.filter(session_id=session_id).first()
    if op is None or op.status == OnlinePayment.Status.PAID:
        return op
    try:
        s = _call('GET', f'/checkout/sessions/{session_id}')
    except StripeError:
        return op
    return complete(s)


def complete(session: dict) -> OnlinePayment | None:
    """Record a paid Checkout Session (from the webhook or the return); idempotent."""
    if session.get('payment_status') != 'paid':
        return None
    with transaction.atomic():
        op = OnlinePayment.objects.select_for_update().filter(session_id=session.get('id')).first()
        if op is None or op.status == OnlinePayment.Status.PAID:
            return op
        inv = Invoice.objects.select_for_update().get(pk=op.invoice_id)
        paid = from_minor(int(session.get('amount_total') or 0), (session.get('currency') or inv.currency))
        intent = session.get('payment_intent') or ''
        op.status, op.paid_at, op.payment_intent, op.amount = OnlinePayment.Status.PAID, timezone.now(), intent, paid
        recorded = min(paid, inv.balance) if inv.status in Invoice.OPEN else Decimal('0')
        if recorded > 0:
            from .services import record_payment
            op.payment = record_payment(inv, recorded, method=Payment.Method.CARD, reference=intent or op.session_id,
                                        notes='Paid online by card (Stripe)')
        op.save()
        extra = paid - recorded
    if extra > 0:
        _overpaid(op, extra)
    return op


def _overpaid(op: OnlinePayment, extra: Decimal) -> None:
    from . import notify
    from .services import fmt_money, log
    inv = op.invoice
    msg = (f'A card payment of {fmt_money(op.amount, inv.currency)} for {inv.label} came in after the invoice was '
           f'settled another way: {fmt_money(extra, inv.currency)} was not recorded. Refund it in Stripe '
           f'(payment {op.payment_intent or op.session_id}).')
    log('payment', msg, invoice=inv, contract=inv.contract)
    notify._bell(notify._site_team(), title=f'Refund needed: {inv.label}', message=msg,
                 link=f'/app/finance/invoices/{inv.pk}', level='warning')


def verify_webhook(payload: bytes, header: str) -> dict:
    """The event, if the Stripe-Signature header is right for STRIPE_WEBHOOK_SECRET and recent; else StripeError."""
    secret = getattr(settings, 'STRIPE_WEBHOOK_SECRET', '')
    if not secret:
        raise StripeError('No webhook secret configured.')
    parts = [p.split('=', 1) for p in (header or '').split(',') if '=' in p]
    ts = next((v for k, v in parts if k == 't'), '')
    sigs = [v for k, v in parts if k == 'v1']
    if not ts.isdigit() or not sigs:
        raise StripeError('Bad signature header.')
    if abs(time.time() - int(ts)) > WEBHOOK_TOLERANCE:
        raise StripeError('Signature too old.')
    expected = hmac.new(secret.encode(), f'{ts}.'.encode() + payload, hashlib.sha256).hexdigest()
    if not any(hmac.compare_digest(expected, s) for s in sigs):
        raise StripeError('Signature does not match.')
    return json.loads(payload)


def handle_event(event: dict) -> str:
    kind = event.get('type', '')
    obj = (event.get('data') or {}).get('object') or {}
    if kind in ('checkout.session.completed', 'checkout.session.async_payment_succeeded'):
        op = complete(obj)
        return 'recorded' if op else 'ignored'
    if kind in ('checkout.session.expired', 'checkout.session.async_payment_failed'):
        OnlinePayment.objects.filter(session_id=obj.get('id'), status=OnlinePayment.Status.OPEN).update(
            status=OnlinePayment.Status.FAILED if kind.endswith('failed') else OnlinePayment.Status.EXPIRED)
        return 'closed'
    return 'ignored'
