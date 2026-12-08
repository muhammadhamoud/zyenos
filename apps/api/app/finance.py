"""
Site owner only: Finance (account menu). Rules: apps/finance/services.py, the daily run: apps/finance/engine.py.

    GET  finance/overview/                         figures, upcoming billing, overdue, recent invoices
    POST finance/run/                              {"dry_run", "day"}: the billing run now
    GET  finance/settings/   POST                  billing settings (company, bank, tax, numbering, reminders)
    GET  finance/fees/       POST  .../fees/<pk>/ (POST save, DELETE)          the fee price list
    GET  finance/plans/      POST  .../plans/<pk>/ (POST save, DELETE)         plans with their report groups / reports
    GET  finance/contracts/  ?status=&organization=&q=&page=;  POST: new draft {"organization"}
    GET  finance/contracts/<pk>/   POST: save its terms   DELETE: a draft or cancelled one without invoices
    POST finance/contracts/<pk>/lines/ (+ <lid>/ POST save, DELETE end / remove)
    POST finance/contracts/<pk>/charges/ (+ <cid>/ POST save, DELETE)
    POST finance/contracts/<pk>/action/            {"action": send|sign|suspend|resume|end|cancel|renew|bill|reset_link, ...}
    POST finance/contracts/<pk>/signed-file/       multipart "file": the signed copy
    GET  finance/invoices/   ?status=&organization=&q=&page=;  POST: new manual draft
    GET  finance/invoices/<pk>/   POST: save a draft's details
    POST finance/invoices/<pk>/lines/ (+ <lid>/ POST save, DELETE)            drafts only
    POST finance/invoices/<pk>/action/             {"action": issue|send|void|reset_link|remind, ...}
    POST finance/invoices/<pk>/payments/           DELETE finance/payments/<pk>/
    POST finance/invoices/<pk>/credit/
    GET  finance/statement/<org>/  ?from=&to=&view=1       statement of account PDF (one organization)
    GET  finance/export/           ?from=&to=&organization= Excel for the accountant (invoices, lines, payments, credits)
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from django import forms
from django.db.models import Count, Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import timezone
from rest_framework.response import Response

from apps.api.app.paging import page_of
from apps.api.app.report_admin import SiteOwnerView, _errors
from apps.finance import engine, notify, services as S
from apps.finance.models import (ZERO, Billing, BillingEvent, BillingPeriod, BillingSettings, ChargeKind, Contract, Pricing,
                                 ContractCharge, ContractLine, Fee, Invoice, InvoiceLine, Payment, Plan, PlanItem)

PER_PAGE = 50


def _d(d) -> str | None:
    return d.isoformat() if d else None


def _m(v) -> str:
    return str(S.q2(v))


def _date(value) -> date | None:
    try:
        return date.fromisoformat(str(value)) if value else None
    except ValueError:
        return None


def _dec(value, default=ZERO) -> Decimal:
    try:
        return Decimal(str(value)) if value not in (None, '') else default
    except InvalidOperation:
        return default


def _fail(exc) -> Response:
    return Response({'detail': str(exc)}, status=400)


def _choices(choices) -> list:
    return [{'value': v, 'label': l} for v, l in choices]


def _event(e: BillingEvent) -> dict:
    return {'at': e.created_at.isoformat(), 'kind': e.kind, 'message': e.message,
            'user': (e.user.get_full_name() or e.user.email) if e.user_id else ''}


# ---------------------------------------------------------------------------------------------- overview
class OverviewView(SiteOwnerView):
    def get(self, request):
        s = BillingSettings.get()
        today = timezone.localdate()
        month_start = today.replace(day=1)
        mrr: dict = defaultdict(Decimal)
        for line in ContractLine.objects.filter(contract__status=Contract.Status.ACTIVE, is_active=True).select_related('contract', 'plan'):
            if line.ends_on and line.ends_on < today:
                continue
            mrr[line.contract.currency] += line.amount * (1 - line.discount_pct / 100)
        for ch in ContractCharge.objects.filter(contract__status=Contract.Status.ACTIVE, billing=Billing.RECURRING).select_related('contract'):
            mrr[ch.contract.currency] += ch.amount * ch.quantity
        open_inv = Invoice.objects.filter(status__in=Invoice.OPEN)
        overdue = open_inv.filter(due_date__lt=today)

        def per_currency(qs, field_expr):
            out = defaultdict(Decimal)
            for cur, total, paid, cred in qs.values_list('currency').annotate(
                    t=Sum('total'), p=Sum('amount_paid'), c=Sum('amount_credited')).values_list('currency', 't', 'p', 'c'):
                out[cur] += (total or 0) - (paid or 0) - (cred or 0) if field_expr == 'balance' else (total or 0)
            return {k: _m(v) for k, v in out.items()}

        collected = defaultdict(Decimal)
        for cur, amount in Payment.objects.filter(paid_on__gte=month_start).values_list('invoice__currency', 'amount'):
            collected[cur] += amount
        upcoming = []
        for c in (Contract.objects.filter(status__in=Contract.LIVE, next_invoice_on__lte=today + timedelta(days=30))
                  .select_related('organization').order_by('next_invoice_on')[:20]):
            p = S.preview_next(c)
            upcoming.append({'id': c.pk, 'number': c.number, 'organization': c.organization.name, 'on': _d(c.next_invoice_on),
                             'total': _m(p.total), 'currency': c.currency, 'notice_sent': c.notice_sent_for == c.next_invoice_on})
        figures = {'mrr': {k: _m(v) for k, v in mrr.items()}, 'arr': {k: _m(v * 12) for k, v in mrr.items()},
                   'outstanding': per_currency(open_inv, 'balance'), 'overdue': per_currency(overdue, 'balance'),
                   'collected_month': {k: _m(v) for k, v in collected.items()}}
        last_run = BillingEvent.objects.filter(kind='run').first()
        statuses = dict(Contract.objects.values_list('status').annotate(n=Count('id')).values_list('status', 'n'))
        return Response({
            'currency': s.currency,
            **figures, 'converted': _converted(s, figures, today),
            'outstanding_count': open_inv.count(), 'overdue_count': overdue.count(),
            'drafts': Invoice.objects.filter(status=Invoice.Status.DRAFT).count(),
            'contracts': {k: statuses.get(k, 0) for k in Contract.Status.values},
            'upcoming': upcoming,
            'overdue_invoices': [_invoice_row(i) for i in overdue.select_related('organization', 'property').order_by('due_date')[:10]],
            'recent': [_invoice_row(i) for i in Invoice.objects.select_related('organization', 'property').order_by('-id')[:10]],
            'last_run': _event(last_run) if last_run else None,
            'setup_needed': not (s.company_name and (s.iban or s.bank_account_number or s.payment_link)),
        })


def _converted(s: BillingSettings, figures: dict, day: date) -> dict | None:
    """The overview's figures in one currency, through the exchange-rate table chosen in the settings (this month's
    rates, or the table's constant ones). A currency without a rate is left out and named in `missing`."""
    table = s.report_rate_table
    if not table:
        return None
    from apps.planning.exchange.services import rate_for
    rates: dict = {}
    out, missing = {}, set()
    for name, per_cur in figures.items():
        total = ZERO
        for cur, amount in per_cur.items():
            if cur not in rates:
                rates[cur] = rate_for(table, cur, day.year, day.month)
            if rates[cur] is None:
                if Decimal(amount):
                    missing.add(cur)
                continue
            total += Decimal(amount) * rates[cur]
        out[name] = _m(total)
    return {'currency': table.target.code, 'table': table.name, 'month': day.strftime('%b %Y'), **out,
            'missing': sorted(missing)}


