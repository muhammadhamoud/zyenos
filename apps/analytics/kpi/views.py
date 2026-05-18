from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import HttpResponseForbidden
from django.urls import reverse
from django.views.generic import TemplateView
from django.contrib.auth.views import redirect_to_login

from apps.analytics.kpi.forms import DashboardFilterForm
from apps.analytics.kpi.services.dashboard_builders import (
    build_daily_occupancy_context,
    build_executive_overview_context,
    build_goals_context,
    build_property_performance_context,
    build_revenue_performance_context,
)
from apps.core.common.access import can_view_dashboard
from apps.core.common.mixins import BreadcrumbMixin


class AnalyticsBaseView(LoginRequiredMixin, BreadcrumbMixin, TemplateView):
    filter_form_class = DashboardFilterForm
    builder = None
    page_title = ''
    analytics_label = ''

    def dispatch(self, request, *args, **kwargs):
        if not can_view_dashboard(request.user):
            # return HttpResponseForbidden('You do not have access to analytics.')
            return redirect_to_login(request.get_full_path(), login_url="login")
        return super().dispatch(request, *args, **kwargs)

    def get_filter_form(self):
        return self.filter_form_class(self.request.GET or None, user=self.request.user)

    def get_breadcrumbs(self):
        return [('Dashboard', reverse('dashboard:home')), ('Analytics', ''), (self.analytics_label or self.page_title, '')]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        filter_form = self.get_filter_form()
        property_obj = start_date = end_date = None
        if filter_form.is_valid():
            property_obj = filter_form.cleaned_data.get('property')
            start_date = filter_form.cleaned_data.get('start_date')
            end_date = filter_form.cleaned_data.get('end_date')
        builder_context = self.builder(self.request.user, property_obj=property_obj, start_date=start_date, end_date=end_date)
        context.update(builder_context)
        context['filter_form'] = filter_form
        context['breadcrumbs'] = self.get_breadcrumbs()
        return context


class ExecutiveOverviewView(AnalyticsBaseView):
    template_name = 'analytics/executive_overview.html'
    builder = staticmethod(build_executive_overview_context)
    analytics_label = 'Executive overview'


class DailyOccupancyView(AnalyticsBaseView):
    template_name = 'analytics/daily_occupancy.html'
    builder = staticmethod(build_daily_occupancy_context)
    analytics_label = 'Daily occupancy'


class RevenuePerformanceView(AnalyticsBaseView):
    template_name = 'analytics/revenue.html'
    builder = staticmethod(build_revenue_performance_context)
    analytics_label = 'Revenue performance'


class PropertyPerformanceView(AnalyticsBaseView):
    template_name = 'analytics/property_performance.html'
    builder = staticmethod(build_property_performance_context)
    analytics_label = 'Property performance'


class GoalsAchievementView(AnalyticsBaseView):
    template_name = 'analytics/goals.html'
    builder = staticmethod(build_goals_context)
    analytics_label = 'Goals & achievements'

   