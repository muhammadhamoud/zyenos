"""
Exchange rates for the Angular app (the Django pages exchange:*). Same services and rules as
apps/planning/exchange/views.py: tables of the working scope, one table's grid, details, copy, Excel import, currencies.

    GET  /api/app/exchange/                          tables of the scope, currency use, what a new table may be for
    POST /api/app/exchange/                          {"name", "target", "kind", "owner", "basis", "as_of"}: new table
    GET  /api/app/exchange/<id>/?year=               one table's grid for a year (one column for a constant table)
    POST /api/app/exchange/<id>/grid/                {"year", "values": {"EUR": {"1": "1.0850", ...}}, "add": "GBP"}
    POST /api/app/exchange/<id>/details/             {"name", "basis", "as_of", "target"}
    POST /api/app/exchange/<id>/remove/              {"code": "EUR"}: the currency and all its rates
    POST /api/app/exchange/<id>/delete/              the whole table
    POST /api/app/exchange/<id>/copy/                {"name", "as_of", "mode": "version"|"freeze", "period": "2026-12", "owner"}
    POST /api/app/exchange/<id>/import/              multipart: file (the Excel template back; all or nothing)
    GET  /api/app/exchange/currencies/?q=            every currency
    POST /api/app/exchange/currencies/               {"code", "name", "symbol", "decimals", "is_active"} (site owner)
The Excel template is downloaded from the Django URL (exchange:template), which checks access the same way.
"""

import datetime as dt

from django.db.models import Count, Q
from django.urls import reverse
from rest_framework import status as http
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from apps.api.app.views import AppAPIView
from apps.core.common.access import can_view_dataops
from apps.planning.base import planning_year, planning_years
from apps.planning.exchange import services as svc
from apps.planning.exchange.models import Currency, RateTable


def _date(value, default):
    try:
        return dt.date.fromisoformat(str(value))
    except (TypeError, ValueError):
        return default


def _owners(user):
    return [{'value': v, 'label': label} for v, label, _o in svc.editable_owners(user)]


def _currencies():
    return [{'code': c.code, 'name': c.name, 'symbol': c.symbol} for c in Currency.objects.filter(is_active=True)]


def _usage(scope):
    usage = svc.currency_usage(scope.properties) if scope else {}
    return usage, [{'code': code, 'count': u['count'], 'countries': list(u.get('countries') or [])}
                   for code, u in sorted(usage.items(), key=lambda kv: -kv[1]['count'])]


class ExchangeView(AppAPIView):
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if not can_view_dataops(request.user):
            raise PermissionDenied('You do not have access to Data Management.')

    def scope(self, request):
        from apps.properties.core.scope import get_scope
        return get_scope(request._request)

    def table_of(self, request, pk, *, edit=False) -> RateTable:
        table = svc.visible_tables(request.user).select_related('target', 'organization', 'portfolio').filter(pk=pk).first()
        if table is None:
            raise NotFound('Exchange rate table not found.')
        if edit and not svc.can_edit(request.user, table):
            raise PermissionDenied('You can view this table but not change it: it belongs to a portfolio or organization you do not manage.')
        return table