class RunView(SiteOwnerView):
    """The billing run now. A dry run (or a small book of contracts) runs here and answers with the result; a large
    one goes to a background job and the bell says when it is done."""
    INLINE_LIMIT = 100

    def post(self, request):
        day = _date(request.data.get('day'))
        dry = bool(request.data.get('dry_run'))
        if dry or Contract.objects.filter(status__in=Contract.LIVE).count() <= self.INLINE_LIMIT:
            r = engine.run_billing(day, dry_run=dry, user=request.user)
            return Response({**r.as_dict(), 'message': r.summary()})
        from apps.jobs.runner import submit
        job, created = submit('finance_billing', {'day': _d(day), 'user_id': request.user.pk}, user=request.user,
                              title='Billing run', dedupe_key='finance_billing', link_url='/app/finance')
        return Response({'job': job.pk, 'message': 'Billing run started: the bell tells you when it is done.' if created
                         else 'A billing run is already going.'})


# ---------------------------------------------------------------------------------------------- settings
class SettingsForm(forms.ModelForm):
    class Meta:
        model = BillingSettings
        exclude = ['created_at', 'updated_at', 'logo']   # the logo has its own upload (LogoView)


def _setting_value(s: BillingSettings, f: str):
    if f == 'report_rate_table':
        return s.report_rate_table_id
    v = getattr(s, f)
    return str(v) if isinstance(v, Decimal) else v


class SettingsView(SiteOwnerView):
    def get(self, request):
        from apps.planning.exchange.models import RateTable
        s = BillingSettings.get()
        form = SettingsForm(instance=s)
        tables = RateTable.objects.select_related('target', 'organization', 'portfolio').order_by('organization__name', '-as_of', 'name')
        return Response({'values': {f: _setting_value(s, f) for f in form.fields},
                         'labels': {f: str(form.fields[f].label) for f in form.fields},
                         'help': {f: str(form.fields[f].help_text) for f in form.fields if form.fields[f].help_text},
                         'choices': {'report_rate_table': [
                             {'value': t.pk, 'label': f'{t.name} → {t.target.code} ({t.portfolio.name if t.portfolio_id else t.organization.name}, '
                                                      f'{t.get_kind_display().lower()}, as of {S.fmt_date(t.as_of)})'} for t in tables]},
                         'logo': _logo_info(s), 'stripe': _stripe_info()})

    def post(self, request):
        s = BillingSettings.get()
        data = {f: request.data.get(f, _setting_value(s, f)) for f in SettingsForm(instance=s).fields}
        form = SettingsForm(data, instance=s)
        if not form.is_valid():
            return _errors(form)
        form.save()
        return Response({'message': 'Billing settings saved.'})


def _stripe_info() -> dict:
    from django.conf import settings as dj
    key = getattr(dj, 'STRIPE_SECRET_KEY', '')
    return {'configured': bool(key), 'test_mode': key.startswith(('sk_test_', 'rk_test_')),
            'webhook': bool(getattr(dj, 'STRIPE_WEBHOOK_SECRET', '')),
            'webhook_url': dj.SITE_URL + reverse('finance:stripe-webhook')}


def _logo_info(s: BillingSettings) -> dict:
    """The logo documents use now, and where it comes from (own upload, the site logo, the built-in mark)."""
    from apps.finance import branding
    own = bool(s.logo and s.logo.storage.exists(s.logo.name))
    url = branding.logo_url()
    return {'url': url, 'own': own, 'source': 'Uploaded here' if own else
            ('The built-in mark' if url.endswith('logo-mark-doc.png') else 'The site logo (Site information)')}


class LogoView(SiteOwnerView):
    """POST a file (multipart, field `file`): the logo on invoices, contracts, statements and finance e-mails.
    DELETE: back to the site logo / built-in mark."""
    def post(self, request):
        f = request.FILES.get('file')
        if not f:
            return _fail('Choose a PNG or JPG file.')
        ext = f.name[f.name.rfind('.'):].lower() if '.' in f.name else ''
        if ext not in ('.png', '.jpg', '.jpeg') or f.size > 2 * 1024 * 1024:
            return _fail('A PNG or JPG of at most 2 MB (a PDF cannot use SVG).')
        try:
            from PIL import Image
            Image.open(f).verify()
            f.seek(0)
        except Exception:
            return _fail('That file is not a readable picture.')
        s = BillingSettings.get()
        if s.logo:
            s.logo.delete(save=False)
        s.logo.save(f'document-logo{ext}', f, save=True)
        return Response({'message': 'Logo saved: new invoices, contracts and statements show it.', 'logo': _logo_info(s)})

    def delete(self, request):
        s = BillingSettings.get()
        if s.logo:
            s.logo.delete(save=True)
        return Response({'message': 'Logo removed.', 'logo': _logo_info(s)})


