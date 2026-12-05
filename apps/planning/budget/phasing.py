"""
Daily phasing: spread a property's monthly budget over the days of each month.

Phasing turns the property's lines in a version into lines by day; each month keeps its exact totals
(room nights, room revenue, extra lines, rooms available), only the split over the days changes.
Methods (BudgetPhasing.Method):
- even:        every day of the month the same;
- weekday_ly:  last year's weekday mix of the property (average room nights, and room revenue, per
               weekday over the whole of last year; 100 = average day);
- weekday:     weekday weights typed by the user (Mon..Sun, 100 = average day), for nights and revenue;
- last_year:   last year day by day, aligned on the weekday (the same weekday 52 weeks earlier, i.e.
               364 days back), so events and holidays of last year shape the month.
Every currency of the property is phased the same way (so room nights stay equal across currencies).
Room nights follow the nights pattern, room revenue and the extra lines the revenue pattern (so daily
ADR can differ), rooms available are always spread evenly. A month without last year's figures (or with
all weights zero) is spread evenly; the result says which months.

`to_months` folds the days back into one line per month (a budget by month is spread evenly where used).
After phasing, the editor changes a month in proportion to its days, so the pattern is kept; lines
created later in a phased month follow the same pattern. Single days can be changed in the editor's
day view (that marks the phasing as edited by hand).
"""

from __future__ import annotations

import calendar
from collections import defaultdict
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction

from apps.planning.budget.models import BudgetLine, BudgetPhasing

L, G, M = BudgetLine.LineType, BudgetLine.Granularity, BudgetPhasing.Method
CENT = Decimal('0.01')
ALIGN = timedelta(days=364)          # same weekday, 52 weeks earlier
WEEKDAYS = [calendar.day_abbr[i] for i in range(7)]


class PhasingError(Exception):
    """A refused phasing; the message is shown to the user."""


def _q2(v) -> Decimal:
    return Decimal(v).quantize(CENT, rounding=ROUND_HALF_UP)


def split(total, weights) -> list[Decimal]:
    """total split by weights in cents, exact sum: each day gets its share rounded down, and the cents left
    over go one by one to the days with the biggest remainders (largest remainder method)."""
    cents = int(_q2(total or 0) * 100)
    sign, cents = (-1 if cents < 0 else 1), abs(cents)
    w = [max(Decimal(repr(float(x or 0))), Decimal(0)) for x in weights]
    s = sum(w)
    if s <= 0:
        w, s = [Decimal(1)] * len(weights), Decimal(len(weights))
    exact = [cents * x / s for x in w]
    base = [int(e) for e in exact]
    for i in sorted(range(len(w)), key=lambda i: exact[i] - base[i], reverse=True)[:cents - sum(base)]:
        base[i] += 1
    return [(Decimal(sign * b) / 100).quantize(CENT) for b in base]


def _ly_daily(prop, first: date, last: date) -> dict | None:
    """{day: (room nights, room revenue)} of the property's actuals, or None when the source is missing."""
    try:
        from apps.analytics.metrics.services.dashboard_feed import series, source_ready, statuses
        if not prop.resort or not source_ready():
            return None
        r = prop.resort.upper()
        s = series([r], statuses([r])).get(r)
    except Exception:  # noqa: BLE001 - actuals are optional; the caller reports it
        return None
    if not s:
        return None
    out, d = {}, first
    while d <= last:
        t = s.total(d, d)
        if t['days']:
            out[d] = (t['nights'], t['revenue'])
        d += timedelta(days=1)
    return out