class ExchangeHomeView(ExchangeView):
    def get(self, request):
        user, scope = request.user, self.scope(request)
        starter = svc.ensure_starter(user, scope)
        tables = list(svc.tables_for_scope(user, scope).select_related('target', 'organization', 'portfolio', 'updated_by')
                      .annotate(rate_count=Count('rates')))
        latest = {}
        for t in tables:                      # ordered by -as_of: the first per target and kind is the latest
            latest.setdefault((t.target_id, t.kind), t.pk)
        _, usage = _usage(scope)
        return Response({
            'scope_label': scope.label if scope else '',
            'starter': ({'name': starter.name} if starter else None),
            'tables': [{
                'id': t.pk, 'name': t.name, 'basis': t.basis, 'is_latest': latest.get((t.target_id, t.kind)) == t.pk,
                'is_sample': t.is_sample, 'editable': svc.can_edit(user, t),
                'owner': {'kind': 'portfolio', 'name': t.portfolio.name} if t.portfolio_id else {'kind': 'organization', 'name': t.organization.name},
                'target': {'code': t.target.code, 'symbol': t.target.symbol}, 'kind': t.kind, 'kind_label': t.get_kind_display(),
                'as_of': t.as_of, 'rate_count': t.rate_count, 'updated_at': t.updated_at,
                'updated_by': (t.updated_by.get_full_name() or t.updated_by.email) if t.updated_by_id else None,
            } for t in tables],
            'usage': usage,
            'owners': _owners(user),
            'default_owner': f'portfolio:{scope.portfolio.pk}' if scope and scope.portfolio else '',
            'currencies': _currencies(),
            'kinds': [{'value': v, 'label': lbl} for v, lbl in RateTable.Kind.choices],
            'can_manage_currencies': svc.can_manage_currencies(user),
            'today': dt.date.today(),
        })

    def post(self, request):
        d = request.data
        try:
            table = svc.create_table(request.user, self.scope(request), name=str(d.get('name') or ''),
                                     target_code=str(d.get('target') or ''), kind=d.get('kind'), owner=str(d.get('owner') or ''),
                                     basis=str(d.get('basis') or ''), as_of=_date(d.get('as_of'), dt.date.today()))
        except svc.RateError as exc:
            return Response({'detail': str(exc)}, status=http.HTTP_400_BAD_REQUEST)
        return Response({'id': table.pk, 'name': table.name}, status=http.HTTP_201_CREATED)


class ExchangeTableView(ExchangeView):
    def get(self, request, pk):
        table = self.table_of(request, pk)
        year = planning_year(request.GET.get('year'))
        usage, _ = _usage(self.scope(request))
        values = svc.grid(table, year)
        months = svc.months_of(table)
        names = dict(Currency.objects.values_list('code', 'name'))
        symbols = dict(Currency.objects.values_list('code', 'symbol'))
        codes = sorted((set(table.source_codes) | set(values)) - {table.target.code},
                       key=lambda c: (-usage.get(c, {}).get('count', 0), c))
        editable = svc.can_edit(request.user, table)
        return Response({
            'table': {'id': table.pk, 'name': table.name, 'basis': table.basis, 'as_of': table.as_of, 'kind': table.kind,
                      'kind_label': table.get_kind_display(), 'is_constant': table.is_constant, 'is_sample': table.is_sample,
                      'target': {'code': table.target.code, 'name': table.target.name, 'symbol': table.target.symbol},
                      'owner': {'kind': 'portfolio', 'name': table.portfolio.name} if table.portfolio_id
                      else {'kind': 'organization', 'name': table.organization.name}},
            'editable': editable, 'year': year, 'years': list(planning_years()), 'months': months,
            'month_labels': ['Rate'] if table.is_constant else svc.MONTHS,
            'rows': [{'code': c, 'name': names.get(c, ''), 'symbol': symbols.get(c, ''),
                      'usage': ({'count': usage[c]['count'], 'countries': list(usage[c].get('countries') or [])} if c in usage else None),
                      'values': [svc.fmt(values.get(c, {}).get(m)) for m in months]} for c in codes],
            'missing': sorted(c for c in usage if c not in codes and c != table.target.code),
            'add_choices': [{'code': c.code, 'name': c.name} for c in
                            Currency.objects.filter(is_active=True).exclude(code__in=[*codes, table.target.code])],
            'owners': _owners(request.user), 'currencies': _currencies(), 'today': dt.date.today(),
            'template_url': reverse('exchange:template', args=[table.pk]),
        })


class ExchangeGridView(ExchangeView):
    def post(self, request, pk):
        table = self.table_of(request, pk, edit=True)
        year = planning_year(request.data.get('year'))
        raw = request.data.get('values') or {}
        values = {code: {int(m): str(v if v is not None else '') for m, v in (row or {}).items() if str(m).isdigit()}
                  for code, row in raw.items()} if isinstance(raw, dict) else {}
        try:
            result = svc.save_grid(table, request.user, year, values, str(request.data.get('add') or ''))
        except svc.RateError as exc:
            return Response({'detail': str(exc)}, status=http.HTTP_400_BAD_REQUEST)
        return Response(result)