# ---------------------------------------------------------------------------------------------- fees
class OptionalOrderForm(forms.ModelForm):
    """Order and the numbers with a default may be left out; booleans missing from JSON are False."""
    OPTIONAL = ('sort_order', 'trial_days', 'min_term_months', 'setup_fee', 'integration_fee', 'quantity',
                'discount_pct', 'tax_rate')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in self.OPTIONAL:
            if name in self.fields:
                self.fields[name].required = False

    def clean(self):
        data = super().clean()
        for name in self.OPTIONAL:
            if name in self.fields and data.get(name) in (None, ''):
                data[name] = self.instance._meta.get_field(name).get_default()
        return data


class FeeForm(OptionalOrderForm):
    class Meta:
        model = Fee
        fields = ['code', 'name', 'description', 'kind', 'billing', 'amount', 'currency', 'taxable', 'per_property',
                  'sort_order', 'is_active']

    def clean_code(self):
        return (self.cleaned_data['code'] or '').strip().upper()


def _fee(f: Fee) -> dict:
    return {'id': f.pk, 'code': f.code, 'name': f.name, 'description': f.description, 'kind': f.kind,
            'kind_label': f.get_kind_display(), 'billing': f.billing, 'billing_label': f.get_billing_display(),
            'amount': _m(f.amount), 'currency': f.currency, 'taxable': f.taxable, 'per_property': f.per_property,
            'sort_order': f.sort_order, 'is_active': f.is_active}


class FeesView(SiteOwnerView):
    def get(self, request):
        return Response({'fees': [_fee(f) for f in Fee.objects.all()], 'kinds': _choices(ChargeKind.choices),
                         'billings': _choices(Billing.choices), 'currency': BillingSettings.get().currency})

    def post(self, request, pk=None):
        fee = get_object_or_404(Fee, pk=pk) if pk else None
        form = FeeForm(request.data, instance=fee)
        if not form.is_valid():
            return _errors(form)
        f = form.save()
        return Response({'id': f.pk, 'message': f'Fee "{f.name}" saved.'})

    def delete(self, request, pk):
        f = get_object_or_404(Fee, pk=pk)
        f.delete()   # contract charges keep their own copy (description, amount)
        return Response({'message': f'Fee "{f.name}" deleted.'})


# ---------------------------------------------------------------------------------------------- plans
class PlanForm(OptionalOrderForm):
    class Meta:
        model = Plan
        fields = ['code', 'name', 'description', 'features', 'billing_months', 'pricing', 'price', 'currency', 'setup_fee',
                  'integration_fee', 'trial_days', 'min_term_months', 'sort_order', 'is_active']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['pricing'].required = False

    def clean_code(self):
        return (self.cleaned_data['code'] or '').strip().upper()

    def clean_pricing(self):
        return self.cleaned_data.get('pricing') or Pricing.PROPERTY


def _plan(p: Plan, counts=None) -> dict:
    items = list(p.items.all())
    return {'id': p.pk, 'code': p.code, 'name': p.name, 'description': p.description, 'features': p.features,
            'billing_months': p.billing_months, 'billing_label': p.get_billing_months_display(), 'price': _m(p.price),
            'pricing': p.pricing, 'pricing_label': p.get_pricing_display(), 'unit': p.unit,
            'monthly': _m(p.monthly_price), 'currency': p.currency, 'setup_fee': _m(p.setup_fee),
            'integration_fee': _m(p.integration_fee), 'trial_days': p.trial_days, 'min_term_months': p.min_term_months,
            'sort_order': p.sort_order, 'is_active': p.is_active,
            'groups': [i.report_group_id for i in items if i.report_group_id],
            'reports': [i.report_id for i in items if i.report_id],
            'items': [str(i) for i in items], 'subscriptions': (counts or {}).get(p.pk, 0)}


class PlansView(SiteOwnerView):
    def get(self, request):
        from apps.powerbi.embedded.models import PowerBIReport, ReportGroup
        counts = dict(ContractLine.objects.filter(is_active=True, contract__status__in=Contract.LIVE)
                      .values_list('plan').annotate(n=Count('id')).values_list('plan', 'n'))
        return Response({
            'plans': [_plan(p, counts) for p in Plan.objects.prefetch_related('items__report_group', 'items__report')],
            'groups': [{'id': g.pk, 'name': g.name, 'icon': g.icon or 'fa-folder', 'color': (g.color or 'sky').strip(),
                        'reports': [{'id': r.pk, 'name': r.name} for r in g.reports.order_by('sort_order', 'name')]}
                       for g in ReportGroup.objects.order_by('sort_order', 'name').prefetch_related('reports')],
            'periods': _choices(BillingPeriod.choices), 'pricings': _choices(Pricing.choices), 'currency': BillingSettings.get().currency,
            'single_reports': PowerBIReport.objects.count(),
        })

    def post(self, request, pk=None):
        from apps.powerbi.embedded.models import PowerBIReport, ReportGroup
        plan = get_object_or_404(Plan, pk=pk) if pk else None
        form = PlanForm(request.data, instance=plan)
        if not form.is_valid():
            return _errors(form)
        p = form.save()
        groups = set(ReportGroup.objects.filter(pk__in=request.data.get('groups') or []).values_list('pk', flat=True))
        reports = set(PowerBIReport.objects.filter(pk__in=request.data.get('reports') or []).exclude(
            report_group_id__in=groups).values_list('pk', flat=True))   # a report inside a chosen group is already in
        p.items.exclude(report_group_id__in=groups, report__isnull=True).exclude(report_id__in=reports, report_group__isnull=True).delete()
        have_g = set(p.items.filter(report_group__isnull=False).values_list('report_group_id', flat=True))
        have_r = set(p.items.filter(report__isnull=False).values_list('report_id', flat=True))
        PlanItem.objects.bulk_create([PlanItem(plan=p, report_group_id=g) for g in groups - have_g]
                                     + [PlanItem(plan=p, report_id=r) for r in reports - have_r])
        live = Contract.objects.filter(status=Contract.Status.ACTIVE, lines__plan=p, lines__is_active=True).distinct()
        if plan is not None:   # what the plan opens changed: the signed contracts follow
            from apps.finance import access
            for c in live:
                access.sync_contract(c)
        n = live.count()
        return Response({'id': p.pk, 'message': f'Plan "{p.name}" saved' + (f'; {n} active contract{"s" if n != 1 else ""} updated.' if plan and n else '.')})

    def delete(self, request, pk):
        p = get_object_or_404(Plan, pk=pk)
        if p.contract_lines.exists():
            return Response({'detail': 'Contracts use this plan: switch it off (Active) instead.'}, status=400)
        p.delete()
        return Response({'message': f'Plan "{p.name}" deleted.'})


