"""
Forecast pages.

- Forecast home (`forecast:home`): the Budget page's machinery for the *user forecast* (versions of kind
  forecast: create, copy from a budget, edit, approve, activate, phase, load from the template), with a
  *System forecast* section on top: the machine-learning forecast of each property in the scope.
- System forecast (`forecast:system`): one property's latest run by month (13 months) or by day (one
  month), by standard segment or by market code; the backtest; Run; Apply to a draft forecast version.
"""

from __future__ import annotations

import calendar
from datetime import date, timedelta

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Sum
from django.shortcuts import redirect
from django.urls import reverse
from django.views import View
from django.views.generic import TemplateView

from apps.core.common.access import deny_access, get_accessible_properties
from apps.core.common.http import parse_int
from apps.core.common.mixins import BreadcrumbMixin
from apps.planning.budget.models import BudgetVersion
from apps.planning.budget.segments import can_edit_budget, visible_versions
from apps.planning.budget.views import BudgetHomeView, PlanMixin
from apps.planning.forecast import engine, services
from apps.planning.forecast.models import SystemForecastRun
from apps.properties.core.scope import get_scope

K = BudgetVersion.Kind.FORECAST
METHOD_HEADS = {'ml': 'ML', 'pickup': 'Pickup', 'pickup_mult': 'Pickup ×', 'last_year': 'LY'}
FEATURE_LABELS = {
    'lead': 'Days before arrival', 'otb_n': 'On the books (segment)', 'otb_r': 'Revenue on the books', 'otb_adr': 'ADR on the books',
    'prop_otb': 'On the books (whole hotel)', 'ref': 'Usual pickup at that lead', 'ref_mult': 'Usual pickup ratio',
    'level': 'Recent level (28 days)', 'ly': 'Last year actual', 'ly_otb': 'Last year on the books', 'ly_prop': 'Last year (whole hotel)',
    'seg_adr': 'Segment ADR', 'dow': 'Day of week', 'month': 'Month', 'dom': 'Day of month', 'doy': 'Day of year', 'woy': 'Week of year',
    'rooms_log': 'Hotel size', 'resort_id': 'Property', 'seg_id': 'Market code', 'sd_code': 'Special day', 'ev_code': 'Special event',
    'sd_pos': 'Day inside a holiday period', 'events': 'Events running', 'sd_eve': 'Eve of a holiday', 'sd_after': 'Day after a holiday',
}


def _pct(x):
    return f'{100 * x:.1f}%' if x is not None else '–'


def _feature_label(f: str) -> str:
    if f in FEATURE_LABELS:
        return FEATURE_LABELS[f]
    kind, _, cat = f.partition('_')
    return f'{"Special day" if kind == "sd" else "Event"}: {cat.replace("_", " ").lower()}'


def _active_job(props):
    from apps.jobs.models import BackgroundJob
    ids = {p.pk for p in props}
    for job in BackgroundJob.objects.filter(kind='forecast_system', status__in=BackgroundJob.ACTIVE).order_by('-created_at')[:20]:
        if ids & set(job.params.get('property_ids') or []):
            return job
    return None


def system_summary(props) -> list[dict]:
    """Per property with booking history: its latest system forecast and the next 30 / 90 days."""
    from apps.planning.forecast.data import loaded_resorts
    loaded = loaded_resorts()
    props = [p for p in props if p.resort and p.resort.upper() in loaded]
    runs = services.latest_runs(props)
    stale = {p.pk for p in services.stale(props)} if props else set()
    rows = []
    for p in sorted(props, key=lambda x: x.resort or ''):
        r = runs.get(p.pk)
        row = {'property': p, 'run': r, 'stale': p.pk in stale}
        if r:
            for days in (30, 90):
                agg = r.lines.filter(stay_date__lte=r.as_of + timedelta(days=days)).aggregate(
                    n=Sum('nights'), otb=Sum('otb_nights'), rev=Sum('revenue'))
                rooms = (r.info.get('property') or {}).get('rooms') or 0
                cap = rooms * days
                row[f'd{days}'] = {'nights': agg['n'] or 0, 'otb': agg['otb'] or 0, 'revenue': agg['rev'] or 0,
                                   'occupancy': 100 * (agg['n'] or 0) / cap if cap else None,
                                   'otb_occupancy': 100 * (agg['otb'] or 0) / cap if cap else None}
            row['suspect'] = (r.info.get('property') or {}).get('suspect_months') or []
        rows.append(row)
    return rows


