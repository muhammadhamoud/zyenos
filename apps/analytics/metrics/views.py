from django.utils import timezone
from django.utils.dateparse import parse_date
from django.utils.http import urlencode

from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import TemplateView

from apps.analytics.metrics import home_sections
from apps.analytics.metrics.services import dashboard_feed
from apps.analytics.metrics.services.periods import resolve_period_range
from apps.core.common.access import (
    can_view_dashboard, can_view_dataops, can_view_mappings, deny_access, get_accessible_properties, user_is_site_owner,
)
from apps.core.common.mixins import BreadcrumbMixin
from apps.properties.core.scope import get_scope

PERIOD_LABELS = {
    'MTD': 'Month to date', 'TM': 'This month', 'LM': 'Last month', 'YTD': 'Year to date',
    'YTG': 'Year to go', 'FY': 'Full year', 'LY': 'Last year', '12M': 'Last 12 months',
}


class MetricsView(LoginRequiredMixin, BreadcrumbMixin, TemplateView):
    """The Dashboard: room revenue / RevPAR, business volume and room rate for the working scope,
    then Apps, then Mappings & settings and Data management."""

    template_name = "analytics/metrics.html"
    analytics_label = "Dashboard"
    page_title = "Dashboard"
    period_options = ["MTD", "TM", "LM", "YTD", "YTG", "FY", "LY", "12M"]
    default_period = "TM"   # the Dashboard opens on This month

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not can_view_dashboard(request.user):
            return deny_access(request, 'You do not have access to analytics.')
        return super().dispatch(request, *args, **kwargs)

    def get_breadcrumbs(self):
        return []  # the home page: no breadcrumb

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        properties, scope_label = self.get_properties()
        period, start, end, is_custom = self.get_period()
        resorts = [p.resort.upper() for p in properties if p.resort]

        perf = dashboard_feed.performance(resorts, start, end, props=[p for p in properties if p.resort])
        state = {'period': period}
        if self.request.GET.get('property'):
            state['property'] = self.request.GET['property']
        period_links = [
            {'label': p, 'title': PERIOD_LABELS[p], 'querystring': urlencode({**state, 'period': p}),
             'is_active': p == period and not is_custom}
            for p in self.period_options
        ]
        today = timezone.localdate()
        fresh = dashboard_feed.freshness(perf['status'], today) if perf['status'] else []
        as_of = [f['data_as_of'] for f in fresh if f['data_as_of']]

        context.update(
            breadcrumbs=self.get_breadcrumbs(),
            page_title=self.page_title,  # header title (there is no breadcrumb to take it from)
            scope_label=scope_label,
            scope_count=len(properties),
            perf=perf,
            cards=perf['cards'],
            period=period,
            period_label='Custom range' if is_custom else PERIOD_LABELS.get(period, period),
            period_links=period_links,
            period_state=state,
            start_date=start, end_date=end, is_custom_range=is_custom,
            data_as_of=min(as_of) if as_of else None,
            data_as_of_latest=max(as_of) if as_of else None,
            is_site_owner=user_is_site_owner(user),
            show_mappings=can_view_mappings(user),
            mapping=home_sections.mapping_summary(user, [p.id for p in properties]) if can_view_mappings(user) else None,
            show_dataops=can_view_dataops(user),
            freshness=fresh[:8],
            freshness_more=max(0, len(fresh) - 8),
            freshness_behind=sum(1 for f in fresh if f['tone'] != 'ok'),
            no_resort=[p for p in properties if not p.resort][:5],
            apps=home_sections.visible_apps(user, self.report_groups()),
        )
        return context

    def report_groups(self):
        """The scope's report groups; left on the request so the header's context processor reuses them."""
        from apps.powerbi.embedded.selectors import get_accessible_report_groups, scope_property_ids
        groups = getattr(self.request, '_accessible_report_groups', None)
        if groups is None:
            groups = list(get_accessible_report_groups(self.request.user, property_ids=scope_property_ids(self.request)))
            self.request._accessible_report_groups = groups
        return groups

    def get_properties(self):
        """?property=<id> (one accessible property) or else the navbar's working scope."""
        raw = self.request.GET.get('property')
        if raw and raw.isdigit():
            prop = get_accessible_properties(self.request.user).filter(pk=int(raw)).first()
            if prop:
                return [prop], prop.name
        scope = get_scope(self.request)
        return (scope.properties, scope.label) if scope else ([], '')

    @staticmethod
    def _date(raw):
        try:
            return parse_date(raw) if raw else None
        except ValueError:  # well-formed but impossible, e.g. 2026-02-30
            return None

    def get_period(self):
        start, end = self._date(self.request.GET.get('start_date')), self._date(self.request.GET.get('end_date'))
        if start and end and start > end:
            start, end = end, start
        period = self.request.GET.get('period') or self.default_period
        if period not in self.period_options:
            period = self.default_period
        rng = resolve_period_range(period=period, today=timezone.localdate(), start_date=start, end_date=end)
        return period, rng.start_date, rng.end_date, bool(start and end)