# ---------------------------------------------------------------------------------------------- contracts
def _contract_row(c: Contract) -> dict:
    return {'id': c.pk, 'number': c.number, 'title': c.title, 'organization': c.organization.name,
            'organization_id': c.organization_id, 'status': c.status, 'status_label': c.get_status_display(),
            'currency': c.currency, 'billing_label': c.get_billing_months_display(), 'starts_on': _d(c.starts_on),
            'ends_on': _d(c.ends_on), 'next_invoice_on': _d(c.next_invoice_on), 'lines': getattr(c, 'n_lines', None),
            'signed_on': _d(c.signed_on), 'auto_renew': c.auto_renew}


CONTRACT_FIELDS = ['title', 'currency', 'billing_months', 'billing_timing', 'payment_terms_days', 'tax_rate',
                   'invoice_per_property', 'starts_on', 'term_months', 'ends_on', 'auto_renew', 'renewal_uplift_pct', 'billing_name',
                   'billing_email', 'billing_cc', 'billing_address', 'billing_tax_number', 'purchase_order', 'terms', 'notes']
# Once signed, these decide what was agreed and how it is billed: changed by renewing / ending, not by editing.
LOCKED_WHEN_SIGNED = ['currency', 'billing_months', 'billing_timing', 'starts_on', 'term_months', 'tax_rate',
                      'invoice_per_property']


class ContractForm(forms.ModelForm):
    class Meta:
        model = Contract
        fields = CONTRACT_FIELDS


class ContractsView(SiteOwnerView):
    def get(self, request):
        from apps.properties.core.models import Organization
        qs = Contract.objects.select_related('organization').annotate(n_lines=Count('lines', filter=Q(lines__is_active=True)))
        status, org, q = request.GET.get('status') or '', request.GET.get('organization') or '', (request.GET.get('q') or '').strip()
        if status:
            qs = qs.filter(status=status)
        if org:
            qs = qs.filter(organization_id=org)
        if q:
            qs = qs.filter(Q(number__icontains=q) | Q(organization__name__icontains=q) | Q(title__icontains=q))
        items, page = page_of(qs.order_by('-created_at'), request, PER_PAGE)
        return Response({'contracts': [_contract_row(c) for c in items], 'page': page,
                         'statuses': _choices(Contract.Status.choices),
                         'organizations': [{'id': o.pk, 'name': o.name, 'code': o.code, 'properties': o.n}
                                           for o in Organization.objects.annotate(n=Count('properties')).order_by('name')]})

    def post(self, request):
        from apps.properties.core.models import Organization
        org = get_object_or_404(Organization, pk=request.data.get('organization'))
        c = S.new_contract(org, user=request.user, starts_on=_date(request.data.get('starts_on')))
        return Response({'id': c.pk, 'message': f'Contract {c.number} drafted for {org.name}.'})


def _contract_detail(c: Contract) -> dict:
    from apps.powerbi.embedded.models import PowerBIReport  # noqa: F401  (plans name their reports)
    p = S.preview_next(c)
    props = list(c.organization.properties.order_by('name').values('id', 'name', 'code', 'is_active', 'total_rooms'))
    lines = c.lines.select_related('plan', 'property').order_by('-is_active', 'property__name', 'id')
    return {
        **_contract_row(c),
        'values': {f: (str(getattr(c, f)) if isinstance(getattr(c, f), Decimal) else
                       (_d(getattr(c, f)) if isinstance(getattr(c, f), date) else getattr(c, f))) for f in CONTRACT_FIELDS},
        'editable': c.status in Contract.EDITABLE, 'live': c.is_live, 'locked': LOCKED_WHEN_SIGNED if c.is_live else [],
        'signed': {'name': c.signed_by_name, 'title': c.signed_by_title, 'email': c.signed_by_email, 'via': c.signed_via,
                   'ip': c.signed_ip, 'on': _d(c.signed_on), 'file': c.signed_file.url if c.signed_file else ''},
        'end_reason': c.end_reason, 'billed_until': _d(c.billed_until), 'sent_at': _d(c.sent_at),
        'public_url': notify.public_url(c), 'pdf_url': reverse('api-app:finance-contract-pdf', kwargs={'pk': c.pk}),
        'organization_detail': {'id': c.organization_id, 'name': c.organization.name, 'legal_name': c.organization.legal_name,
                                'signatory': c.organization.signatory_name, 'signatory_email': c.organization.signatory_email},
        'properties': props,
        'lines': [{'id': l.pk, 'property': l.property_id, 'property_name': l.property.name if l.property_id else 'Whole organization',
                   'plan': l.plan_id, 'plan_name': l.plan.name, 'price': _m(l.price), 'discount_pct': str(l.discount_pct),
                   'per_room': l.plan.per_room, 'quantity': f'{l.quantity.normalize():f}', 'amount': _m(l.amount),
                   'starts_on': _d(l.starts_on), 'ends_on': _d(l.ends_on), 'free_until': _d(l.free_until),
                   'is_active': l.is_active} for l in lines],
        'charges': [{'id': ch.pk, 'description': ch.description, 'kind': ch.kind, 'kind_label': ch.get_kind_display(),
                     'billing': ch.billing, 'billing_label': ch.get_billing_display(), 'property': ch.property_id,
                     'property_name': ch.property.name if ch.property_id else '', 'quantity': str(ch.quantity),
                     'amount': _m(ch.amount), 'taxable': ch.taxable, 'bill_on': _d(ch.bill_on),
                     'starts_on': _d(ch.starts_on), 'ends_on': _d(ch.ends_on),
                     'invoice': ch.invoice.label if ch.invoice_id else '', 'invoice_id': ch.invoice_id}
                    for ch in c.charges.select_related('property', 'invoice')],
        'totals': {k: (_m(v) if isinstance(v, Decimal) else v) for k, v in S.contract_totals(c).items()},
        'preview': {'period': [_d(p.period[0]), _d(p.period[1])] if p.period else None, 'on': _d(p.invoice_on),
                    'net': _m(p.net), 'total': _m(p.total),
                    'lines': [{'description': d.description, 'detail': d.detail, 'amount': _m(d.amounts()[0])}
                              for lines in p.groups.values() for d in lines]},
        'invoices': [_invoice_row(i) for i in c.invoices.select_related('organization', 'property').order_by('-id')],
        'events': [_event(e) for e in c.events.select_related('user')[:100]],
    }


