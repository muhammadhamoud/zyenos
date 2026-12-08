import calendar
import json
from datetime import date

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Count, Q, Sum
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.views import View
from django.views.generic import TemplateView

from apps.core.common.access import deny_access, get_accessible_properties
from apps.core.common.http import parse_int
from apps.core.common.mixins import BreadcrumbMixin
from django.utils.http import url_has_allowed_host_and_scheme

from apps.planning.budget import template_job, trend, uploads
from apps.planning.budget import services
from apps.planning.budget.feed import budget_series
from apps.planning.budget import actuals, approval, currency as cur, phasing, publish
from apps.planning.budget.loading import EXCEL_MAX_ROWS, build_template, load_file, template_rows
from apps.planning.budget.models import BudgetLine, BudgetPhasing, BudgetVersion, budgets_in_force
from apps.planning.budget.plan import PLANS
from apps.planning.budget.segments import in_scope
from apps.planning.budget.segments import (
    CODE_OF_TYPE, EXTRA_LABELS, can_approve_budget, can_edit_budget, segment_counts, version_properties, visible_versions,
)
from apps.properties.core.models import Cluster, Organization
from apps.properties.core.scope import get_scope

G = BudgetLine.Granularity


def _crumbs(plan, *more):
    return [('Dashboard', reverse('analytics:metrics')), ('Budget & Forecast', ''), (plan.Label, reverse(plan.u['home']) if more else ''), *more]


class PlanMixin:
    """Budget or user forecast (BudgetVersion.kind): `kind` is set per URL (as_view(kind=...))."""

    kind = BudgetVersion.Kind.BUDGET

    @property
    def plan(self):
        return PLANS[self.kind]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['plan'] = self.plan
        return context

    def home(self, year=None) -> str:
        return reverse(self.plan.u['home']) + (f'?year={year}' if year else '')

    def year_of(self, request) -> int:
        """The year asked for, if this kind allows it (an actual update: last year and this year); else this year."""
        return self.plan.year(request.GET.get('year') or request.POST.get('year'))


def _rooms(resorts) -> dict:
    """{RESORT: rooms} from the latest extract; {} until the dashboard schema exists."""
    try:
        from apps.analytics.metrics.services.dashboard_feed import source_ready, statuses
        if source_ready() and resorts:
            return {r: (s.get('total_rooms') or 0) for r, s in statuses(list(resorts)).items()}
    except Exception:  # noqa: BLE001 - rooms are optional
        pass
    return {}


def _who(user) -> str:
    return user.get_full_name() or user.email


