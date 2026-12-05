"""
Month by month, per property: the budget (or user forecast) in force, the actual (with what is on the
books for the days still ahead) and last year, for the chart on the Budget / Forecast page.

Only sums go to the page (room nights, room revenue, rooms available), so the page can add up any
selection of properties and work out occupancy, ADR and RevPAR itself.
"""

from __future__ import annotations

import calendar
from datetime import date, timedelta

from apps.planning.budget import currency as cur


def _months(series, year, rooms):
    """[[nights, revenue, capacity] x 12] from a running-total Series; capacity falls back to rooms x days."""
    out = []
    for m in range(1, 13):
        start, end = date(year, m, 1), date(year, m, calendar.monthrange(year, m)[1])
        t = series.total(start, end) if series else {'nights': 0.0, 'revenue': 0.0, 'capacity': 0.0, 'days': 0}
        n_days = (end - start).days + 1
        cap = t['capacity']
        if rooms and t.get('days', n_days) < n_days and (t['nights'] or t['revenue']):
            cap = rooms * n_days          # month only partly in the data: use the whole month's rooms
        elif not cap and rooms and (t['nights'] or t['revenue']):
            cap = rooms * n_days
        out.append([round(t['nights'], 2), round(t['revenue'], 2), round(cap or 0, 2)])
    return out


def chart_data(props, year, budget, in_force, rooms) -> dict:
    """The page's chart payload. `budget`: {RESORT: Series} of the version in force; `in_force`:
    {(property id, year): version}; `rooms`: {RESORT: rooms}."""
    actual, status = {}, {}
    try:
        from apps.analytics.metrics.services import dashboard_feed as feed
        if feed.source_ready():
            resorts = [p.resort.upper() for p in props]
            status = feed.statuses(resorts)
            actual = feed.series(resorts, status)
    except Exception:  # noqa: BLE001 - actuals are optional (no dashboard schema yet)
        actual, status = {}, {}

    rows, as_of = [], None
    for p in sorted(props, key=lambda x: x.resort or ''):
        r = p.resort.upper()
        b, a = budget.get(r), actual.get(r)
        if not b and not a:
            continue
        n_rooms = rooms.get(r) or (status.get(r) or {}).get('total_rooms') or 0
        d = (status.get(r) or {}).get('data_as_of')
        if d and (as_of is None or d > as_of):
            as_of = d
        v = in_force.get((p.pk, year))
        rows.append({
            'id': p.pk, 'resort': p.resort, 'name': p.name, 'currency': cur.base_currency(p),
            'version': v.name if v else None, 'as_of': d.isoformat() if d else None,
            'budget': _months(b, year, n_rooms) if b else None,
            'actual': _months(a, year, n_rooms) if a else None,
            'ly': _months(a, year - 1, n_rooms) if a else None,
        })
    # index of the last month with actuals: months after it are only what is on the books
    if as_of is None:
        last_actual = -1
    elif as_of.year > year:
        last_actual = 11
    elif as_of.year < year:
        last_actual = -1
    else:
        last_actual = as_of.month - 1
    return {
        'year': year, 'months': [calendar.month_abbr[m] for m in range(1, 13)],
        'last_actual': last_actual, 'as_of': as_of.isoformat() if as_of else None,
        'properties': rows,
    }


def _days(series, first, n, rooms, shift=0):
    """[[nights, revenue, capacity] x n days] from `first`, read `shift` days earlier (364 = last year, same weekday)."""
    out = []
    for i in range(n):
        d = first + timedelta(days=i - shift)
        t = series.total(d, d) if series else {'nights': 0.0, 'revenue': 0.0, 'capacity': 0.0, 'days': 0}
        cap = t['capacity'] or ((rooms or 0) if (t['nights'] or t['revenue']) else 0)
        out.append([round(t['nights'], 2), round(t['revenue'], 2), round(cap, 2)])
    return out


def day_data(props, year, month, budget, rooms) -> dict:
    """One month by day, per property: the plan, the actual (+ on the books) and last year on the same weekday
    (364 days earlier). Read by the chart when it shows a month by day."""
    from apps.analytics.metrics.services import dashboard_feed as feed
    actual, status = {}, {}
    try:
        if feed.source_ready():
            resorts = [p.resort.upper() for p in props]
            status = feed.statuses(resorts)
            actual = feed.series(resorts, status)
    except Exception:  # noqa: BLE001
        actual, status = {}, {}
    first = date(year, month, 1)
    n = calendar.monthrange(year, month)[1]
    out = {}
    for p in props:
        r = p.resort.upper()
        b, a = budget.get(r), actual.get(r)
        if not b and not a:
            continue
        n_rooms = rooms.get(r) or (status.get(r) or {}).get('total_rooms') or 0
        out[p.pk] = {'budget': _days(b, first, n, n_rooms) if b else None,
                     'actual': _days(a, first, n, n_rooms) if a else None,
                     'ly': _days(a, first, n, n_rooms, shift=364) if a else None}
    return {'year': year, 'month': month, 'days': n,
            'weekdays': [(first + timedelta(days=i)).weekday() for i in range(n)], 'properties': out}
