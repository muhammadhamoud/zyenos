"""
Public pages, opened from the links in e-mails without signing in. The token in the address is the key: 43 random
characters, unique per invoice / contract, replaced with *New link* on the site owner's page (the old one stops
working). Drafts and cancelled contracts are never shown. Pages are not indexed, not cached and send no referrer.

    /billing/invoice/<token>/              the invoice, printable, with Download PDF
    /billing/invoice/<token>/pdf/          the PDF
    /billing/credit-note/<token>/pdf/      a credit note's PDF
    /billing/contract/<token>/             the contract; while it waits for a signature: the online signing form
    /billing/contract/<token>/pdf/         the PDF
    /billing/invoice/<token>/pay/          POST: start a card payment (Stripe Checkout), redirects to Stripe
    /billing/stripe/webhook/               Stripe's events (signed; no CSRF)
"""

from __future__ import annotations

from django.db.models import F
from django.http import Http404, HttpResponse, HttpResponseRedirect
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from apps.core.common.access import user_is_site_owner

from . import pdf, services, stripe_pay
from .models import BillingSettings, Contract, CreditNote, Invoice


def _private(response):
    response['X-Robots-Tag'] = 'noindex, nofollow'
    # same-origin, not no-referrer: with no-referrer browsers send "Origin: null" on the signing form and the CSRF
    # check refuses it; same-origin still never sends the address (and its token) to another site
    response['Referrer-Policy'] = 'same-origin'
    return response


def _invoice(token) -> Invoice:
    inv = (Invoice.objects.select_related('organization', 'property', 'contract')
           .filter(public_token=token).exclude(status=Invoice.Status.DRAFT).first())
    if not inv:
        raise Http404('This link is not valid any more.')
    return inv


def _contract(token) -> Contract:
    c = (Contract.objects.select_related('organization').filter(public_token=token)
         .exclude(status__in=[Contract.Status.DRAFT, Contract.Status.CANCELLED]).first())
    if not c:
        raise Http404('This link is not valid any more.')
    return c


def _site():
    from apps.core.siteinfo.services import get_site_info
    return get_site_info()


def _logo_url():
    from .branding import logo_url
    return logo_url()


def _pdf_response(data: bytes, name: str, inline: bool) -> HttpResponse:
    r = HttpResponse(data, content_type='application/pdf')
    r['Content-Disposition'] = f'{"inline" if inline else "attachment"}; filename="{name}.pdf"'
    return _private(r)


@never_cache
def invoice_view(request, token):
    inv = _invoice(token)
    if not user_is_site_owner(request.user):   # the site team checking a link is not the customer opening it
        now = timezone.now()
        Invoice.objects.filter(pk=inv.pk).update(view_count=F('view_count') + 1, last_viewed_at=now)
        if not inv.first_viewed_at:
            Invoice.objects.filter(pk=inv.pk, first_viewed_at__isnull=True).update(first_viewed_at=now)
            services.log('viewed', 'Opened by the customer (public link).', invoice=inv, contract=inv.contract)
    card = {}
    if request.GET.get('paid'):          # back from Stripe: record it now if the webhook has not yet
        op = stripe_pay.confirm_session(request.GET['paid'])
        if op is not None and op.invoice_id == inv.pk:
            card = {'paid': op.status == op.Status.PAID, 'waiting': op.status != op.Status.PAID}
            inv.refresh_from_db()
    elif request.GET.get('cancelled'):
        card = {'cancelled': True}
    if request.GET.get('card_error'):
        card['error'] = request.GET['card_error'][:200]
    seller = inv.seller or services.seller_snapshot()
    ctx = {'inv': inv, 'seller': seller, 'site': _site(), 'logo_url': _logo_url(), 'lines': inv.lines.all(), 'payments': inv.payments.all(),
           'credits': inv.credit_notes.all(), 'tax_name': seller.get('tax_name') or 'VAT',
           'title': ('Tax invoice' if inv.tax_total and seller.get('tax_number') else 'Invoice'),
           'can_pay_card': stripe_pay.can_pay(inv), 'card': card}
    return _private(render(request, 'finance/public_invoice.html', ctx))


