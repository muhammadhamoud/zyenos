"""
Shared page shell for the Budget and Forecast apps: the working scope, a year, a dashboard band
and the setup sections. Each app describes its own sections; the page renders them as
placeholders until each section is built.
"""

from django.contrib.auth.mixins import LoginRequiredMixin
from django.urls import reverse
from django.utils import timezone
from django.views.generic import TemplateView

from apps.core.common.http import parse_int
from apps.core.common.mixins import BreadcrumbMixin
from apps.properties.core.scope import get_scope

YEARS_BACK = 1      # planning years: last year (for re-forecasts and comparison) ...
YEARS_AHEAD = 5     # ... this year and the next five


def planning_years() -> list[int]:
    """The years a budget or forecast can be planned for: last year to five years ahead."""
    this = timezone.localdate().year
    return list(range(this - YEARS_BACK, this + YEARS_AHEAD + 1))


def planning_year(value) -> int:
    """A year from a request, if it is a planning year; else this year."""
    y = parse_int(value)
    return y if y in planning_years() else timezone.localdate().year


class PlanningPageView(LoginRequiredMixin, BreadcrumbMixin, TemplateView):
    template_name = 'planning/page.html'
    page_title = ''
    intro = ''
    icon = ''
    sections: list[dict] = []      # {'key', 'title', 'icon', 'text', 'items': [...]}
    dashboard: list[dict] = []     # {'label', 'hint'}

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        scope = get_scope(self.request)
        year = planning_year(self.request.GET.get('year'))
        context.update(
            page_title=self.page_title,
            intro=self.intro,
            icon=self.icon,
            scope_label=scope.label if scope else '',
            scope_count=len(scope.properties) if scope else 0,
            year=year,
            years=planning_years(),
            sections=self.sections,
            dashboard=self.dashboard,
            breadcrumbs=[('Dashboard', reverse('analytics:metrics')), ('Budget & Forecast', ''), (self.page_title, '')],
        )
        return context
