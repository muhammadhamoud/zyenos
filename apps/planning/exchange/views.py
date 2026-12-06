"""Exchange rate pages (Data Management > Exchange rates): the tables of the working scope, one table's monthly
grid with Excel download and import, and the currency list (changed by the site owner only)."""

from __future__ import annotations

import datetime as dt

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Count, Q
from django.http import Http404, HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.views import View
from django.views.generic import TemplateView

from apps.core.common.access import can_view_dataops, deny_access
from apps.core.common.mixins import BreadcrumbMixin
from apps.planning.base import planning_year, planning_years
from apps.planning.exchange import services as svc
from apps.planning.exchange.models import Currency, RateTable
from apps.properties.core.scope import get_scope


def _crumbs(*tail):
    return [('Dashboard', reverse('analytics:metrics')), ('Data Management', reverse('dataops:dashboard')),
            ('Exchange rates', reverse('exchange:home') if tail else ''), *tail]


class ExchangeAccessMixin(LoginRequiredMixin, BreadcrumbMixin):
    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not can_view_dataops(request.user):
            return deny_access(request, 'You do not have access to Data Management.')
        return super().dispatch(request, *args, **kwargs)


class TableMixin(ExchangeAccessMixin):
    """The table in the URL, if the user can see it; `self.editable` says whether they may change it."""

    def get_table(self) -> RateTable:
        table = svc.visible_tables(self.request.user).filter(pk=self.kwargs['pk']).first()
        if table is None:
            raise Http404('Exchange rate table not found.')
        self.editable = svc.can_edit(self.request.user, table)
        return table

    def refuse(self, table):
        messages.error(self.request, 'You can view this table but not change it: it belongs to a portfolio or organization you do not manage.')
        return redirect('exchange:table', pk=table.pk)


def _parse_date(value, default):
    try:
        return dt.date.fromisoformat(str(value))
    except (TypeError, ValueError):
        return default


class HomeView(ExchangeAccessMixin, TemplateView):
    """The working scope's tables, newest as-of first, the latest per target currency marked."""

    template_name = 'planning/exchange/home.html'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        user = self.request.user
        scope = get_scope(self.request)
        starter = svc.ensure_starter(user, scope)
        if starter:
            messages.info(self.request, f'A sample table "{starter.name}" was created for {scope.label}: '
                                        'check the currencies and enter or import your rates.')
        tables = list(svc.tables_for_scope(user, scope).annotate(rate_count=Count('rates')))
        latest = {}
        for t in tables:                      # ordered by -as_of: the first per target and kind is the latest
            latest.setdefault((t.target_id, t.kind), t.pk)
        for t in tables:
            t.is_latest = latest.get((t.target_id, t.kind)) == t.pk
            t.editable = svc.can_edit(user, t)
        usage = svc.currency_usage(scope.properties) if scope else {}
        ctx.update(
            scope=scope, tables=tables, usage=sorted(usage.items(), key=lambda kv: -kv[1]['count']),
            owners=svc.editable_owners(user),
            default_owner=(f'portfolio:{scope.portfolio.pk}' if scope and scope.portfolio else ''),
            currencies=Currency.objects.filter(is_active=True), kinds=RateTable.Kind.choices,
            can_manage_currencies=svc.can_manage_currencies(user), today=dt.date.today(),
            dm_tab='exchange', breadcrumbs=_crumbs(),
        )
        return ctx

    def post(self, request, *args, **kwargs):
        """Create a table."""
        p = request.POST
        try:
            table = svc.create_table(request.user, get_scope(request), name=p.get('name', ''), target_code=p.get('target', ''),
                                     kind=p.get('kind'), owner=p.get('owner', ''), basis=p.get('basis', ''),
                                     as_of=_parse_date(p.get('as_of'), dt.date.today()))
        except svc.RateError as exc:
            messages.error(request, str(exc))
            return redirect('exchange:home')
        messages.success(request, f'Table "{table.name}" created. Enter the rates or download the Excel template.')
        return redirect('exchange:table', pk=table.pk)