def _choices_for_contract() -> dict:
    return {
        'plans': [{'id': p.pk, 'name': p.name, 'price': _m(p.price), 'currency': p.currency, 'per_room': p.per_room,
                   'billing_label': p.get_billing_months_display(), 'setup_fee': _m(p.setup_fee),
                   'integration_fee': _m(p.integration_fee), 'trial_days': p.trial_days, 'is_active': p.is_active}
                  for p in Plan.objects.all()],
        'fees': [_fee(f) for f in Fee.objects.filter(is_active=True)],
        'periods': _choices(BillingPeriod.choices), 'timings': _choices(Contract.Timing.choices),
        'kinds': _choices(ChargeKind.choices), 'billings': _choices(Billing.choices),
    }


class ContractView(SiteOwnerView):
    def get(self, request, pk):
        c = get_object_or_404(Contract.objects.select_related('organization'), pk=pk)
        return Response({**_contract_detail(c), 'choices': _choices_for_contract()})

    def post(self, request, pk):
        c = get_object_or_404(Contract, pk=pk)
        if c.status in (Contract.Status.ENDED, Contract.Status.CANCELLED):
            return _fail('This contract is closed.')
        data = {f: request.data.get(f, getattr(c, f)) for f in CONTRACT_FIELDS}
        if c.is_live:   # what was signed stays
            data.update({f: getattr(c, f) for f in LOCKED_WHEN_SIGNED})
        old_months = c.billing_months
        form = ContractForm(data, instance=c)
        if not form.is_valid():
            return _errors(form)
        c = form.save(commit=False)
        if c.starts_on and c.term_months and not c.is_live and 'ends_on' not in request.data:
            c.ends_on = S.term_end(c.starts_on, c.term_months)
        c.updated_by = request.user
        c.save()
        if c.is_live:
            S.refresh_schedule(c)
        S.log('edited', 'Contract details saved.', contract=c, user=request.user)
        if not c.is_live and c.billing_months != old_months:
            n = c.billing_months
            return Response({'message': f'Contract {c.number} saved: invoiced {c.get_billing_months_display().lower()}, '
                                        f'each invoice covers {n} month{"s" if n > 1 else ""} (monthly prices × {n}).'})
        return Response({'message': f'Contract {c.number} saved.'})


    def delete(self, request, pk):
        c = get_object_or_404(Contract, pk=pk)
        try:
            number = S.delete_contract(c, user=request.user)
        except S.FinanceError as exc:
            return _fail(str(exc))
        return Response({'message': f'Contract {number} deleted.'})


class ContractLineView(SiteOwnerView):
    def post(self, request, pk, lid=None):
        from apps.properties.core.models import Property
        c = get_object_or_404(Contract, pk=pk)
        try:
            if lid is None:
                plan = get_object_or_404(Plan, pk=request.data.get('plan'))
                prop = get_object_or_404(Property, pk=request.data['property']) if request.data.get('property') else None
                props = [prop]
                if request.data.get('all_properties'):   # every property of the organization not on this plan yet
                    have = set(c.lines.filter(plan=plan, is_active=True).values_list('property_id', flat=True))
                    props = [p for p in c.organization.properties.filter(is_active=True).order_by('name') if p.pk not in have]
                for p in props:
                    S.add_line(c, plan=plan, property=p, price=request.data.get('price'),
                               discount_pct=_dec(request.data.get('discount_pct')),
                               starts_on=_date(request.data.get('starts_on')),
                               with_fees=bool(request.data.get('with_fees', True)),
                               rooms=request.data.get('rooms') if prop is not None and len(props) == 1 else None, user=request.user)
                return Response({'message': f'{len(props)} subscription{"s" if len(props) != 1 else ""} added.'})
            line = get_object_or_404(ContractLine, pk=lid, contract=c)
            line.price = S.q2(_dec(request.data.get('price'), line.price))
            line.discount_pct = _dec(request.data.get('discount_pct'), line.discount_pct)
            if line.plan.per_room and request.data.get('quantity') not in (None, ''):
                qty = _dec(request.data.get('quantity'), line.quantity)
                if qty <= 0:
                    raise S.FinanceError('Give the number of rooms (more than 0).')
                line.quantity = qty
            if c.status in Contract.EDITABLE or not c.billed_until:
                line.starts_on = _date(request.data.get('starts_on')) if 'starts_on' in request.data else line.starts_on
            line.free_until = _date(request.data.get('free_until')) if 'free_until' in request.data else line.free_until
            line.save()
            rooms = f' per room × {line.quantity.normalize():f} rooms' if line.plan.per_room else ''
            S.log('line_edited', f'{line}: {S.fmt_money(line.price, c.currency)}{rooms} a month, {line.discount_pct}% discount.',
                  contract=c, user=request.user)
            return Response({'message': 'Subscription saved. The next invoice uses the new price.'})
        except S.FinanceError as exc:
            return _fail(exc)

    def delete(self, request, pk, lid):
        c = get_object_or_404(Contract, pk=pk)
        line = get_object_or_404(ContractLine, pk=lid, contract=c)
        S.end_line(line, _date(request.data.get('ends_on')), user=request.user)
        return Response({'message': 'Removed.' if c.status in Contract.EDITABLE else 'Subscription ended.'})


class ChargeForm(OptionalOrderForm):
    class Meta:
        model = ContractCharge
        fields = ['fee', 'property', 'kind', 'billing', 'description', 'quantity', 'amount', 'taxable', 'bill_on',
                  'starts_on', 'ends_on']


