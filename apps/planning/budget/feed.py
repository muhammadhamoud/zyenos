"""
The budget in force as daily running totals per property, for the Dashboard's Budget row.

Read from the portal's own tables (the same figures as `dashboard.budget`): for each property and year
the budget in force, i.e. its most specific active version (property, else cluster, else organization).
A month of a budget by month is spread evenly over its days. Capacity is the budget's rooms available
(capacity lines) where entered, else 0 (the Dashboard then uses the actual rooms).
Only lines in the property's own currency count (the currency of its actuals).
Cached per property, year and version until that version changes (its id and last change).
"""

from __future__ import annotations

import calendar
from datetime import date, timedelta

from django.core.cache import cache
from django.db.models import Max

from apps.analytics.metrics.services.dashboard_feed import Series, _running
from apps.planning.budget.currency import base_currency
from apps.planning.budget.models import BudgetLine, BudgetVersion, budgets_in_force

KEY = 'budget:series:v3:{resort}:{currency}:{year}:{version}:{stamp}'
SECONDS = 7 * 24 * 3600


def _active(props, years, kind=BudgetVersion.Kind.BUDGET):
    """{(property id, year): (version id, stamp)} for the versions in force (budgets, or user forecasts)."""
    winners = budgets_in_force(props, years, kind)
    ids = {v.pk for v in winners.values()}
    last = dict(BudgetLine.objects.filter(version_id__in=ids).values('version_id').annotate(m=Max('updated_at')).values_list('version_id', 'm'))
    out = {}
    for k, v in winners.items():
        stamp = max(x for x in (v.updated_at, last.get(v.pk)) if x)
        out[k] = (v.pk, stamp.isoformat())
    return out


def _year_series(version_id, prop_id, year, currency=None) -> list[list[float]]:
    """[[nights, room revenue, total revenue, capacity]] for every day of the year, in one currency
    (the property's own, the currency of its actuals)."""
    first = date(year, 1, 1)
    days = [[0.0, 0.0, 0.0, 0.0] for _ in range(366 if calendar.isleap(year) else 365)]
    for period, gran, line_type, nights, revenue in BudgetLine.objects.filter(version_id=version_id, property_id=prop_id, **({'currency': currency} if currency else {}))             .values_list('period', 'granularity', 'line_type', 'room_nights', 'revenue').iterator():
        if gran == BudgetLine.Granularity.MONTH:
            n = calendar.monthrange(period.year, period.month)[1]
            targets = [(period + timedelta(days=i) - first).days for i in range(n)]
        else:
            n, targets = 1, [(period - first).days]
        for t in targets:
            if line_type == BudgetLine.LineType.CAPACITY:
                days[t][3] += float(nights or 0) / n
                continue
            if line_type == BudgetLine.LineType.SEGMENT:
                days[t][0] += float(nights or 0) / n
                days[t][1] += float(revenue or 0) / n
            days[t][2] += float(revenue or 0) / n
    return days


def budget_series(props, start: date, end: date, kind=BudgetVersion.Kind.BUDGET) -> dict[str, Series]:
    """{resort: Series} for properties with a budget (or user forecast: kind) in force in every year the period touches."""
    years = list(range(start.year, end.year + 1))
    props = [p for p in props if p.resort]
    active = _active(props, years, kind)
    out = {}
    for p in props:
        if not all((p.pk, y) in active for y in years):
            continue
        days = []
        for y in years:
            vid, stamp = active[(p.pk, y)]
            code = base_currency(p)
            key = KEY.format(resort=p.resort.upper(), currency=code, year=y, version=vid, stamp=stamp)
            part = cache.get(key)
            if part is None:
                part = _year_series(vid, p.id, y, code)
                cache.set(key, part, SECONDS)
            days.extend(part)
        if not any(d[0] or d[2] for d in days):
            continue
        out[p.resort.upper()] = Series(
            first=date(years[0], 1, 1).toordinal(),
            nights=_running(d[0] for d in days),
            revenue=_running(d[1] for d in days),
            total_revenue=_running(d[2] for d in days),
            capacity=_running(d[3] for d in days),
        )
    return out