class TableView(TableMixin, TemplateView):
    """One table: rows = source currencies, columns = the months of the chosen year (one column if constant)."""

    template_name = 'planning/exchange/table.html'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        table = self.get_table()
        year = planning_year(self.request.GET.get('year'))
        scope = get_scope(self.request)
        usage = svc.currency_usage(scope.properties) if scope else {}
        values = svc.grid(table, year)
        months = svc.months_of(table)
        names = dict(Currency.objects.values_list('code', 'name'))
        symbols = dict(Currency.objects.values_list('code', 'symbol'))
        codes = sorted((set(table.source_codes) | set(values)) - {table.target.code},
                       key=lambda c: (-usage.get(c, {}).get('count', 0), c))
        rows = [{'code': c, 'name': names.get(c, ''), 'symbol': symbols.get(c, ''), 'usage': usage.get(c),
                 'cells': [(m, svc.fmt(values.get(c, {}).get(m))) for m in months],
                 'filled': sum(1 for m in months if values.get(c, {}).get(m) is not None)} for c in codes]
        missing = sorted(c for c in usage if c not in codes and c != table.target.code)
        ctx.update(
            table=table, editable=self.editable, year=year, years=planning_years(), rows=rows, missing=missing,
            month_labels=['Rate'] if table.is_constant else svc.MONTHS, months=months,
            add_choices=Currency.objects.filter(is_active=True).exclude(code__in=[*codes, table.target.code]),
            owners=svc.editable_owners(self.request.user), currencies=Currency.objects.filter(is_active=True),
            kinds=RateTable.Kind.choices, today=dt.date.today(), dm_tab='exchange',
            breadcrumbs=_crumbs((table.name, '')),
        )
        return ctx

    def post(self, request, *args, **kwargs):
        """Save the grid: inputs r-<CODE>-<month>; an emptied cell removes that rate."""
        table = self.get_table()
        if not self.editable:
            return self.refuse(table)
        year = planning_year(request.POST.get('year'))
        months = svc.months_of(table)
        values = {code.strip().upper(): {m: request.POST[f'r-{code.strip().upper()}-{m}'] for m in months
                                         if f'r-{code.strip().upper()}-{m}' in request.POST}
                  for code in request.POST.getlist('codes')}
        back = f"{reverse('exchange:table', kwargs={'pk': table.pk})}?year={year}"
        try:
            result = svc.save_grid(table, request.user, year, values, request.POST.get('add', ''))
        except svc.RateError as exc:
            messages.error(request, str(exc))
            return redirect(back)
        if result['currency_added']:
            messages.success(request, f"{result['currency_added']} added to the table.")
        n = result['added'] + result['changed'] + result['removed']
        if n:
            messages.success(request, f'Saved {n} rate{"s" if n != 1 else ""} ({result["added"]} new, {result["changed"]} changed, {result["removed"]} removed).')
        elif not result['currency_added']:
            messages.info(request, 'No change to save.')
        return redirect(back)


class TableSettingsView(TableMixin, View):
    """POST: rename, change basis / as-of / target, remove a source currency, or delete the table."""

    def post(self, request, *args, **kwargs):
        table = self.get_table()
        if not self.editable:
            return self.refuse(table)
        action = request.POST.get('action', 'save')
        if action == 'delete':
            name = table.name
            table.delete()
            messages.success(request, f'Table "{name}" deleted.')
            return redirect('exchange:home')
        if action == 'remove':
            code = request.POST.get('code', '').upper()
            svc.remove_currency(table, code)
            messages.success(request, f'{code} and its rates removed from the table.')
            return redirect('exchange:table', pk=table.pk)
        warning = svc.update_details(table, request.user, name=request.POST.get('name', table.name),
                                     basis=request.POST.get('basis', table.basis),
                                     as_of=_parse_date(request.POST.get('as_of'), table.as_of), target_code=request.POST.get('target', ''))
        if warning:
            messages.warning(request, warning)
        messages.success(request, 'Table details saved.')
        return redirect('exchange:table', pk=table.pk)