class ContractChargeView(SiteOwnerView):
    def post(self, request, pk, cid=None):
        c = get_object_or_404(Contract, pk=pk)
        if c.status in (Contract.Status.ENDED, Contract.Status.CANCELLED):
            return _fail('This contract is closed.')
        ch = get_object_or_404(ContractCharge, pk=cid, contract=c) if cid else None
        if ch and ch.invoice_id:
            return _fail('Already invoiced: give a credit note on the invoice instead.')
        data = dict(request.data.items()) if hasattr(request.data, 'items') else dict(request.data)
        fee = Fee.objects.filter(pk=data.get('fee')).first() if data.get('fee') else None
        if fee and not ch:   # from the price list: its values unless typed
            for k in ('kind', 'billing', 'taxable'):
                data.setdefault(k, getattr(fee, k))
            data.setdefault('description', fee.name)
            if data.get('amount') in (None, ''):
                data['amount'] = fee.amount
        data.setdefault('quantity', 1)
        if data.get('property') and not c.organization.properties.filter(pk=data['property']).exists():
            return _fail('The property belongs to another organization.')
        props = [data.get('property') or None]
        if not ch and fee and fee.per_property and not data.get('property') and data.get('each_property'):
            props = list(c.lines.filter(is_active=True, property__isnull=False).values_list('property_id', flat=True).distinct())
        saved = 0
        for prop in props:
            form = ChargeForm({**data, 'property': prop}, instance=ch)
            if not form.is_valid():
                return _errors(form)
            obj = form.save(commit=False)
            obj.contract = c
            if c.is_live and obj.billing == Billing.ONE_TIME and not obj.bill_on:
                obj.bill_on = S.today()   # signed already: billed on the next run
            if prop and fee and len(props) > 1:
                from apps.properties.core.models import Property
                obj.description = f'{fee.name} – {Property.objects.get(pk=prop).name}'
            obj.save()
            saved += 1
        S.log('charge', f'Fee {"saved" if ch else "added"}: {data.get("description")} ({saved}).', contract=c, user=request.user)
        return Response({'message': f'{saved} fee{"s" if saved != 1 else ""} saved.'})

    def delete(self, request, pk, cid):
        c = get_object_or_404(Contract, pk=pk)
        ch = get_object_or_404(ContractCharge, pk=cid, contract=c)
        if ch.invoice_id:
            return _fail('Already invoiced: give a credit note on the invoice instead.')
        if ch.billing == Billing.RECURRING and c.is_live and c.billed_until:
            ch.ends_on = c.billed_until   # billed so far stays billed; nothing more from now
            ch.save(update_fields=['ends_on', 'updated_at'])
            S.log('charge', f'Fee ended: {ch.description}.', contract=c, user=request.user)
            return Response({'message': 'Fee ended: it is not billed any more.'})
        ch.delete()
        S.log('charge', f'Fee removed: {ch.description}.', contract=c, user=request.user)
        return Response({'message': 'Fee removed.'})


class ContractActionView(SiteOwnerView):
    def post(self, request, pk):
        c = get_object_or_404(Contract, pk=pk)
        a, d, u = request.data.get('action'), request.data, request.user
        try:
            if a == 'send':
                S.send_for_signature(c, user=u)
                msg = f'Sent to {c.billing_email} for signature.'
            elif a == 'sign':
                S.sign_contract(c, name=d.get('name') or '', title=d.get('title') or '', email=d.get('email') or '',
                                signed_on=_date(d.get('signed_on')), via='team', user=u)
                msg = 'Signed: reports are on, fees invoiced and billing started.'
            elif a == 'suspend':
                S.suspend_contract(c, d.get('reason') or 'Suspended by the site team', user=u)
                msg = 'Suspended: reports switched off.'
            elif a == 'resume':
                S.resume_contract(c, user=u)
                msg = 'Resumed: reports switched on.'
            elif a == 'end':
                S.end_contract(c, ends_on=_date(d.get('ends_on')), reason=d.get('reason') or '', user=u)
                msg = 'Contract ended.' if c.status == Contract.Status.ENDED else 'End date set.'
            elif a == 'cancel':
                S.cancel_contract(c, d.get('reason') or '', user=u)
                msg = 'Contract cancelled.'
            elif a == 'renew':
                S.renew_contract(c, int(d.get('months') or 0) or None, user=u, uplift=bool(d.get('uplift')))
                msg = f'Renewed to {S.fmt_date(c.ends_on)}.' + (' Prices raised.' if d.get('uplift') and c.renewal_uplift_pct else '')
            elif a == 'bill':   # invoice what is due now (also one-time fees added after signing)
                if not c.is_live:
                    raise S.FinanceError('Only a signed contract is billed.')
                made = engine.bill_contract(c, upto=S.today(), user=u)
                msg = f'{len(made)} invoice{"s" if len(made) != 1 else ""} made.' if made else 'Nothing is due yet.'
            elif a == 'notice':
                if not c.next_invoice_on:
                    raise S.FinanceError('No upcoming invoice.')
                notify.upcoming_invoice(c.pk)
                msg = 'Upcoming invoice notice sent.'
            elif a == 'reset_link':
                S.reset_link(c)
                msg = 'New public link made: the old one no longer works.'
            else:
                return _fail('Unknown action.')
        except S.FinanceError as exc:
            return _fail(exc)
        return Response({'message': msg})


class ContractFileView(SiteOwnerView):
    def post(self, request, pk):
        c = get_object_or_404(Contract, pk=pk)
        f = request.FILES.get('file')
        if not f:
            return _fail('Choose the signed file.')
        if not f.name.lower().endswith(('.pdf', '.png', '.jpg', '.jpeg')) or f.size > 20 * 1024 * 1024:
            return _fail('A PDF or picture of at most 20 MB.')
        c.signed_file.save(f'{c.number}-signed{f.name[f.name.rfind("."):].lower()}', f, save=True)
        S.log('file', f'Signed copy uploaded ({f.name}).', contract=c, user=request.user)
        return Response({'message': 'Signed copy saved.'})


# ---------------------------------------------------------------------------------------------- invoices
def _invoice_row(i: Invoice) -> dict:
    return {'id': i.pk, 'number': i.label, 'organization': i.organization.name, 'organization_id': i.organization_id,
            'property': i.property.name if i.property_id else '', 'kind': i.kind, 'kind_label': i.get_kind_display(),
            'status': i.display_status, 'issue_date': _d(i.issue_date), 'due_date': _d(i.due_date),
            'currency': i.currency, 'total': _m(i.total), 'balance': _m(i.balance), 'days_overdue': i.days_overdue,
            'viewed': bool(i.first_viewed_at), 'period': [_d(i.period_start), _d(i.period_end)] if i.period_start else None}


INVOICE_FIELDS = ['currency', 'due_date', 'bill_to_name', 'bill_to_address', 'bill_to_tax_number', 'bill_to_email',
                  'bill_to_cc', 'purchase_order', 'notes', 'terms', 'period_start', 'period_end']