def ly_weekday_mix(prop, year: int) -> dict | None:
    """{'nights': [Mon..Sun], 'revenue': [...]} from last year's actuals, 100 = average day; None without data."""
    days = _ly_daily(prop, date(year - 1, 1, 1), date(year - 1, 12, 31))
    if not days:
        return None
    out = {}
    for k, kind in enumerate(('nights', 'revenue')):
        tot, cnt = [0.0] * 7, [0] * 7
        for d, v in days.items():
            tot[d.weekday()] += v[k]
            cnt[d.weekday()] += 1
        avg = [tot[i] / cnt[i] if cnt[i] else 0.0 for i in range(7)]
        mean = sum(avg) / 7
        if mean <= 0:
            return None
        out[kind] = [round(100 * a / mean, 1) for a in avg]
    return out


def clean_weights(values) -> list[float]:
    try:
        w = [float(str(v).replace(',', '').strip() or 0) for v in values]
    except (TypeError, ValueError):
        raise PhasingError('Weekday weights must be numbers (100 = an average day).')
    if len(w) != 7 or any(x < 0 for x in w) or not any(w):
        raise PhasingError('Give seven weekday weights, Monday to Sunday, none negative and not all zero.')
    return w


class Pattern:
    """Day weights of one property and year for a method."""

    def __init__(self, prop, year: int, method: str, weights: dict | None = None):
        if method not in M.values:
            raise PhasingError('Unknown phasing method.')
        self.prop, self.year, self.method = prop, year, method
        self.fallback: set[int] = set()
        self.weights = {}
        self._ly = None
        if method == M.WEEKDAY:
            w = clean_weights((weights or {}).get('nights') or [])
            self.weights = {'nights': w, 'revenue': clean_weights((weights or {}).get('revenue') or w)}
        elif method == M.WEEKDAY_LY:
            self.weights = (weights if weights and weights.get('nights') else None) or ly_weekday_mix(prop, year)
            if not self.weights:
                raise PhasingError(f'{prop.resort}: no actuals for {year - 1}, so there is no weekday mix to use. Use your own weights or spread evenly.')
        elif method == M.LAST_YEAR:
            self._ly = _ly_daily(prop, date(year, 1, 1) - ALIGN, date(year, 12, 31) - ALIGN)
            if not self._ly:
                raise PhasingError(f'{prop.resort}: no actuals for {year - 1}, so last year cannot be followed. Use a weekday pattern or spread evenly.')

    @classmethod
    def of(cls, phasing):
        """The pattern a saved phasing used (None when it can no longer be built)."""
        try:
            return cls(phasing.property, phasing.version.year, phasing.method, phasing.weights)
        except PhasingError:
            return None

    def days(self, month: int, kind: str) -> list[float]:
        """Weights for every day of the month; kind 'nights', 'revenue' or 'even'."""
        n = calendar.monthrange(self.year, month)[1]
        dates = [date(self.year, month, d) for d in range(1, n + 1)]
        if kind == 'even' or self.method == M.EVEN:
            return [1.0] * n
        if self.method in (M.WEEKDAY, M.WEEKDAY_LY):
            w = [float(self.weights[kind][d.weekday()]) for d in dates]
        else:
            k = 0 if kind == 'nights' else 1
            w = [float((self._ly.get(d - ALIGN) or (0, 0))[k]) for d in dates]
        if sum(x for x in w if x > 0) <= 0:
            self.fallback.add(month)
            return [1.0] * n
        return w

    def for_line(self, line_type, month: int) -> dict:
        if line_type == L.CAPACITY:
            even = self.days(month, 'even')
            return {'room_nights': even, 'revenue': even}
        if line_type == L.SEGMENT:
            return {'room_nights': self.days(month, 'nights'), 'revenue': self.days(month, 'revenue')}
        rev = self.days(month, 'revenue')
        return {'room_nights': rev, 'revenue': rev}


def _totals(version, prop):
    """{(currency, line type, segment, month): [nights or None, revenue]} of the property's lines, locked."""
    tot = defaultdict(lambda: [None, Decimal(0)])
    for l in BudgetLine.objects.select_for_update().filter(version=version, property=prop):
        t = tot[(l.currency, l.line_type, l.segment_id, l.period.month)]
        if l.room_nights is not None:
            t[0] = (t[0] or Decimal(0)) + l.room_nights
        t[1] += l.revenue or 0
    return tot