class ForecastHomeView(BudgetHomeView):
    kind = K

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        scope = get_scope(self.request)
        props = [p for p in (scope.properties if scope else []) if p.resort]
        rows = system_summary(props)
        context.update(system_rows=rows, system_job=_active_job(props), system_without=len(props) - len(rows),
                       can_run=can_edit_budget(self.request.user) and bool(rows))
        return context


class SystemForecastView(LoginRequiredMixin, BreadcrumbMixin, PlanMixin, TemplateView):
    template_name = 'planning/forecast/system.html'
    kind = K

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        req = self.request
        scope = get_scope(req)
        from apps.planning.forecast.data import loaded_resorts
        loaded = loaded_resorts()
        props = [p for p in (scope.properties if scope else []) if p.resort and p.resort.upper() in loaded]
        acc = get_accessible_properties(req.user)
        prop = acc.filter(pk=parse_int(req.GET.get('property'))).first() or (props[0] if props else None)
        if prop and not prop.resort:
            prop = None
        run = SystemForecastRun.objects.filter(property=prop, is_latest=True).first() if prop else None
        view = 'day' if req.GET.get('view') == 'day' else 'month'
        by = 'market' if req.GET.get('by') == 'market' else 'segment'
        metric = req.GET.get('metric') if req.GET.get('metric') in ('nights', 'revenue', 'adr') else 'nights'
        table, month, months = None, None, []
        if run:
            m = req.GET.get('month') or ''
            try:
                y, mm = (int(x) for x in m.split('-'))
                month = date(y, mm, 1)
            except ValueError:
                month = run.as_of.replace(day=1)
            first = run.as_of.replace(day=1)
            for i in range(13):
                y, mm = first.year + (first.month - 1 + i) // 12, (first.month - 1 + i) % 12 + 1
                months.append(date(y, mm, 1))
            if month not in months:
                month = months[0]
            table = services.day_table(run, month, by) if view == 'day' else services.month_table(run, 13, by)
        drafts = []
        if prop:
            drafts = [v for v in visible_versions(req.user, K).filter(status=BudgetVersion.Status.DRAFT).order_by('-year', 'name')
                      if v.covers(prop)]
        metrics_rows, importance, sums = [], [], None
        if run:
            for _, _, b in engine.BUCKETS:
                ms = run.metrics.get(b) or {}
                metrics_rows.append({'bucket': b, 'chosen': run.methods.get(b),
                                     'methods': [{'key': k, 'wape': ms.get(k), 'text': _pct(ms.get(k))} for k in engine.METHODS],
                                     'revenue_text': _pct(ms.get('revenue_ml'))})
        top = max([f['share'] for f in (run.importance if run else [])] or [1])
        importance = [{'label': _feature_label(f['feature']), 'text': _pct(f['share']), 'width': round(100 * f['share'] / top)}
                      for f in (run.importance if run else [])][:12]
        sums = None
        if table and view == 'month':
            ts = table['totals']
            sums = {k: sum(t[k] for t in ts) for k in ('nights', 'revenue', 'otb', 'actual')}
            cap = sum(t['capacity'] for t in ts)
            sums.update(adr=sums['revenue'] / sums['nights'] if sums['nights'] else None,
                        occupancy=100 * sums['nights'] / cap if cap else None, revpar=sums['revenue'] / cap if cap else None)
        context.update(
            page_title='System forecast', prop=prop, props=props, run=run, view=view, by=by, metric=metric,
            table=table, month=month, months=months, drafts=drafts, metrics_rows=metrics_rows,
            method_labels=engine.METHOD_LABELS, methods=engine.METHODS, method_heads=[METHOD_HEADS[m] for m in engine.METHODS],
            importance=importance, sums=sums,
            metric_choices=[('nights', 'Room nights'), ('revenue', 'Revenue'), ('adr', 'ADR')],
            month_options=[(m, calendar.month_name[m]) for m in range(1, 13)],
            suspect=((run.info.get('property') or {}).get('suspect_months') or []) if run else [],
            job=_active_job([prop]) if prop else None,
            can_run=can_edit_budget(req.user), this_month=date.today().month,
            history=SystemForecastRun.objects.filter(property=prop).order_by('-created_at')[:8] if prop else [],
            breadcrumbs=[('Dashboard', reverse('analytics:metrics')), ('Budget & Forecast', ''),
                         ('Forecast', reverse('forecast:home')), ('System forecast', '')],
        )
        return context