class InvoiceForm(forms.ModelForm):
    class Meta:
        model = Invoice
        fields = INVOICE_FIELDS


class InvoicesView(SiteOwnerView):
    STATUSES = [('draft', 'Draft'), ('open', 'Open (issued, not paid)'), ('overdue', 'Overdue'), ('paid', 'Paid'), ('void', 'Void')]

    def get(self, request):
        from apps.properties.core.models import Organization
        qs = Invoice.objects.select_related('organization', 'property')
        status, org, q = request.GET.get('status') or '', request.GET.get('organization') or '', (request.GET.get('q') or '').strip()
        today = timezone.localdate()
        if status == 'open':
            qs = qs.filter(status__in=Invoice.OPEN)
        elif status == 'overdue':
            qs = qs.filter(status__in=Invoice.OPEN, due_date__lt=today)
        elif status:
            qs = qs.filter(status=status)
        if org:
            qs = qs.filter(organization_id=org)
        if q:
            qs = qs.filter(Q(number__icontains=q) | Q(organization__name__icontains=q) | Q(bill_to_name__icontains=q)
                           | Q(property__name__icontains=q))
        items, page = page_of(qs.order_by('-id'), request, PER_PAGE)
        return Response({'invoices': [_invoice_row(i) for i in items], 'page': page, 'statuses': _choices(self.STATUSES),
                         'organizations': [{'id': o.pk, 'name': o.name} for o in Organization.objects.order_by('name')]})

    def post(self, request):
        from apps.properties.core.models import Organization
        org = get_object_or_404(Organization, pk=request.data.get('organization'))
        prop = org.properties.filter(pk=request.data.get('property')).first() if request.data.get('property') else None
        contract = org.contracts.filter(pk=request.data.get('contract')).first() if request.data.get('contract') else None
        inv = S.create_invoice(org, contract=contract, property=prop, user=request.user)
        return Response({'id': inv.pk, 'message': 'Draft invoice created: add its lines, then issue it.'})


def _invoice_detail(i: Invoice) -> dict:
    return {
        **_invoice_row(i),
        'values': {f: (_d(getattr(i, f)) if isinstance(getattr(i, f), date) else getattr(i, f)) for f in INVOICE_FIELDS},
        'raw_status': i.status, 'status_label': i.get_status_display(), 'editable': i.status == Invoice.Status.DRAFT,
        'contract': {'id': i.contract_id, 'number': i.contract.number} if i.contract_id else None,
        'property_id': i.property_id,
        'subtotal': _m(i.subtotal), 'discount_total': _m(i.discount_total), 'tax_total': _m(i.tax_total),
        'amount_paid': _m(i.amount_paid), 'amount_credited': _m(i.amount_credited),
        'sent_at': i.sent_at.isoformat() if i.sent_at else None,
        'first_viewed_at': i.first_viewed_at.isoformat() if i.first_viewed_at else None, 'view_count': i.view_count,
        'reminders_sent': i.reminders_sent, 'void_reason': i.void_reason,
        'public_url': notify.public_url(i) if i.status != Invoice.Status.DRAFT else '',
        'pdf_url': reverse('api-app:finance-invoice-pdf', kwargs={'pk': i.pk}),
        'lines': [{'id': l.pk, 'kind': l.kind, 'description': l.description, 'detail': l.detail, 'quantity': str(l.quantity),
                   'unit_price': _m(l.unit_price), 'discount_pct': str(l.discount_pct), 'tax_rate': str(l.tax_rate),
                   'net': _m(l.net), 'tax': _m(l.tax), 'total': _m(l.total)} for l in i.lines.all()],
        'payments': [{'id': p.pk, 'paid_on': _d(p.paid_on), 'amount': _m(p.amount), 'method': p.get_method_display(),
                      'reference': p.reference, 'notes': p.notes} for p in i.payments.all()],
        'credit_notes': [{'id': c.pk, 'number': c.number, 'issued_on': _d(c.issued_on), 'amount': _m(c.amount),
                          'reason': c.reason, 'pdf_url': reverse('finance:credit-note-pdf', kwargs={'token': c.public_token})}
                         for c in i.credit_notes.all()],
        'events': [_event(e) for e in i.events.select_related('user')[:100]],
        'methods': _choices(Payment.Method.choices), 'kinds': _choices(ChargeKind.choices),
        'tax_rate': str(i.contract.tax_rate if i.contract_id else BillingSettings.get().tax_rate),
        'properties': list(i.organization.properties.order_by('name').values('id', 'name')),
    }


class InvoiceView(SiteOwnerView):
    def get(self, request, pk):
        i = get_object_or_404(Invoice.objects.select_related('organization', 'property', 'contract'), pk=pk)
        return Response(_invoice_detail(i))

    def post(self, request, pk):
        i = get_object_or_404(Invoice, pk=pk)
        if i.status != Invoice.Status.DRAFT:
            return _fail('An issued invoice does not change: void it or give a credit note.')
        form = InvoiceForm({f: request.data.get(f, getattr(i, f)) for f in INVOICE_FIELDS}, instance=i)
        if not form.is_valid():
            return _errors(form)
        i = form.save(commit=False)
        prop = request.data.get('property')
        if 'property' in request.data:
            i.property = i.organization.properties.filter(pk=prop).first() if prop else None
        i.updated_by = request.user
        i.save()
        return Response({'message': 'Draft saved.'})


class InvoiceLineForm(OptionalOrderForm):
    class Meta:
        model = InvoiceLine
        fields = ['kind', 'description', 'detail', 'quantity', 'unit_price', 'discount_pct', 'tax_rate', 'sort_order']


class InvoiceLineView(SiteOwnerView):
    def post(self, request, pk, lid=None):
        i = get_object_or_404(Invoice, pk=pk)
        if i.status != Invoice.Status.DRAFT:
            return _fail('Lines change on drafts only.')
        line = get_object_or_404(InvoiceLine, pk=lid, invoice=i) if lid else None
        data = dict(request.data.items())
        data.setdefault('sort_order', line.sort_order if line else (i.lines.count() + 1) * 10)
        data.setdefault('kind', ChargeKind.OTHER)
        form = InvoiceLineForm(data, instance=line)
        if not form.is_valid():
            return _errors(form)
        obj = form.save(commit=False)
        obj.invoice = i
        S.compute_line(obj)
        obj.save()
        S.recalc(i)
        return Response({'message': 'Line saved.'})

    def delete(self, request, pk, lid):
        i = get_object_or_404(Invoice, pk=pk)
        if i.status != Invoice.Status.DRAFT:
            return _fail('Lines change on drafts only.')
        get_object_or_404(InvoiceLine, pk=lid, invoice=i).delete()
        S.recalc(i)
        return Response({'message': 'Line removed.'})


