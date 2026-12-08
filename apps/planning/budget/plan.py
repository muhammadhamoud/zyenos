"""
Budget, (user) Forecast and Actual update share the same pages, services and tables (`BudgetVersion.kind`). A Plan
names the kind and its words and URL names, for views and templates (`plan` in the context).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from django.urls import reverse

from apps.planning.budget.models import BudgetVersion

URL_NAMES = ('home', 'template', 'template_job', 'template_file', 'version_create', 'version', 'upload', 'action', 'editor', 'grid', 'trend_days')


@dataclass(frozen=True)
class Plan:
    kind: str
    ns: str             # URL namespace
    Label: str          # "Budget"
    noun: str           # "budget"
    noun_plural: str
    Label_plural: str
    home_name: str = ''  # URL name of the page that lists the versions
    u: dict = field(default_factory=dict)

    def url(self, name, **kwargs) -> str:
        return reverse(self.u[name], kwargs=kwargs or None)

    @property
    def is_forecast(self) -> bool:
        return self.kind == BudgetVersion.Kind.FORECAST

    @property
    def is_actual(self) -> bool:
        """Actual update: the four extra lines, by month, started months only (actuals.py)."""
        return self.kind == BudgetVersion.Kind.ACTUAL

    def years(self) -> list[int]:
        """The years a version of this kind can be for."""
        from apps.planning.base import planning_years
        from apps.planning.budget import actuals
        return actuals.years() if self.is_actual else planning_years()

    def year(self, value) -> int:
        """A year from a request, if this kind allows it; else this year."""
        from django.utils import timezone
        from apps.core.common.http import parse_int
        y = parse_int(value)
        return y if y in self.years() else timezone.localdate().year


def _plan(kind, ns, label, home, noun=None):
    names = {n: f'{ns}:{n.replace("_", "-")}' for n in URL_NAMES}
    names['home'] = home
    noun = noun or label.lower()
    return Plan(kind=kind, ns=ns, Label=label, noun=noun, noun_plural=noun + 's',
                Label_plural=label + 's', home_name=home, u=names)


PLANS = {
    BudgetVersion.Kind.BUDGET: _plan(BudgetVersion.Kind.BUDGET, 'budget', 'Budget', 'budget:home'),
    BudgetVersion.Kind.FORECAST: _plan(BudgetVersion.Kind.FORECAST, 'forecast', 'Forecast', 'forecast:home'),
    BudgetVersion.Kind.ACTUAL: _plan(BudgetVersion.Kind.ACTUAL, 'actual', 'Actual update', 'actual:home'),
}


def plan_of(kind_or_version) -> Plan:
    kind = getattr(kind_or_version, 'kind', kind_or_version)
    return PLANS.get(kind, PLANS[BudgetVersion.Kind.BUDGET])