def apply_pattern(version, prop, pattern: Pattern, user) -> int:
    """Rewrite the property's lines by day with the pattern (no transaction, no publishing). Returns lines."""
    tot = _totals(version, prop)
    if not tot:
        raise PhasingError(f'{prop.resort} has no figures in this version yet.')
    BudgetLine.objects.filter(version=version, property=prop).delete()
    year, new = version.year, []
    for (code, lt, sid, month), (nights, revenue) in sorted(tot.items(), key=lambda kv: (kv[0][0], kv[0][1], kv[0][2] or 0, kv[0][3])):
        n = calendar.monthrange(year, month)[1]
        w = pattern.for_line(lt, month)
        ns = split(nights, w['room_nights']) if nights is not None else [None] * n
        rs = split(revenue, w['revenue'])
        for i in range(n):
            new.append(BudgetLine(version=version, property=prop, line_type=lt, segment_id=sid, granularity=G.DAY,
                                  period=date(year, month, i + 1), currency=code, room_nights=ns[i], revenue=rs[i], updated_by=user))
    BudgetLine.objects.bulk_create(new, batch_size=2000)
    BudgetPhasing.objects.update_or_create(version=version, property=prop, defaults={
        'method': pattern.method, 'weights': pattern.weights if pattern.method in (M.WEEKDAY, M.WEEKDAY_LY) else {},
        'edited_days': False, 'updated_by': user})
    return len(new)


def fold_to_months(version, prop, user) -> int:
    """Rewrite the property's lines as one per month (no transaction, no publishing). Returns lines."""
    tot = _totals(version, prop)
    BudgetLine.objects.filter(version=version, property=prop).delete()
    new = [BudgetLine(version=version, property=prop, line_type=lt, segment_id=sid, granularity=G.MONTH,
                      period=date(version.year, month, 1), currency=code, room_nights=nights, revenue=revenue, updated_by=user)
           for (code, lt, sid, month), (nights, revenue) in tot.items()]
    BudgetLine.objects.bulk_create(new, batch_size=2000)
    BudgetPhasing.objects.filter(version=version, property=prop).delete()
    return len(new)


@transaction.atomic
def phase(version, props, method: str, user, weights: dict | None = None) -> dict:
    """Phase (or, with method 'month', fold back) each property that has figures. All or none.
    Returns {'properties': [resort], 'lines': n, 'fallback': {resort: [month numbers]}, 'skipped': [resort]}."""
    from apps.planning.budget.services import BudgetError, touch
    if not version.is_editable:
        raise BudgetError('Only a draft can be changed.')
    done, skipped, fallback, lines = [], [], {}, 0
    with_lines = set(BudgetLine.objects.filter(version=version, property__in=props).values_list('property_id', flat=True).distinct())
    for p in props:
        if p.id not in with_lines:
            skipped.append(p.resort)
            continue
        try:
            if method == 'month':
                lines += fold_to_months(version, p, user)
            else:
                pattern = Pattern(p, version.year, method, weights)
                lines += apply_pattern(version, p, pattern, user)
                if pattern.fallback:
                    fallback[p.resort] = sorted(pattern.fallback)
        except PhasingError as exc:
            raise BudgetError(str(exc))
        done.append(p)
    if not done:
        raise BudgetError('None of these properties has figures in this version yet.')
    touch(version, user, [p.id for p in done])
    return {'properties': [p.resort for p in done], 'lines': lines, 'fallback': fallback, 'skipped': skipped}


def label(phasing, granularity) -> str:
    """How a property's budget is spread over its days, in words."""
    if granularity == G.MONTH:
        return 'By month (spread evenly)'
    if granularity != G.DAY:
        return ''
    if not phasing:
        return 'By day (as loaded)'
    return phasing.get_method_display() + (', days changed by hand' if phasing.edited_days else '')