class ExchangeDetailsView(ExchangeView):
    def post(self, request, pk):
        table = self.table_of(request, pk, edit=True)
        d = request.data
        warning = svc.update_details(table, request.user, name=d.get('name'), basis=d.get('basis'),
                                     as_of=_date(d.get('as_of'), None), target_code=str(d.get('target') or ''))
        return Response({'warning': warning})


class ExchangeRemoveView(ExchangeView):
    def post(self, request, pk):
        svc.remove_currency(self.table_of(request, pk, edit=True), str(request.data.get('code') or ''))
        return Response({'ok': True})


class ExchangeDeleteView(ExchangeView):
    def post(self, request, pk):
        table = self.table_of(request, pk, edit=True)
        name = table.name
        table.delete()
        return Response({'deleted': name})


class ExchangeCopyView(ExchangeView):
    def post(self, request, pk):
        table = self.table_of(request, pk)
        d = request.data
        name = str(d.get('name') or '').strip()[:120] or f'{table.name} (copy)'
        freeze = None
        if d.get('mode') == 'freeze':
            try:
                y, m = (int(x) for x in str(d.get('period') or '').split('-'))
                freeze = (y, m) if 1 <= m <= 12 else None
            except ValueError:
                freeze = None
            if freeze is None:
                return Response({'detail': 'Choose the month whose rates the constant table should keep.'}, status=http.HTTP_400_BAD_REQUEST)
        owner = d.get('owner') or (None if svc.can_edit(request.user, table) else '')
        try:
            new = svc.copy_table(table, request.user, name=name, as_of=_date(d.get('as_of'), dt.date.today()), freeze=freeze, owner=owner)
        except svc.RateError as exc:
            return Response({'detail': str(exc)}, status=http.HTTP_400_BAD_REQUEST)
        return Response({'id': new.pk, 'name': new.name}, status=http.HTTP_201_CREATED)


class ExchangeImportView(ExchangeView):
    def post(self, request, pk):
        table = self.table_of(request, pk, edit=True)
        upload = request.FILES.get('file')
        if not upload:
            return Response({'detail': 'Choose the Excel file to import.'}, status=http.HTTP_400_BAD_REQUEST)
        try:
            result = svc.import_workbook(table, request.user, upload)
        except svc.RateError as exc:
            return Response({'detail': str(exc)}, status=http.HTTP_400_BAD_REQUEST)
        return Response(result)


class ExchangeCurrenciesView(ExchangeView):
    def get(self, request):
        q = (request.GET.get('q') or '').strip()
        qs = Currency.objects.annotate(tables=Count('rate_tables_to', distinct=True))
        if q:
            qs = qs.filter(Q(code__icontains=q) | Q(name__icontains=q) | Q(symbol__icontains=q))
        return Response({'q': q, 'can_manage': svc.can_manage_currencies(request.user),
                         'items': [{'code': c.code, 'name': c.name, 'symbol': c.symbol, 'decimals': c.decimals,
                                    'is_active': c.is_active, 'tables': c.tables} for c in qs]})

    def post(self, request):
        if not svc.can_manage_currencies(request.user):
            raise PermissionDenied('Only the site owner can add or change currencies.')
        d = request.data
        code = str(d.get('code') or '').strip().upper()
        if not svc.CODE.match(code):
            return Response({'detail': 'A currency code is three letters, e.g. USD.'}, status=http.HTTP_400_BAD_REQUEST)
        name = str(d.get('name') or '').strip()[:80]
        if not name:
            return Response({'detail': 'Give the currency a name.'}, status=http.HTTP_400_BAD_REQUEST)
        try:
            decimals = max(0, min(4, int(d.get('decimals', 2))))
        except (TypeError, ValueError):
            decimals = 2
        cur, created = Currency.objects.update_or_create(code=code, defaults={
            'name': name, 'symbol': str(d.get('symbol') or '').strip()[:10], 'decimals': decimals,
            'is_active': d.get('is_active') in (True, 'true', 'on', '1', 1)})
        return Response({'code': cur.code, 'created': created}, status=http.HTTP_201_CREATED if created else http.HTTP_200_OK)