@never_cache
@require_http_methods(['POST'])
def invoice_pay_view(request, token):
    """Pay by card: a Stripe Checkout Session for the balance, then off to Stripe's payment page."""
    inv = _invoice(token)
    try:
        return HttpResponseRedirect(stripe_pay.start_checkout(inv), status=303)
    except stripe_pay.StripeError as exc:
        from urllib.parse import urlencode
        return redirect(f"{request.path.rsplit('pay/', 1)[0]}?{urlencode({'card_error': str(exc)})}")


@csrf_exempt
@require_http_methods(['POST'])
def stripe_webhook(request):
    """Stripe's events: only signed ones (STRIPE_WEBHOOK_SECRET) are believed."""
    try:
        event = stripe_pay.verify_webhook(request.body, request.META.get('HTTP_STRIPE_SIGNATURE', ''))
    except (stripe_pay.StripeError, ValueError):
        return HttpResponse(status=400)
    return HttpResponse(stripe_pay.handle_event(event))


@never_cache
def invoice_pdf_view(request, token):
    inv = _invoice(token)
    return _pdf_response(pdf.invoice_pdf(inv), inv.label, inline=request.GET.get('view') == '1')


@never_cache
def credit_note_pdf_view(request, token):
    cn = CreditNote.objects.select_related('invoice').filter(public_token=token).first()
    if not cn:
        raise Http404('This link is not valid any more.')
    return _pdf_response(pdf.credit_note_pdf(cn), cn.number, inline=request.GET.get('view') == '1')


@never_cache
@require_http_methods(['GET', 'POST'])
def contract_view(request, token):
    c = _contract(token)
    errors, values = {}, {}
    if request.method == 'POST' and c.status == Contract.Status.SENT:
        values = {k: (request.POST.get(k) or '').strip() for k in ('name', 'title', 'email')}
        if not values['name']:
            errors['name'] = 'Type your full name.'
        if not request.POST.get('agree'):
            errors['agree'] = 'Tick the box to accept the agreement.'
        if not errors:
            try:
                services.sign_contract(c, name=values['name'], title=values['title'], email=values['email'], via='online',
                                       ip=_client_ip(request))
                c.refresh_from_db()
            except services.FinanceError as exc:
                errors['form'] = str(exc)
    lines = list(c.lines.filter(is_active=True).select_related('plan', 'property').prefetch_related(
        'plan__items__report_group', 'plan__items__report'))
    plans = {line.plan_id: line.plan for line in lines}
    preview = services.preview_next(c) if c.status in (Contract.Status.SENT, *Contract.LIVE) else None
    ctx = {'c': c, 'site': _site(), 'logo_url': _logo_url(), 'seller': services.seller_snapshot(), 'lines': lines, 'plans': plans.values(),
           'charges': c.charges.select_related('property'), 'errors': errors, 'values': values,
           'totals_text': pdf._totals_text(c),
           'preview': preview, 'settings': BillingSettings.get(),
           'invoices': c.invoices.exclude(status=Invoice.Status.DRAFT).order_by('-issue_date', '-id')[:24]}
    return _private(render(request, 'finance/public_contract.html', ctx))


@never_cache
def contract_pdf_view(request, token):
    c = _contract(token)
    return _pdf_response(pdf.contract_pdf(c), c.number, inline=request.GET.get('view') == '1')


def _client_ip(request) -> str | None:
    """The signer's address for the record (first X-Forwarded-For hop behind a proxy such as IIS / nginx)."""
    fwd = request.META.get('HTTP_X_FORWARDED_FOR', '')
    ip = (fwd.split(',')[0].strip() if fwd else request.META.get('REMOTE_ADDR')) or None
    import ipaddress
    try:
        return str(ipaddress.ip_address(ip)) if ip else None
    except ValueError:
        return None
