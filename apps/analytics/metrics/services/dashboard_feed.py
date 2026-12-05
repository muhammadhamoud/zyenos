"""
High-level room performance for the Dashboard, read from schema `dashboard` (scripts/dashboard_views.sql).

Minimal feed, cached until the data changes:
- `dashboard.property_status` (one row per property) is read at most once a minute per scope. Its
  `loaded_at` (last successful load) is the version of that property's data.
- `dashboard.property_daily` is read once per property and version: the daily rows become running
  totals stored in the cache, so any period of any scope is answered from the cache with two
  look-ups per property. A new load gives a new version, which is read once again.
"""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import accumulate

from django.conf import settings
from django.core.cache import cache
from django.db import connection
from apps.core.common.dbvendor import opera_data_available

log = logging.getLogger(__name__)

STATUS_SECONDS = 60
SERIES_SECONDS = 7 * 24 * 3600   # replaced on the next load anyway; this only bounds old versions
SERIES_KEY = 'dashboard:series:v1:{resort}:{version}'


def schema() -> str:
    return settings.OPERA_DASHBOARD_SCHEMA


def _rows(sql, params=()):
    if not opera_data_available():
        return []
    with connection.cursor() as cur:
        cur.execute(sql, params)
        cols = [c.name for c in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]


_READY = False


def source_ready() -> bool:
    """True once scripts/dashboard_views.sql has been run (and portal_app may read it)."""
    global _READY
    if not opera_data_available():
        return False
    if not _READY:
        try:
            _READY = _rows(
                "select to_regclass(%s) is not null and to_regclass(%s) is not null "
                "and has_schema_privilege(%s, 'USAGE') as ok",
                [f'{schema()}.property_daily', f'{schema()}.property_status', schema()],
            )[0]['ok']
        except Exception:  # noqa: BLE001 - a missing schema must not break the page
            log.exception('dashboard source check failed')
            return False
    return _READY


def statuses(resorts: list[str]) -> dict[str, dict]:
    """{resort: {'total_rooms', 'data_as_of', 'loaded_at'}}, cached a minute per set of properties."""
    resorts = sorted({r.upper() for r in resorts if r})
    if not resorts:
        return {}
    key = 'dashboard:status:' + hashlib.md5(','.join(resorts).encode()).hexdigest()
    hit = cache.get(key)
    if hit is not None:
        return hit
    rows = _rows(
        f'select upper(resort) as resort, total_rooms, data_as_of, loaded_at '
        f'from {schema()}.property_status where upper(resort) = any(%s)',
        [resorts],
    )
    result = {r['resort']: r for r in rows}
    cache.set(key, result, STATUS_SECONDS)
    return result


def _version(status: dict) -> str:
    stamp = status.get('loaded_at') or status.get('data_as_of')
    return stamp.isoformat() if stamp else 'none'


@dataclass
class Series:
    """Running totals from `first` (a date ordinal); index 0 is the zero before the first day."""
    first: int
    nights: list
    revenue: list
    total_revenue: list
    capacity: list

    def total(self, start: date, end: date) -> dict:
        lo = max(start.toordinal(), self.first) - self.first
        hi = min(end.toordinal(), self.first + len(self.nights) - 2) - self.first
        if hi < lo:
            return {'nights': 0.0, 'revenue': 0.0, 'total_revenue': 0.0, 'capacity': 0.0, 'days': 0}
        return {
            'nights': self.nights[hi + 1] - self.nights[lo],
            'revenue': self.revenue[hi + 1] - self.revenue[lo],
            'total_revenue': self.total_revenue[hi + 1] - self.total_revenue[lo],
            'capacity': self.capacity[hi + 1] - self.capacity[lo],
            'days': hi - lo + 1,
        }


def _running(values):
    return [0.0, *accumulate(float(v or 0) for v in values)]


def series(resorts: list[str], status: dict[str, dict]) -> dict[str, Series]:
    """Running totals per property: from the cache, reading only properties whose data changed."""
    keys = {r: SERIES_KEY.format(resort=r, version=_version(status[r])) for r in resorts if r in status}
    found = cache.get_many(list(keys.values()))
    out = {r: found[k] for r, k in keys.items() if k in found}
    missing = [r for r in keys if r not in out]
    if missing:
        rows = _rows(
            f'select upper(resort) as resort, stay_date, capacity, room_nights, room_revenue, total_revenue '
            f'from {schema()}.property_daily where upper(resort) = any(%s) order by 1, 2',
            [missing],
        )
        by_resort: dict[str, list] = {}
        for row in rows:
            by_resort.setdefault(row['resort'], []).append(row)
        fresh = {}
        for resort in missing:
            days = by_resort.get(resort, [])
            if not days:
                continue
            out[resort] = fresh[keys[resort]] = Series(
                first=days[0]['stay_date'].toordinal(),
                nights=_running(d['room_nights'] for d in days),
                revenue=_running(d['room_revenue'] for d in days),
                total_revenue=_running(d['total_revenue'] for d in days),
                capacity=_running(d['capacity'] for d in days),
            )
        cache.set_many(fresh, SERIES_SECONDS)
    return out


