"""
Billing for customers (account menu *Billing*, Owners and Admins): their contracts, the next invoice of each (the
billing cycle to review), and their invoices with the public view / PDF links. Who sees what: apps/finance/access.py.

    GET /api/app/billing/        ?status=open|paid|all&page=
"""

from __future__ import annotations

from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.api.app.paging import page_of
from apps.api.app.views import AppAPIView
from apps.finance import access, notify, services as S
from apps.finance.models import BillingSettings, Contract, Invoice


def _d(d):
    return d.isoformat() if d else None


class BillingView(AppAPIView):
    PER_PAGE = 25

    def get(self, request):
        if not access.can_view_billing(request.user):
            raise PermissionDenied('Billing is shown to Owners and Admins of an organization or property.')
        invoices = access.visible_invoices(request.user).select_related('organization', 'property', 'contract')
        status = request.GET.get('status') or 'all'
        if status == 'open':
            invoices = invoices.filter(status__in=Invoice.OPEN)
        elif status == 'paid':
            invoices = invoices.filter(status=Invoice.Status.PAID)
        today = timezone.localdate()
        open_all = access.visible_invoices(request.user).filter(status__in=Invoice.OPEN)
        totals: dict = {}
        for inv in open_all:
            t = totals.setdefault(inv.currency, {'open': 0, 'overdue': 0})
            t['open'] += inv.balance
            if inv.due_date and inv.due_date < today:
                t['overdue'] += inv.balance
        items, page = page_of(invoices.order_by('-issue_date', '-id'), request, self.PER_PAGE)
        contracts = []
        for c in access.visible_contracts(request.user).select_related('organization').prefetch_related('lines__plan', 'lines__property'):
            p = S.preview_next(c) if c.is_live or c.status == Contract.Status.SENT else None
            contracts.append({
                'id': c.pk, 'number': c.number, 'title': c.title, 'organization': c.organization.name,
                'status': c.status, 'status_label': c.get_status_display(), 'currency': c.currency,
                'billing_label': c.get_billing_months_display(), 'timing': c.get_billing_timing_display(),
                'payment_terms_days': c.payment_terms_days, 'starts_on': _d(c.starts_on), 'ends_on': _d(c.ends_on),
                'auto_renew': c.auto_renew, 'billing_email': c.billing_email, 'signed_on': _d(c.signed_on),
                'public_url': notify.public_url(c), 'pdf_url': notify.pdf_url(c),
                'subscriptions': [{'property': l.property.name if l.property_id else 'All properties', 'plan': l.plan.name,
                                   'price': str(S.q2(l.price)), 'discount_pct': str(l.discount_pct),
                                   'ends_on': _d(l.ends_on)} for l in c.lines.all() if l.is_active],
                'next': ({'on': _d(p.invoice_on), 'period': [_d(p.period[0]), _d(p.period[1])], 'total': str(p.total)}
                         if p and p.period else None),
            })
        s = BillingSettings.get()
        return Response({
            'contracts': contracts,
            'totals': [{'currency': k, 'open': str(S.q2(v['open'])), 'overdue': str(S.q2(v['overdue']))} for k, v in totals.items()],
            'invoices': [{'id': i.pk, 'number': i.label, 'organization': i.organization.name,
                          'property': i.property.name if i.property_id else '', 'kind': i.get_kind_display(),
                          'status': i.display_status, 'issue_date': _d(i.issue_date), 'due_date': _d(i.due_date),
                          'period': [_d(i.period_start), _d(i.period_end)] if i.period_start else None,
                          'currency': i.currency, 'total': str(i.total), 'balance': str(i.balance),
                          'public_url': notify.public_url(i), 'pdf_url': notify.pdf_url(i)} for i in items],
            'page': page, 'status': status,
            'contact': {'email': s.email, 'phone': s.phone, 'notice_days': s.notice_days},
        })