class TableCopyView(TableMixin, View):
    """POST: a new version of the table (all rates, new as-of), or a constant table frozen at one month."""

    def post(self, request, *args, **kwargs):
        table = self.get_table()
        name = request.POST.get('name', '').strip()[:120] or f'{table.name} (copy)'
        as_of = _parse_date(request.POST.get('as_of'), dt.date.today())
        freeze = None
        if request.POST.get('mode') == 'freeze':
            try:
                y, m = (int(x) for x in request.POST.get('period', '').split('-'))
                freeze = (y, m) if 1 <= m <= 12 else None
            except ValueError:
                freeze = None
            if freeze is None:
                messages.error(request, 'Choose the month whose rates the constant table should keep.')
                return redirect('exchange:table', pk=table.pk)
        # Same owner as the source table by default; a viewer who may not change it must pick one of their own.
        owner = request.POST.get('owner') or (None if self.editable else '')
        try:
            new = svc.copy_table(table, request.user, name=name, as_of=as_of, freeze=freeze, owner=owner)
        except svc.RateError as exc:
            messages.error(request, str(exc))
            return redirect('exchange:table', pk=table.pk)
        messages.success(request, f'Table "{new.name}" created' + (f' with the rates of {svc.MONTHS[freeze[1] - 1]} {freeze[0]}.' if freeze else ' as a new version.'))
        return redirect('exchange:table', pk=new.pk)


class TemplateDownloadView(TableMixin, View):
    """GET: the Excel template of the table for the chosen years (default: last year to next year)."""

    def get(self, request, *args, **kwargs):
        table = self.get_table()
        allowed = planning_years()
        years = sorted({int(y) for y in request.GET.getlist('years') if y.isdigit() and int(y) in allowed})
        if not years:
            this = dt.date.today().year
            years = [y for y in (this - 1, this, this + 1) if y in allowed]
        scope = get_scope(request)
        data = svc.build_workbook(table, years, svc.currency_usage(scope.properties) if scope else {})
        stem = ''.join(ch if ch.isalnum() else '_' for ch in table.name).strip('_')[:60] or 'exchange_rates'
        span = 'constant' if table.is_constant else (f'{years[0]}' if len(years) == 1 else f'{years[0]}-{years[-1]}')
        resp = HttpResponse(data, content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        resp['Content-Disposition'] = f'attachment; filename="{stem}_{table.target.code}_{span}.xlsx"'
        resp['Cache-Control'] = 'no-store'
        return resp


class ImportView(TableMixin, View):
    """POST: an Excel template back. All or nothing: any problem and nothing is saved."""

    def post(self, request, *args, **kwargs):
        table = self.get_table()
        if not self.editable:
            return self.refuse(table)
        upload = request.FILES.get('file')
        if not upload:
            messages.error(request, 'Choose the Excel file to import.')
            return redirect('exchange:table', pk=table.pk)
        try:
            result = svc.import_workbook(table, request.user, upload)
        except svc.RateError as exc:
            messages.error(request, str(exc))
            return redirect('exchange:table', pk=table.pk)
        messages.success(request, f'Imported: {result["added"]} new, {result["changed"]} changed, {result["removed"]} removed '
                                  f'rate{"s" if sum(result.values()) != 1 else ""}.')
        return redirect('exchange:table', pk=table.pk)


class CurrencyListView(ExchangeAccessMixin, TemplateView):
    """Every currency with its symbol; the site owner adds and changes them."""

    template_name = 'planning/exchange/currencies.html'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        q = self.request.GET.get('q', '').strip()
        qs = Currency.objects.annotate(tables=Count('rate_tables_to', distinct=True))
        if q:
            qs = qs.filter(Q(code__icontains=q) | Q(name__icontains=q) | Q(symbol__icontains=q))
        ctx.update(currencies=qs, q=q, can_manage=svc.can_manage_currencies(self.request.user),
                   dm_tab='exchange', breadcrumbs=_crumbs(('Currencies', '')))
        return ctx

    def post(self, request, *args, **kwargs):
        if not svc.can_manage_currencies(request.user):
            return deny_access(request, 'Only the site owner can add or change currencies.')
        code = request.POST.get('code', '').strip().upper()
        if not svc.CODE.match(code):
            messages.error(request, 'A currency code is three letters, e.g. USD.')
            return redirect('exchange:currencies')
        name = request.POST.get('name', '').strip()[:80]
        if not name:
            messages.error(request, 'Give the currency a name.')
            return redirect('exchange:currencies')
        try:
            decimals = max(0, min(4, int(request.POST.get('decimals', 2))))
        except ValueError:
            decimals = 2
        cur, created = Currency.objects.update_or_create(code=code, defaults={
            'name': name, 'symbol': request.POST.get('symbol', '').strip()[:10], 'decimals': decimals,
            'is_active': request.POST.get('is_active') == 'on'})
        messages.success(request, f'{cur.code} {"added" if created else "saved"}.')
        return redirect(f"{reverse('exchange:currencies')}?q={code}")