def last_year(day: date) -> date:
    try:
        return day.replace(year=day.year - 1)
    except ValueError:  # 29 Feb
        return day.replace(year=day.year - 1, day=28)


def period_totals(all_series: dict[str, Series], start: date, end: date) -> dict:
    total = {'nights': 0.0, 'revenue': 0.0, 'total_revenue': 0.0, 'capacity': 0.0, 'properties': 0}
    for s in all_series.values():
        part = s.total(start, end)
        if part['days']:
            total['properties'] += 1
        for k in ('nights', 'revenue', 'total_revenue', 'capacity'):
            total[k] += part[k]
    return total


# ---------------------------------------------------------------- presentation

def _div(a, b):
    return a / b if b else None


def money(v):
    if v is None:
        return '–'
    a = abs(v)
    for size, suffix in ((1e9, 'B'), (1e6, 'M')):
        if a >= size:
            return f'{v / size:,.2f} {suffix}'
    if a >= 1e4:
        return f'{v / 1e3:,.1f} K'
    return f'{v:,.0f}'


def fmt(value, unit):
    if value is None:
        return '–'
    if unit == 'percent':
        return f'{value:.1f}%'
    if unit == 'count':
        return f'{value:,.0f}'
    return money(value)


def _measures(t):
    return {
        'revenue': t['revenue'],
        'revpar': _div(t['revenue'], t['capacity']),
        'occupancy': None if not t['capacity'] else 100 * t['nights'] / t['capacity'],
        'nights': t['nights'],
        'adr': _div(t['revenue'], t['nights']),
        'total_revenue': t['total_revenue'],
    }


CARDS = [
    ('room_revenue', 'Room revenue', 'revenue', [('revenue', 'Revenue', 'currency'), ('revpar', 'RevPAR', 'currency')]),
    ('business_volume', 'Business volume', 'volume', [('occupancy', 'Occupancy', 'percent'), ('nights', 'Nights', 'count')]),
    ('room_rate', 'Room rate', 'rate', [('adr', 'ADR', 'currency')]),
]


# The four comparison rows under each value, in the order of the original cards.
COMPARISONS = [
    ('budget', 'Budget', 'from-brand-500 to-violet-500'),
    ('forecast', 'Forecast', 'from-cyan-500 to-sky-500'),
    ('stly', 'Same Time LY', 'from-emerald-500 to-teal-500'),
    ('ly', 'Actual LY', 'from-amber-400 to-orange-500'),
]


def _compare_row(label, bar, current, reference, unit, note=None):
    """One comparison: reference value, change (% or, for occupancy, points) and progress bar width."""
    row = {'label': label, 'bar': bar, 'note': note, 'loaded': reference is not None,
           'value': fmt(reference, unit) if reference is not None else '–',
           'change': None, 'change_label': '', 'progress': 0}
    if reference is None or current is None:
        return row
    if unit == 'percent':
        row['change'] = current - reference
        row['change_label'] = f'{row["change"]:+.1f} pts'
    elif reference:
        row['change'] = 100 * (current - reference) / abs(reference)
        row['change_label'] = f'{row["change"]:+.1f}%'
    if reference > 0:
        row['progress'] = round(min(100.0, 100 * current / reference), 1)
    return row