class InvoiceActionView(SiteOwnerView):
    def post(self, request, pk):
        i = get_object_or_404(Invoice, pk=pk)
        a, d, u = request.data.get('action'), request.data, request.user
        try:
            if a == 'issue':
                i = S.issue_invoice(i, user=u, issue_date=_date(d.get('issue_date')), send=bool(d.get('send', True)))
                msg = f'Issued as {i.number}' + (' and e-mailed.' if d.get('send', True) else '.')
            elif a == 'send':
                if i.status == Invoice.Status.DRAFT:
                    raise S.FinanceError('Issue it first.')
                ok = notify.send_invoice(i, user=u, to=(d.get('to') or '').strip())
                if not ok:
                    raise S.FinanceError('Not sent: no billing e-mail, e-mails switched off in the settings, or the mail server refused it.')
                msg = 'E-mailed.'
            elif a == 'remind':
                if i.status not in Invoice.OPEN:
                    raise S.FinanceError('Only an unpaid invoice gets a reminder.')
                notify.reminder(i.pk, 'overdue' if i.is_overdue else 'before')
                msg = 'Reminder sent.'
            elif a == 'void':
                was_draft = i.status == Invoice.Status.DRAFT
                S.void_invoice(i, d.get('reason') or '', user=u)
                msg = 'Draft deleted.' if was_draft else 'Invoice voided.'
                if was_draft:
                    return Response({'message': msg, 'deleted': True})
            elif a == 'reset_link':
                S.reset_link(i)
                msg = 'New public link made: the old one no longer works.'
            else:
                return _fail('Unknown action.')
        except S.FinanceError as exc:
            return _fail(exc)
        return Response({'message': msg})


class PaymentView(SiteOwnerView):
    def post(self, request, pk):
        i = get_object_or_404(Invoice, pk=pk)
        d = request.data
        method = d.get('method') if d.get('method') in Payment.Method.values else Payment.Method.BANK
        try:
            S.record_payment(i, _dec(d.get('amount')), paid_on=_date(d.get('paid_on')), method=method,
                             reference=d.get('reference') or '', notes=d.get('notes') or '', user=request.user)
        except S.FinanceError as exc:
            return _fail(exc)
        i.refresh_from_db()
        return Response({'message': 'Paid in full.' if i.status == Invoice.Status.PAID else f'Payment recorded; {S.fmt_money(i.balance, i.currency)} still open.'})

    def delete(self, request, pk):
        p = get_object_or_404(Payment, pk=pk)
        S.delete_payment(p, user=request.user)
        return Response({'message': 'Payment removed.'})


class CreditView(SiteOwnerView):
    def post(self, request, pk):
        i = get_object_or_404(Invoice, pk=pk)
        try:
            cn = S.credit_invoice(i, _dec(request.data.get('amount')), request.data.get('reason') or '', user=request.user)
        except S.FinanceError as exc:
            return _fail(exc)
        return Response({'message': f'Credit note {cn.number} issued.'})


# ---------------------------------------------------------------------------------------------- statement and export
XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


def statement_response(org, invoices, request, note: str = '') -> HttpResponse:
    """The statement PDF of `org` over the invoices the reader may see; ?from= (default: from the beginning), ?to=
    (default today), ?view=1 shows it in the browser instead of downloading it."""
    from apps.finance import pdf, statement
    start, end = _date(request.GET.get('from')), _date(request.GET.get('to')) or S.today()
    if start and start > end:
        start, end = end, start
    data = pdf.statement_pdf(org, statement.build(invoices, start, end), scope_note=note)
    resp = HttpResponse(data, content_type='application/pdf')
    disp = 'inline' if request.GET.get('view') == '1' else 'attachment'
    resp['Content-Disposition'] = f'{disp}; filename="statement_{org.code or org.pk}_{end:%Y%m%d}.pdf"'
    resp['Cache-Control'] = 'no-store'
    return resp


def _pdf(data: bytes, name: str, request) -> HttpResponse:
    resp = HttpResponse(data, content_type='application/pdf')
    disp = 'attachment' if request.GET.get('download') == '1' else 'inline'
    resp['Content-Disposition'] = f'{disp}; filename="{name}.pdf"'
    resp['Cache-Control'] = 'no-store'
    return resp


class ContractPdfView(SiteOwnerView):
    """The site team's copy of a contract's PDF, drafts included (the customer link shows sent contracts only)."""
    def get(self, request, pk):
        from apps.finance import pdf
        c = get_object_or_404(Contract, pk=pk)
        return _pdf(pdf.contract_pdf(c), c.number or f'contract-draft-{c.pk}', request)


class InvoicePdfView(SiteOwnerView):
    """The site team's copy of an invoice's PDF, drafts included (a preview before issuing)."""
    def get(self, request, pk):
        from apps.finance import pdf
        i = get_object_or_404(Invoice, pk=pk)
        return _pdf(pdf.invoice_pdf(i), i.number or f'invoice-draft-{i.pk}', request)


class StatementView(SiteOwnerView):
    def get(self, request, org):
        from apps.properties.core.models import Organization
        o = get_object_or_404(Organization, pk=org)
        return statement_response(o, Invoice.objects.filter(organization=o), request)


class ExportView(SiteOwnerView):
    """Excel for the accountant. ?from=&to= (default: this month so far), ?organization= (default: all)."""
    def get(self, request):
        from apps.finance import exports
        from apps.properties.core.models import Organization
        end = _date(request.GET.get('to')) or S.today()
        start = _date(request.GET.get('from')) or end.replace(day=1)
        if start > end:
            start, end = end, start
        org = None
        if request.GET.get('organization'):
            org = get_object_or_404(Organization, pk=request.GET['organization'])
        resp = HttpResponse(exports.workbook(start, end, org), content_type=XLSX)
        resp['Content-Disposition'] = f'attachment; filename="{exports.filename(start, end, org)}"'
        resp['Cache-Control'] = 'no-store'
        return resp