class BudgetHomeView(PlanMixin, LoginRequiredMixin, BreadcrumbMixin, TemplateView):
    """Budget for the working scope and a year: totals by month, the versions, template and upload."""

    template_name = 'planning/budget/home.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user, year = self.request.user, self.year_of(self.request)
        scope = get_scope(self.request)
        props = [p for p in (scope.properties if scope else []) if p.resort]
        series = budget_series(props, date(year, 1, 1), date(year, 12, 31), self.kind)
        months = []
        for m in range(1, 13):
            start, end = date(year, m, 1), date(year, m, calendar.monthrange(year, m)[1])
            t = {'nights': 0.0, 'revenue': 0.0, 'total_revenue': 0.0}
            for s in series.values():
                part = s.total(start, end)
                for k in t:
                    t[k] += part[k]
            t['adr'] = t['revenue'] / t['nights'] if t['nights'] else None
            t['label'] = start.strftime('%b')
            months.append(t)
        total = {k: sum(m[k] for m in months) for k in ('nights', 'revenue', 'total_revenue')}
        total['adr'] = total['revenue'] / total['nights'] if total['nights'] else None
        # rooms available for occupancy / RevPAR: the budget's own, else each property's rooms x days
        rooms = _rooms(list(series))
        days = 366 if calendar.isleap(year) else 365
        caps = [s.total(date(year, 1, 1), date(year, 12, 31))['capacity'] or (rooms.get(r) or 0) * days for r, s in series.items()]
        capacity = sum(caps) if caps and all(caps) else 0
        total['occupancy'] = 100 * total['nights'] / capacity if capacity else None
        total['revpar'] = total['revenue'] / capacity if capacity else None
        # several properties: the year's budget by property (the budget in force of each), plus a total row
        by_property, no_budget = [], []
        in_force = budgets_in_force(props, [year], self.kind)
        if len(props) > 1:
            first, last = date(year, 1, 1), date(year, 12, 31)
            for p in sorted(props, key=lambda x: x.resort or ''):
                s = series.get(p.resort.upper())
                if not s:
                    no_budget.append(p)
                    continue
                t = s.total(first, last)
                cap = t['capacity'] or (rooms.get(p.resort.upper()) or 0) * days
                v = in_force.get((p.pk, year))
                by_property.append({
                    'property': p, 'version': v, 'currency': cur.base_currency(p),
                    'nights': t['nights'], 'revenue': t['revenue'], 'total_revenue': t['total_revenue'],
                    'capacity': cap, 'occupancy': 100 * t['nights'] / cap if cap else None,
                    'adr': t['revenue'] / t['nights'] if t['nights'] else None,
                    'revpar': t['revenue'] / cap if cap else None,
                })
        currencies = sorted({r['currency'] for r in by_property}) or sorted({cur.base_currency(p) for p in props[:1]})
        counts = segment_counts(props)
        seg_rows = [{'property': p, 'segments': counts[p.pk]} for p in props]
        seg_rows.sort(key=lambda r: (not r['segments'], r['property'].resort or ''))

        versions = (in_scope(visible_versions(user, self.kind), props).filter(year__in=[year - 1, year, year + 1])
                    .annotate(n_props=Count('lines__property', distinct=True), n_lines=Count('lines'))
                    .order_by('-year', '-is_active', 'organization__name', 'name'))
        # New version: the organizations, clusters and properties of the working scope
        acc = get_accessible_properties(user).filter(pk__in=[p.pk for p in props])
        orgs = Organization.objects.filter(properties__in=acc).distinct().order_by('name')
        clusters = Cluster.objects.filter(properties__in=acc).select_related('organization').distinct().order_by('organization__name', 'name')
        own_props = acc.exclude(resort__isnull=True).exclude(resort='').order_by('resort')
        chart = None if self.plan.is_actual else trend.chart_data(props, year, series, in_force, rooms)
        this_year = [v for v in versions if v.year == year]
        with_figures = [v for v in versions if v.n_lines]
        drafts = [v for v in versions if v.is_editable]
        n_mapped = sum(1 for r in seg_rows if r['segments'])
        steps = [
            {'key': 'versions', 'n': 1, 'icon': 'fa-layer-group', 'title': f'{self.plan.Label} years & versions',
             'tip': f'A {self.plan.noun} for a whole organization, one cluster or one property: draft, approved, locked. '
                    f'For each property the most specific active version is in force and feeds the Dashboard.',
             'summary': f'{len(this_year)} version{"s" if len(this_year) != 1 else ""} for {year}'
                        + (f' · {sum(1 for v in this_year if v.is_active)} active' if this_year else ''),
             'tone': 'ok' if series else ('warn' if this_year else 'idle'),
             'state': 'In force' if series else ('Not active yet' if this_year else 'To do')},
            {'key': 'monthly', 'n': 2, 'icon': 'fa-calendar-alt', 'title': 'Monthly targets',
             'tip': f"Type or paste the {self.plan.noun} in a version's table: rooms available, then each segment's nights, ADR and revenue by month.",
             'summary': f'{len(with_figures)} of {len(versions)} version{"s" if len(versions) != 1 else ""} with figures',
             'tone': 'ok' if with_figures else 'idle', 'state': 'Has figures' if with_figures else 'To do'},
            {'key': 'segments', 'n': 3, 'icon': 'fa-project-diagram', 'title': 'Segments',
             'tip': "Each property's own segmentation: its segments with mapped PMS market codes, plus four extra lines.",
             'summary': f'{n_mapped} of {len(seg_rows)} propert{"y" if len(seg_rows) == 1 else "ies"} mapped',
             'tone': 'ok' if seg_rows and n_mapped == len(seg_rows) else ('warn' if seg_rows else 'idle'),
             'state': 'Ready' if seg_rows and n_mapped == len(seg_rows) else ('Check mapping' if seg_rows else 'No property')},
            {'key': 'daily', 'n': 4, 'icon': 'fa-stream', 'title': 'Daily phasing',
             'tip': 'How each month is spread over its days, so the Dashboard can compare any period. Month totals never change.',
             'summary': f'{len(drafts)} draft{"s" if len(drafts) != 1 else ""} to phase' if drafts else 'Nothing in draft',
             'tone': 'info' if drafts else 'idle', 'state': 'Optional'},
            {'key': 'import', 'n': 5, 'icon': 'fa-file-upload', 'title': 'Import',
             'tip': f'Load a {self.plan.noun} from the template instead of typing it: one or several properties, by month or by day.',
             'summary': 'Template by month or by day', 'tone': 'idle', 'state': 'Optional'},
        ]
        adjustments = None
        if self.plan.is_actual:
            steps = self._actual_steps(steps, year)
            adjustments = self._adjustments(props, year)
        context.update(
            page_title=self.plan.Label, year=year, years=self.plan.years(), adjustments=adjustments,
            scope_label=scope.label if scope else '', scope_props=props,
            budget_props=sorted(series), months=months, total=total,
            by_property=by_property, no_budget=no_budget, currencies=currencies, mixed_currencies=len(currencies) > 1,
            single_property=len(props) == 1,
            versions=versions, organizations=orgs, clusters=clusters, own_properties=own_props,
            default_property=(scope.properties[0].pk if scope and scope.is_single and scope.properties else None),
            seg_rows=seg_rows, extra_labels=list(EXTRA_LABELS.values()),
            seg_missing=[r for r in seg_rows if not r['segments']],
            draft_versions=[v for v in versions if v.is_editable],
            copy_sources=in_scope(visible_versions(user, self.kind), props).order_by('-year', 'name'),
            budget_sources=in_scope(visible_versions(user), props).order_by('-year', 'name') if self.plan.is_forecast else None,
            can_edit=can_edit_budget(user), can_approve=can_approve_budget(user),
            breadcrumbs=_crumbs(self.plan),
            chart=chart, steps=steps,
        )
        return context

    def _actual_steps(self, steps, year):
        """An actual update: versions, monthly adjustments, import (no segments, no daily phasing)."""
        by_key = {st['key']: st for st in steps}
        months = sum(actuals.open_months(year))
        by_key['monthly'].update(
            title='Monthly adjustments',
            tip='Type or paste the adjustments in a version\'s table: service charges, adjustment, rebate and hedge, '
                'by month, for the months that have started.')
        by_key['import'].update(
            tip='Load the adjustments from the template instead of typing them: one or several properties, by month.',
            summary=f'Template by month · {months} month{"s" if months != 1 else ""} of {year} open')
        out = [by_key['versions'], by_key['monthly'], by_key['import']]
        out[0]['tip'] = ('An actual update for a whole organization, one cluster or one property: draft, approved, locked. '
                         'For each property the most specific active version is in force and is loaded into the database.')
        for n, st in enumerate(out, start=1):
            st['n'] = n
        return out

    def _adjustments(self, props, year) -> dict:
        """The adjustments in force for the scope's properties: per currency, the four lines x 12 months."""
        in_force = budgets_in_force(props, [year], self.kind)
        sums: dict = {}
        for p in props:
            v = in_force.get((p.pk, year))
            if not v:
                continue
            for line_type, currency, period, revenue in (BudgetLine.objects.filter(version=v, property=p, period__year=year,
                                                                                    line_type__in=actuals.LINE_TYPES)
                                                         .values_list('line_type', 'currency', 'period', 'revenue')):
                cells = sums.setdefault(currency, {}).setdefault(line_type, [0.0] * 12)
                cells[period.month - 1] += float(revenue or 0)
        tables = []
        for currency in sorted(sums):
            rows = [{'code': CODE_OF_TYPE[lt], 'name': str(EXTRA_LABELS[lt]), 'cells': sums[currency].get(lt, [0.0] * 12)}
                    for lt in actuals.LINE_TYPES]
            for r in rows:
                r['total'] = sum(r['cells'])
            total = [sum(r['cells'][m] for r in rows) for m in range(12)]
            tables.append({'currency': currency, 'rows': rows, 'total': total, 'year_total': sum(total)})
        return {'months': [calendar.month_abbr[m] for m in range(1, 13)], 'open': actuals.open_months(year),
                'tables': tables, 'properties': len({pid for pid, _ in in_force})}