class SystemRunView(LoginRequiredMixin, View):
    """Queue the system forecast for one property (?property) or the working scope."""

    def post(self, request):
        if not can_edit_budget(request.user):
            return deny_access(request, 'Only an Owner, Admin or Manager can run the system forecast.')
        from apps.jobs.runner import submit
        acc = get_accessible_properties(request.user)
        one = acc.filter(pk=parse_int(request.POST.get('property'))).first()
        if one:
            props = [one]
        else:
            scope = get_scope(request)
            props = [p for p in (scope.properties if scope else []) if p.resort]
        from apps.planning.forecast.data import loaded_resorts
        loaded = loaded_resorts()
        props = [p for p in props if p.resort and p.resort.upper() in loaded]
        back = request.POST.get('next') or reverse('forecast:home')
        if not props:
            messages.error(request, 'Choose one or more properties with a PMS resort code in the switcher first.')
            return redirect(back)
        ids = sorted(p.pk for p in props)
        label = props[0].resort if len(props) == 1 else f'{len(props)} properties'
        job, created = submit('forecast_system', {'property_ids': ids, 'user_id': request.user.pk},
                              user=request.user, title=f'System forecast: {label}',
                              dedupe_key='forecast:' + ','.join(map(str, ids)),
                              link_url=reverse('forecast:system') + (f'?property={props[0].pk}' if len(props) == 1 else ''))
        messages.success(request, ('System forecast started' if created else 'The system forecast is already running')
                         + f' for {label}: about 2 minutes. You get a notification when it is ready.')
        return redirect(back)


class SystemApplyView(LoginRequiredMixin, View):
    """Copy the latest system forecast of a property into a draft forecast version."""

    def post(self, request):
        if not can_edit_budget(request.user):
            return deny_access(request, 'Only an Owner, Admin or Manager can change forecasts.')
        acc = get_accessible_properties(request.user)
        prop = acc.filter(pk=parse_int(request.POST.get('property'))).first()
        version = visible_versions(request.user, K).filter(pk=parse_int(request.POST.get('version'))).first()
        back = reverse('forecast:system') + (f'?property={prop.pk}' if prop else '')
        run = SystemForecastRun.objects.filter(property=prop, is_latest=True).first() if prop else None
        if not (prop and version and run):
            messages.error(request, 'Choose the property, a draft forecast version and run the system forecast first.')
            return redirect(back)
        try:
            res = services.apply_to_version(version, prop, run, from_month=parse_int(request.POST.get('from_month')) or 1,
                                            user=request.user)
        except services.ForecastError as exc:
            messages.error(request, str(exc))
            return redirect(back)
        msg = (f'{prop.resort}: system forecast as of {res["as_of"]:%d %b %Y} written into "{version.name}" '
               f'from {res["start"]:%b} to {res["end"]:%d %b %Y}, {res["granularity"]} by {res["granularity"]} '
               f'({res["lines"]:,} lines, {res["nights"]:,.0f} room nights, {res["revenue"]:,.0f} {res["currency"]}).')
        if res['skipped_nights']:
            msg += f' {res["skipped_nights"]:,} room nights of market codes not mapped to a segment were left out: map them under Settings > Mappings > Segmentation.'
        messages.success(request, msg)
        return redirect(reverse('forecast:editor', kwargs={'pk': version.pk}) + f'?property={prop.pk}')