def build_cards(cy: dict, refs: dict | None = None) -> list[dict]:
    """The three boxes, each with its metric tabs: the value for `cy`, then Budget, Forecast,
    Same Time LY and Actual LY. `refs` = {'budget'|'forecast'|'stly'|'ly': {'ref': totals,
    'base': actual totals of the same properties (like for like), 'note': text or None}}.
    A comparison without an entry shows "Not loaded yet"."""
    now = _measures(cy)
    prepared = {k: (_measures(v['ref']), _measures(v.get('base') or cy), v.get('note'))
                for k, v in (refs or {}).items() if v and v.get('ref')}
    cards = []
    for key, title, icon, options in CARDS:
        opts = []
        for mkey, label, unit in options:
            rows = []
            for ckey, clabel, bar in COMPARISONS:
                ref, base, note = prepared.get(ckey, ({}, now, None))
                rows.append(_compare_row(clabel, bar, base[mkey], ref.get(mkey), unit, note))
            first = next((r for r in rows if r['change'] is not None), None)
            opts.append({
                'key': mkey, 'label': label, 'unit': unit, 'value': fmt(now[mkey], unit), 'rows': rows,
                # icon colour: ahead of / behind the first loaded comparison (budget first, as before)
                'tone': None if first is None else 'up' if first['change'] >= 0 else 'down',
            })
        cards.append({'key': key, 'title': title, 'icon': icon, 'options': opts})
    return cards


def compare(data: dict[str, Series], start: date, end: date) -> dict:
    """This period, and last year like for like: only properties with data on every day of last
    year's period count in the comparison (a property that opened mid-way would distort it)."""
    ly_start, ly_end = last_year(start), last_year(end)
    ly_days = (ly_end - ly_start).days + 1
    cy = period_totals(data, start, end)
    active = {r: s for r, s in data.items() if s.total(start, end)['days']}
    alike = {r: s for r, s in active.items() if s.total(ly_start, ly_end)['days'] == ly_days}
    if not alike:
        return {'cy': cy, 'ly': None}
    note = None if len(alike) == len(active) else f'like for like: {len(alike)} of {len(active)} properties'
    return {'cy': cy, 'ly': {'ref': period_totals(alike, ly_start, ly_end),
                             'base': period_totals(alike, start, end), 'note': note}}


def budget_ref(props, data: dict[str, Series], start: date, end: date, kind: str = 'budget') -> dict | None:
    """The budget (or, with kind='forecast', the user forecast) in force of the properties that have one
    for the period, against their actuals: like for like, only those properties' actuals count.
    Occupancy and RevPAR use the version's rooms available where entered, else the actual rooms."""
    from apps.planning.budget.feed import budget_series
    bud = budget_series(props, start, end, kind=kind)
    if not bud:
        return None
    ref = period_totals(bud, start, end)
    actual = {r: s for r, s in data.items() if r in bud}
    base = period_totals(actual, start, end)
    ref['capacity'] = sum(s.total(start, end)['capacity'] or (actual[r].total(start, end)['capacity'] if r in actual else 0)
                          for r, s in bud.items())
    with_data = sum(1 for s in data.values() if s.total(start, end)['days'])
    note = None if len(bud) >= with_data else f'like for like: {len(bud)} of {with_data} properties have a {kind}'
    return {'ref': ref, 'base': base, 'note': note}


def performance(resorts: list[str], start: date, end: date, props=None) -> dict:
    """Everything the boxes need for a scope and period. Never raises."""
    empty = {'ready': False, 'cards': build_cards(period_totals({}, start, end)), 'status': {}, 'has_data': False}
    if not resorts:
        return {**empty, 'ready': source_ready()}
    if not source_ready():
        return empty
    try:
        status = statuses(resorts)
        data = series(sorted(status), status)
        cmp = compare(data, start, end)
        cy = cmp['cy']
        refs = {'ly': cmp['ly']}
        for kind in (('budget', 'forecast') if props else ()):
            try:
                refs[kind] = budget_ref(props, data, start, end, kind)
            except Exception:  # noqa: BLE001 - a budget / forecast problem must not hide the actuals
                log.exception('dashboard %s failed', kind)
        return {
            'ready': True,
            'status': status,
            'has_data': bool(cy['properties']),
            'properties_with_data': cy['properties'],
            'cards': build_cards(cy, refs),
            'ly_start': last_year(start), 'ly_end': last_year(end),
        }
    except Exception:  # noqa: BLE001 - the dashboard must render even if the feed is unreachable
        log.exception('dashboard feed failed')
        return {**empty, 'error': True}


def freshness(status: dict[str, dict], today: date) -> list[dict]:
    """Per property: latest Opera business date and how far behind yesterday it is."""
    out = []
    for resort, s in sorted(status.items()):
        as_of = s.get('data_as_of')
        behind = (today - timedelta(days=1) - as_of).days if as_of else None
        tone = 'ok' if behind is not None and behind <= 0 else 'warn' if behind is not None and behind <= 2 else 'bad'
        out.append({'resort': resort, 'data_as_of': as_of, 'behind': behind, 'tone': tone, 'loaded_at': s.get('loaded_at')})
    return out