class TrendDaysView(PlanMixin, LoginRequiredMixin, View):
    """JSON for the Dashboard chart: one month by day for the scope's properties (the chart's By day view)."""

    def get(self, request):
        year = self.year_of(request)
        month = min(max(parse_int(request.GET.get('month')) or 1, 1), 12)
        scope = get_scope(request)
        props = [p for p in (scope.properties if scope else []) if p.resort]
        start, end = date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])
        series = budget_series(props, start, end, self.kind)
        return JsonResponse(trend.day_data(props, year, month, series, _rooms(list(series))))


# Templates up to this many rows are built during the request and downloaded at once, like the mappings
# Excel export (every monthly template, and daily ones up to about 45 s). Bigger daily templates (up to the
# Excel limit, a few minutes) are built in the background and announced in the bell, so no request waits that long.
DIRECT_MAX_ROWS = 250_000


class TemplateDownloadView(PlanMixin, LoginRequiredMixin, View):
    def get(self, request):
        year = self.year_of(request)
        gran = G.DAY if request.GET.get('granularity') == G.DAY and not self.plan.is_actual else G.MONTH
        version = visible_versions(request.user, self.kind).filter(pk=parse_int(request.GET.get('version'))).first()
        if version:
            year = version.year
            props = list(version_properties(request.user, version).exclude(resort__isnull=True).exclude(resort=''))
        else:
            scope = get_scope(request)
            props = [p for p in (scope.properties if scope else []) if p.resort]
        back = (self.plan.url('version', pk=version.pk) if version else self.home(year) + '#step-import')

        def refuse(text):
            messages.error(request, text)
            return redirect(back)

        if not props:
            return refuse('Choose one or more properties with a PMS resort code in the switcher first.')
        actual = self.plan.is_actual
        if actual and not any(actuals.open_months(year)):
            return refuse(f'{year} has not started yet: an actual update only covers months with actuals.')
        n = template_rows(props, year, gran, actual=actual)
        if n > EXCEL_MAX_ROWS:
            per = max(n // len(props), 1)
            return refuse(f'That template would need {n:,} rows, more than one Excel sheet holds ({EXCEL_MAX_ROWS:,}). '
                          f'Download it by month, or by day for at most about {EXCEL_MAX_ROWS // per:,} properties at a time '
                          f'(pick a cluster, portfolio or property in the switcher).')
        name = template_job.file_name(props, self.kind, year, gran == G.MONTH)

        if n <= DIRECT_MAX_ROWS:
            try:
                data = build_template(props, year, gran, rooms=_rooms([p.resort for p in props]), actual=actual)
            except ValueError as exc:
                return refuse(str(exc))
            response = HttpResponse(data, content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
            response['Content-Disposition'] = f'attachment; filename="{name}"'
            response['Cache-Control'] = 'no-store'
            return response

        # very large (daily, many properties): built in the background; the bell links to the file
        from apps.jobs.runner import submit
        ids = sorted(p.pk for p in props)
        submit(template_job.KIND, {
            'kind': self.kind, 'year': year, 'granularity': gran, 'property_ids': ids, 'filename': name,
            'version_id': version.pk if version else None, 'file_url_name': self.plan.u['template_file'],
        }, user=request.user, title=f'{self.plan.Label} template {name}',
            dedupe_key=f'tpl:{request.user.pk}:{name}:{hash(tuple(ids)) & 0xffffffff}'[:200])
        messages.info(request, f'{name} has {n:,} rows, too many to download at once: it is being prepared in the '
                               f'background. The bell tells you when it is ready to download.')
        return redirect(back)


def _template_job(request, pk):
    from apps.jobs.models import BackgroundJob
    return get_object_or_404(BackgroundJob, pk=pk, kind=template_job.KIND, created_by=request.user)


class TemplateJobView(PlanMixin, LoginRequiredMixin, View):
    """Where a template being built has got to (polled by the page)."""

    def get(self, request, pk):
        job = _template_job(request, pk)
        ready = bool(template_job.file_path(job))
        return JsonResponse({
            'status': job.status, 'done': job.progress_done, 'total': job.progress_total,
            'message': job.message, 'ready': ready, 'filename': (job.result or {}).get('filename') or job.params.get('filename'),
            'error': job.message if job.status in ('failed', 'cancelled') else '',
        })


class TemplateFileView(PlanMixin, LoginRequiredMixin, View):
    """The finished template, for whoever asked for it (from the page or the bell)."""

    def get(self, request, pk):
        job = _template_job(request, pk)
        path = template_job.file_path(job)
        if not path:
            messages.error(request, 'That template is no longer there (it is deleted once its notification is read, and '
                                    f'after {template_job.KEEP_HOURS} hours at the latest) or not ready yet. Download it again.')
            return redirect(self.home() + '#step-import')
        from apps.jobs import files
        return files.serve_once(path, path.name, job.pk, request.user)


class VersionCreateView(PlanMixin, LoginRequiredMixin, View):
    def post(self, request):
        if not can_edit_budget(request.user):
            return deny_access(request, f'Only an Owner, Admin or Manager can create {self.plan.noun} versions.')
        acc = get_accessible_properties(request.user)
        orgs = Organization.objects.filter(properties__in=acc).distinct()
        S = BudgetVersion.Scope
        scope = request.POST.get('scope') if request.POST.get('scope') in S.values else S.ORGANIZATION
        org = orgs.filter(pk=parse_int(request.POST.get('organization'))).first() or (orgs.first() if orgs.count() == 1 else None)
        cluster = Cluster.objects.filter(properties__in=acc, pk=parse_int(request.POST.get('cluster'))).distinct().first() \
            if scope == S.CLUSTER else None
        prop = acc.filter(pk=parse_int(request.POST.get('property'))).first() if scope == S.PROPERTY else None
        year, name = self.year_of(request), (request.POST.get('name') or '').strip()
        if parse_int(request.POST.get('year')) not in self.plan.years():
            yrs = self.plan.years()
            if self.plan.is_actual:
                messages.error(request, f'Actual updates are for {yrs[0]} and {yrs[-1]}: the years with actuals.')
            else:
                messages.error(request, f'{self.plan.Label_plural} can be planned for {yrs[0]} to {yrs[-1]}: last year, this year and the next five.')
            return redirect(self.home(year))
        # a forecast can start as a copy of another forecast, or of a budget ("budget:<id>")
        raw = request.POST.get('copy_from') or ''
        if raw.startswith('budget:') and self.plan.is_forecast:
            source = visible_versions(request.user).filter(pk=parse_int(raw[7:])).first()
        else:
            source = visible_versions(request.user, self.kind).filter(pk=parse_int(raw)).first()
        if not name:
            messages.error(request, 'Give the version a name.')
            return redirect(self.home(year))
        try:
            pct = float(request.POST.get('percent') or 0)
            v = services.create_version(organization=org, year=year, name=name[:120], user=request.user,
                                        description=(request.POST.get('description') or '').strip(),
                                        copy_from=source, percent=pct, scope=scope, cluster=cluster, single_property=prop,
                                        kind=self.kind)
        except (services.BudgetError, ValueError) as exc:
            messages.error(request, str(exc) if isinstance(exc, services.BudgetError) else 'The % change must be a number.')
            return redirect(self.home(year))
        messages.success(request, f'Version "{v.name}" created for {v.scope_label}' + (f' as a copy of "{source.name}".' if source else '.'))
        return redirect(self.plan.u['version'], pk=v.pk)


class VersionMixin(PlanMixin, LoginRequiredMixin):
    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            self.version = get_object_or_404(visible_versions(request.user, self.kind), pk=kwargs['pk'])
            self.properties = list(version_properties(request.user, self.version).exclude(resort__isnull=True).exclude(resort=''))
        return super().dispatch(request, *args, **kwargs)


class VersionDetailView(VersionMixin, BreadcrumbMixin, TemplateView):
    template_name = 'planning/budget/version.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        v = self.version
        ids = [p.id for p in self.properties]
        per_prop = {r['property_id']: r for r in v.lines.filter(property_id__in=ids).values('property_id', 'granularity')
                    .annotate(n=Count('id'), segs=Count('segment', distinct=True))}
        own = {p.id: cur.base_currency(p) for p in self.properties}
        sums = {}
        for r in v.lines.filter(property_id__in=ids).values('property_id', 'currency').annotate(
                nights=Sum('room_nights', filter=Q(line_type='segment')),
                room=Sum('revenue', filter=Q(line_type='segment')),
                total=Sum('revenue', filter=~Q(line_type='capacity'))):
            sums.setdefault(r['property_id'], {})[r['currency']] = r
        phasings = {x.property_id: x for x in BudgetPhasing.objects.filter(version=v, property_id__in=ids)}
        rows = []
        for p in self.properties:
            r, by_cur = per_prop.get(p.id), sums.get(p.id, {})
            shown = own[p.id] if own[p.id] in by_cur else (sorted(by_cur)[0] if by_cur else own[p.id])
            s = by_cur.get(shown, {})
            gran = r['granularity'] if r else None
            rows.append({'property': p, 'lines': r['n'] if r else 0, 'granularity': gran,
                         'phasing': phasing.label(phasings.get(p.id), gran),
                         'currency': shown, 'currencies': [own[p.id]] * (own[p.id] in by_cur) + sorted(set(by_cur) - {own[p.id]}),
                         'nights': s.get('nights'), 'room': s.get('room'), 'total': s.get('total'),
                         'adr': (s['room'] / s['nights']) if s.get('nights') else None})
        published = publish.summary(v)
        has_figures = any(r['lines'] for r in rows)
        by_day = sum(1 for r in rows if r['granularity'] == BudgetLine.Granularity.DAY)
        draft = v.status == BudgetVersion.Status.DRAFT
        in_db = bool(published.get('rows')) and not draft
        noun = self.plan.noun
        steps = [
            {'key': 'figures', 'title': 'Adjustments' if self.plan.is_actual else 'Figures', 'done': has_figures,
             'note': 'type them in the editor or load a file'},
            {'key': 'phasing', 'title': 'Daily phasing', 'done': by_day > 0, 'optional': True, 'note': 'spread the months over their days'},
            {'key': 'approval', 'title': 'Approval', 'done': not draft, 'waiting': bool(v.awaiting_approval), 'note': 'send it, an Owner or Admin approves'},
            {'key': 'approval', 'title': 'Active', 'done': v.is_active,
             'note': f'the {noun} in force ' + ('is added to the actuals' if self.plan.is_actual else 'feeds the Dashboard')},
            {'key': 'database', 'title': 'Database', 'done': in_db, 'note': f'load the approved {noun} into the database'},
        ]
        if self.plan.is_actual:       # by month only: no daily phasing
            steps = [st for st in steps if st['key'] != 'phasing']
        current = next((i for i, st in enumerate(steps) if not st['done'] and not st.get('optional')), None)
        for i, st in enumerate(steps):
            st['n'], st['current'] = i + 1, i == current
        at = (lambda k: k - 1) if self.plan.is_actual else (lambda k: k)      # the step numbers without phasing
        guide = {
            0: f'Enter the figures: open the editor and type or paste them, or download the template, fill it in Excel and load it here.',
            at(2): ('Waiting for an Owner or Admin to approve it.' if v.awaiting_approval else
                f'When the figures are complete (and spread over the days if you need it), send the {noun} for approval at the bottom of the page.'),
            at(3): f'Approved. Make it active so it becomes the {noun} in force for its properties and '
                   + ('Power BI adds it to the actuals.' if self.plan.is_actual else 'shows on the Dashboard.'),
            at(4): f'Load the approved {noun} into the database so Power BI reads it.',
        }.get(current, f'All done: this {noun} is approved, active and in the database. To change figures, send it back to draft (an Owner or Admin).')
        context.update(
            steps=steps, guide=guide, has_figures=has_figures, by_day=by_day,
            page_title=v.name, version=v, rows=rows, uploads=v.uploads.select_related('uploaded_by')[:20],
            can_edit=can_edit_budget(self.request.user) and v.is_editable,
            can_approve=can_approve_budget(self.request.user),
            can_delete=can_edit_budget(self.request.user) and services.can_delete(v, admin=can_approve_budget(self.request.user)),
            is_older=services.is_older(v),
            approvers=approval.approvers(v) if v.is_editable else [],
            review=self.request.GET.get('review') == '1',
            upload_result=uploads.latest_result(self.request.user, v), busy=uploads.running(v),
            published=published, db_current=publish.up_to_date(v, published),
            can_publish=can_edit_budget(self.request.user) and not draft,
            phasing_methods=BudgetPhasing.Method.choices, weekdays=phasing.WEEKDAYS,
            breadcrumbs=_crumbs(self.plan, (f'{v.name} ({v.year})', '')),
        )
        return context


class VersionUploadView(VersionMixin, View):
    def post(self, request, pk):
        if not can_edit_budget(request.user):
            return deny_access(request, f'Only an Owner, Admin or Manager can load {self.plan.noun_plural}.')
        f = request.FILES.get('file')
        if not f:
            messages.error(request, 'Choose the filled template first.')
            return redirect(self.plan.u['version'], pk=pk)
        if not self.version.is_editable:
            messages.error(request, f'{self.version} is {self.version.get_status_display().lower()}: make a new version or copy it to change figures.')
            return redirect(self.plan.u['version'], pk=pk)
        # checked and saved in the background: the progress card in the corner follows it, the page shows the result
        from apps.jobs.runner import submit
        from apps.jobs.models import BackgroundJob
        if BackgroundJob.objects.filter(kind=uploads.KIND, params__version_id=pk, status__in=BackgroundJob.ACTIVE).exists():
            messages.info(request, 'A file is already loading into this version: wait for it to finish, then load the next one.')
            return redirect(self.plan.u['version'], pk=pk)
        rel, name = uploads.save(f)
        submit(uploads.KIND, {'version_id': pk, 'path': rel, 'filename': name, 'user_id': request.user.pk},
               user=request.user, title=f'Load {name} into {self.version.name}',
               link_url=self.plan.url('version', pk=pk) + '#figures')
        return redirect(self.plan.url('version', pk=pk) + '#figures')


class VersionActionView(VersionMixin, View):
    ADMIN = {'approve', 'lock', 'unlock', 'reopen', 'activate', 'deactivate', 'send_back'}

    def post(self, request, pk):
        action, v, user = request.POST.get('action'), self.version, request.user
        if action in self.ADMIN and not can_approve_budget(user):
            return deny_access(request, f'Only an Owner or Admin can approve, lock, unlock or activate a {self.plan.noun}.')
        if action not in self.ADMIN and not can_edit_budget(user):
            return deny_access(request, f'Only an Owner, Admin or Manager can change {self.plan.noun_plural}.')
        try:
            if action == 'approve':
                services.approve(v, user); msg = 'Approved.'
            elif action == 'lock':
                services.lock(v, user); msg = 'Locked: final, no more changes.'
            elif action == 'submit':
                people = approval.submit(v, user, request.POST.get('note', ''))
                msg = f'Sent for approval: {len(people)} approver{"s" if len(people) != 1 else ""} notified ({", ".join(_who(u) for u in people[:5])}{", …" if len(people) > 5 else ""}).'
            elif action == 'withdraw':
                approval.withdraw(v, user); msg = 'Approval request withdrawn: the approvers no longer see it.'
            elif action == 'send_back':
                approval.send_back(v, user, request.POST.get('note', ''))
                msg = 'Sent back with your note: the person who submitted it is notified.'
            elif action == 'unlock':
                services.unlock(v, user); msg = 'Unlocked: approved again. Use Back to draft to change figures.'
            elif action == 'reopen':
                services.reopen(v, user); msg = 'Back to draft.'
            elif action == 'activate':
                services.make_active(v, user); msg = f'"{v.name}" is now the active {v.year} {self.plan.noun} for {v.scope_label}.'
            elif action == 'deactivate':
                services.deactivate(v, user); msg = f'"{v.name}" is no longer active.'
            elif action == 'phase':
                if self.plan.is_actual:
                    raise services.BudgetError('An actual update is by month: there is no daily phasing.')
                pid = parse_int(request.POST.get('property'))
                props = [p for p in self.properties if not pid or p.id == pid]
                method = request.POST.get('method') or ''
                weights = {'nights': [request.POST.get(f'w{i}') for i in range(7)]} if method == BudgetPhasing.Method.WEEKDAY else None
                res = phasing.phase(v, props, method, user, weights)
                how = 'back to months' if method == 'month' else dict(BudgetPhasing.Method.choices).get(method, method).lower()
                msg = f'{", ".join(res["properties"])}: spread {how} ({res["lines"]:,} lines).'
                if res['fallback']:
                    msg += ' No figures last year for ' + '; '.join(
                        f'{r} {", ".join(calendar.month_abbr[m] for m in ms)}' for r, ms in res['fallback'].items()) + ': those months are even.'
                if res['skipped'] and pid is None:
                    msg += f' Without figures, left as they are: {", ".join(res["skipped"])}.'
            elif action == 'publish':
                if v.status == BudgetVersion.Status.DRAFT:
                    raise services.BudgetError(f'Approve the {self.plan.noun} first: only an approved or locked version is loaded into the database by hand.')
                if publish.up_to_date(v):
                    messages.info(request, f'Already loaded into {publish.table(v.kind)}: nothing changed since.')
                    return redirect(self.plan.u['version'], pk=pk)
                # rewritten in the background: the progress card follows it, the bell tells when it is done
                from apps.jobs.runner import submit
                submit('plan_publish', {'version_id': v.pk}, user=user, title=f'Load {v.name} into {publish.table(v.kind)}',
                       dedupe_key=f'publish:{v.pk}', link_url=self.plan.url('version', pk=pk) + '#database')
                return redirect(self.plan.url('version', pk=pk) + '#database')
            elif action == 'delete':
                year = v.year
                name = v.name
                services.delete_version(v, admin=can_approve_budget(user))
                messages.success(request, f'Version "{name}" and all its figures deleted (portal and {publish.table(self.kind)}).')
                return redirect(self.home(year))
            elif action == 'remove_property':
                prop = next((p for p in self.properties if p.id == parse_int(request.POST.get('property'))), None)
                if not prop:
                    raise services.BudgetError('Unknown property.')
                n = services.remove_property(v, prop, user); msg = f'{prop.name}: {n:,} rows removed from this version.'
            else:
                raise services.BudgetError('Unknown action.')
            messages.success(request, msg)
        except (services.BudgetError, approval.ApprovalError) as exc:
            messages.error(request, str(exc))
        nxt = request.POST.get('next') or ''
        if nxt and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
            return redirect(nxt)      # e.g. the Active radio on the Budget / Forecast page
        return redirect(self.plan.u['version'], pk=pk)


class EditorView(VersionMixin, BreadcrumbMixin, TemplateView):
    template_name = 'planning/budget/editor.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        v = self.version
        prop = next((p for p in self.properties if p.id == parse_int(self.request.GET.get('property'))), None) \
            or (self.properties[0] if self.properties else None)
        context.update(
            page_title=f'{v.name}: editor', version=v, properties=self.properties, prop=prop,
            month_names=[calendar.month_name[m] for m in range(1, 13)],
            can_edit=can_edit_budget(self.request.user) and v.is_editable,
            grid_url=reverse(self.plan.u['grid'], kwargs={'pk': v.pk}) + (f'?property={prop.id}' if prop else ''),
            breadcrumbs=_crumbs(self.plan, (f'{v.name} ({v.year})', reverse(self.plan.u['version'], kwargs={'pk': v.pk})), ('Editor', '')),
        )
        return context


class GridView(VersionMixin, View):
    """GET: the grid as JSON, by month or (?month=N) by day of month N. POST (JSON): {'op': 'set', row, month,
    day?, metric, value}, {'op': 'batch', changes: [{row, month, day?, metric, value}]} or
    {'op': 'adjust', metric, percent, row?, month?}; answers with the new grid."""

    def _prop(self, request):
        return next((p for p in self.properties if p.id == parse_int(request.GET.get('property'))), None)

    def _currency(self):
        return (self.request.GET.get('currency') or '').strip().upper() or None

    def _grid(self, prop):
        month = None if self.plan.is_actual else parse_int(self.request.GET.get('month'))
        return services.grid(self.version, prop, _rooms([prop.resort]).get(prop.resort.upper()) or None,
                             month if month and 1 <= month <= 12 else None, self._currency())

    def get(self, request, pk):
        prop = self._prop(request)
        if not prop:
            return JsonResponse({'error': 'Unknown property.'}, status=404)
        try:
            return JsonResponse(self._grid(prop))
        except services.BudgetError as exc:
            return JsonResponse({'error': str(exc)}, status=400)

    def post(self, request, pk):
        prop = self._prop(request)
        if not prop:
            return JsonResponse({'error': 'Unknown property.'}, status=404)
        if not can_edit_budget(request.user):
            return JsonResponse({'error': f'Only an Owner, Admin or Manager can change {self.plan.noun_plural}.'}, status=403)
        try:
            body = json.loads(request.body or '{}')
            if body.get('op') == 'set':
                services.set_cell(self.version, prop, body.get('row'), parse_int(body.get('month')) or 0,
                                  body.get('metric'), body.get('value'), request.user, day=parse_int(body.get('day')),
                                  currency=self._currency())
            elif body.get('op') == 'batch':
                services.set_cells(self.version, prop, body.get('changes'), request.user, currency=self._currency())
            elif body.get('op') == 'adjust':
                services.adjust(self.version, prop, metric=body.get('metric'), percent=float(body.get('percent') or 0),
                                row_key=body.get('row') or None, month=parse_int(body.get('month')), user=request.user,
                                currency=self._currency())
            elif body.get('op') == 'add_currency':
                code = (body.get('code') or '').strip().upper()
                services.add_currency(self.version, prop, code, body.get('rate'), request.user, source=body.get('source'))
                return JsonResponse(services.grid(self.version, prop, _rooms([prop.resort]).get(prop.resort.upper()) or None,
                                                  parse_int(request.GET.get('month')) or None, code))
            elif body.get('op') == 'remove_currency':
                services.remove_currency(self.version, prop, body.get('code'), request.user)
                return JsonResponse(services.grid(self.version, prop, _rooms([prop.resort]).get(prop.resort.upper()) or None,
                                                  parse_int(request.GET.get('month')) or None, None))
            else:
                raise services.BudgetError('Unknown change.')
        except services.BudgetError as exc:
            return JsonResponse({'error': str(exc)}, status=400)
        except (ValueError, TypeError):
            return JsonResponse({'error': 'Enter a number.'}, status=400)
        return JsonResponse(self._grid(prop))
