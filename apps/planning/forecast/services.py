"""
System forecast: run it, keep it, read it, and apply it to a user forecast.

- calculate(props): trains on every property with booking history (one global model) and saves a run
  for each property asked for (`SystemForecastRun`, `is_latest`). Older runs keep their summary;
  their lines are dropped after KEEP_RUNS runs.
- latest_runs(props), month_table / day_table: what the System forecast page shows, by standard
  segment (or by market code), with actuals for the days already past.
- apply_to_version: copies the system forecast into a draft forecast version (BudgetVersion of kind
  forecast): actuals for the days up to the as-of date, the forecast after it, by standard segment,
  by month or by day as the property is in that version, from a chosen month to the end of the year.
"""

from __future__ import annotations

import calendar as cal
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.planning.forecast import data as fdata
from apps.planning.forecast.models import SystemForecastLine, SystemForecastRun

KEEP_RUNS = 10


class ForecastError(Exception):
    """A refused action; the message is shown to the user."""


def training_properties():
    """Every property with booking history (its resort has loaded data): the model learns from all of them."""
    from apps.properties.core.models import Property
    props = list(Property.objects.exclude(resort__isnull=True).exclude(resort='').select_related('organization'))
    loaded = fdata.loaded_resorts()
    return [p for p in props if p.resort.upper() in loaded]


def calculate(props, *, user=None, progress=None, backtest=True) -> dict:
    """Run the system forecast for these properties. Returns {'runs': [...], 'skipped': [...], 'info': {...}}."""
    from apps.planning.forecast import engine
    from apps.planning.budget.currency import base_currency
    from apps.settings.mappings.services.calendars import ensure_calendars

    loaded = fdata.loaded_resorts()
    skipped = sorted({p.resort.upper() for p in props if p.resort and p.resort.upper() not in loaded})
    props = [p for p in props if p.resort and p.resort.upper() in loaded]
    if not props:
        return {'runs': [], 'skipped': skipped, 'info': {}}
    for p in props:
        ensure_calendars(p, user)
    # The engine works per resort (the hotel data); several properties may share a resort, and each one
    # gets the forecast saved under its own segment mapping.
    train_by = {p.resort.upper(): p for p in training_properties()}
    train_by.update({p.resort.upper(): p for p in props})
    results, info = engine.run(list(train_by.values()), progress=progress, do_backtest=backtest)
    runs = []
    for p in props:
        res = results.get(p.resort.upper())
        if res is None:
            skipped.append(p.resort.upper())
            continue
        runs.append(_save(p, res, fdata.segment_map([p]), user, base_currency(p)))
    if runs:  # copy the new latest runs into dashboard.system_forecast (hotel data database)
        from apps.planning.forecast import publish
        publish.publish([r.property_id for r in runs])
    return {'runs': runs, 'skipped': skipped, 'info': info}


@transaction.atomic
def _save(prop, res, seg_map, user, currency):
    run = SystemForecastRun.objects.create(
        property=prop, as_of=res.as_of, horizon_days=365, status=SystemForecastRun.Status.DONE, currency=currency,
        methods=res.methods, metrics=res.metrics, importance=res.importance, info=res.info, created_by=user,
        finished_at=timezone.now())
    lines = []
    for r in res.lines.itertuples(index=False):
        sid, scode = fdata.segment_of(prop.resort, r.seg, seg_map)
        lines.append(SystemForecastLine(
            run=run, stay_date=r.stay_date.date(), segment_id=sid, segment_code=scode, market_code=r.seg,
            otb_nights=round(float(r.otb_nights), 3), otb_revenue=round(float(r.otb_rev), 2),
            nights=round(float(r.nights), 3), revenue=round(float(r.revenue), 2),
            nights_low=round(float(r.n_low), 3), nights_high=round(float(r.n_high), 3),
            nights_ml=round(float(r.n_ml), 3), nights_pickup=round(float(r.n_pickup), 3),
            ly_nights=None if r.ly_nights != r.ly_nights else round(float(r.ly_nights), 3), method=r.method))
    SystemForecastLine.objects.bulk_create(lines, batch_size=5000)
    SystemForecastRun.objects.filter(property=prop, is_latest=True).exclude(pk=run.pk).update(is_latest=False)
    run.is_latest = True
    run.save(update_fields=['is_latest'])
    old = list(SystemForecastRun.objects.filter(property=prop).order_by('-created_at').values_list('pk', flat=True)[KEEP_RUNS:])
    if old:
        SystemForecastLine.objects.filter(run_id__in=old).delete()
    return run


def latest_runs(props) -> dict[int, SystemForecastRun]:
    return {r.property_id: r for r in SystemForecastRun.objects.filter(property__in=props, is_latest=True)}


def stale(props) -> list:
    """Properties whose data is newer than their latest system forecast (or that have none)."""
    loaded = fdata.loaded_resorts()
    props = [p for p in props if p.resort and p.resort.upper() in loaded]
    asof = fdata.data_dates([p.resort.upper() for p in props])
    latest = latest_runs(props)
    out = []
    for p in props:
        d = asof.get(p.resort.upper())
        r = latest.get(p.pk)
        if d and (r is None or r.as_of < d):
            out.append(p)
    return out


# ---------------------------------------------------------------------- reading

def _label(code: str, names: dict) -> str:
    if code == fdata.UNMAPPED:
        return 'Not mapped'
    if code == fdata.OTHER:
        return 'Other (small codes)'
    return names.get(code, code)


def _segment_names(prop) -> dict:
    from apps.settings.mappings.models import SegmentMapping
    return {c.upper(): n for c, n in SegmentMapping.objects.filter(property=prop).values_list('code', 'name')}


def series(run, start: date, end: date, by: str = 'segment') -> dict:
    """{(day, key): {...}} for start..end: actuals up to the as-of date, the run's lines after it.
    key: standard segment code (by='segment') or market code (by='market')."""
    prop = run.property
    out: dict = defaultdict(lambda: defaultdict(float))
    if start <= run.as_of:
        if by == 'segment':
            act = fdata.actuals(prop.resort, start, min(end, run.as_of), fdata.segment_map([prop]))
            known = None
        else:   # market codes the run does not forecast on their own are part of _OTHER
            act = fdata.actuals(prop.resort, start, min(end, run.as_of))
            known = set(run.lines.values_list('market_code', flat=True).distinct())
        for r in act.itertuples(index=False):
            key = r.seg if known is None or r.seg in known else fdata.OTHER
            d = out[(r.stay_date, key)]
            d['actual'] += r.nights; d['nights'] += r.nights; d['revenue'] += r.revenue
            d['otb'] += r.nights; d['low'] += r.nights; d['high'] += r.nights
    field = 'segment_code' if by == 'segment' else 'market_code'
    for l in run.lines.filter(stay_date__gte=max(start, run.as_of + timedelta(days=1)), stay_date__lte=end).values(
            'stay_date', field, 'otb_nights', 'otb_revenue', 'nights', 'revenue', 'nights_low', 'nights_high', 'nights_ml',
            'nights_pickup', 'ly_nights'):
        d = out[(l['stay_date'], l[field])]
        d['otb'] += l['otb_nights']; d['nights'] += l['nights']; d['revenue'] += l['revenue']
        d['low'] += l['nights_low']; d['high'] += l['nights_high']; d['ml'] += l['nights_ml']; d['pickup'] += l['nights_pickup']
        d['ly'] += l['ly_nights'] or 0
    return out


def _rows(keys, names, cells, cols, rooms_by_col):
    rows = []
    for k in keys:
        vals = [cells.get((c, k), {}) for c in cols]
        tot_n = sum(v.get('nights', 0) for v in vals)
        tot_r = sum(v.get('revenue', 0) for v in vals)
        rows.append({'key': k, 'label': _label(k, names),
                     'cells': [{'nights': v.get('nights', 0), 'revenue': v.get('revenue', 0),
                                'adr': (v['revenue'] / v['nights']) if v.get('nights') else None} for v in vals],
                     'nights': tot_n, 'revenue': tot_r, 'adr': tot_r / tot_n if tot_n else None})
    rows.sort(key=lambda r: -r['nights'])
    return rows


def _total(cells, cols, rooms_by_col):
    out = []
    for c in cols:
        vs = [v for (cc, _), v in cells.items() if cc == c]
        t = {k: sum(v.get(k, 0) for v in vs) for k in ('nights', 'revenue', 'otb', 'actual', 'low', 'high', 'ml', 'pickup', 'ly')}
        cap = rooms_by_col.get(c) or 0
        t['adr'] = t['revenue'] / t['nights'] if t['nights'] else None
        t['occupancy'] = 100 * t['nights'] / cap if cap else None
        t['revpar'] = t['revenue'] / cap if cap else None
        t['capacity'] = cap
        out.append(t)
    return out


def _capacity(prop, start, end) -> dict:
    df, rooms = fdata.capacity([prop.resort.upper()])
    by_day = {d.date(): c for d, c in zip(df['stay_date'], df['capacity']) if c}
    n = rooms.get(prop.resort.upper()) or 0
    out, d = {}, start
    while d <= end:
        out[d] = by_day.get(d) or n
        d += timedelta(days=1)
    return out


def month_table(run, months: int = 13, by: str = 'segment') -> dict:
    """Months from the as-of month: rows (segments or market codes) x months, plus totals."""
    first = run.as_of.replace(day=1)
    cols = []
    y, m = first.year, first.month
    for _ in range(months):
        cols.append(date(y, m, 1))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    end = date(cols[-1].year, cols[-1].month, cal.monthrange(cols[-1].year, cols[-1].month)[1])
    end = min(end, run.as_of + timedelta(days=run.horizon_days))
    s = series(run, first, end, by)
    cells: dict = defaultdict(lambda: defaultdict(float))
    for (d, k), v in s.items():
        c = d.replace(day=1)
        for f, x in v.items():
            cells[(c, k)][f] += x
    capd = _capacity(run.property, first, end)
    caps = defaultdict(float)
    for d, c in capd.items():
        caps[d.replace(day=1)] += c
    names = _segment_names(run.property)
    keys = sorted({k for (_, k) in cells})
    return {'columns': [{'date': c, 'label': c.strftime('%b %y'), 'partial': c.month == run.as_of.month and c.year == run.as_of.year,
                         'beyond': c > end} for c in cols],
            'rows': _rows(keys, names, cells, cols, caps), 'totals': _total(cells, cols, caps), 'end': end}


def day_table(run, month: date, by: str = 'segment') -> dict:
    """The days of one month: rows (segments or market codes) x days, plus totals per day."""
    first = month.replace(day=1)
    last = date(first.year, first.month, cal.monthrange(first.year, first.month)[1])
    s = series(run, first, last, by)
    cols = [first + timedelta(days=i) for i in range((last - first).days + 1)]
    names = _segment_names(run.property)
    keys = sorted({k for (_, k) in s})
    capd = _capacity(run.property, first, last)
    return {'columns': [{'date': c, 'label': c.day, 'dow': c.strftime('%a')[:2], 'past': c <= run.as_of,
                         'weekend': c.weekday() in (4, 5)} for c in cols],
            'rows': _rows(keys, names, s, cols, capd), 'totals': _total(s, cols, capd)}


# ---------------------------------------------------------------------- apply to a user forecast

@transaction.atomic
def apply_to_version(version, prop, run, *, from_month: int, user) -> dict:
    """Write the system forecast of `prop` into a draft forecast version, from `from_month` to December of the
    version's year: actuals up to the run's as-of date, the forecast after it, per standard segment, in the
    property's own currency, by month or by day as the property is in the version (by month when new).
    Market codes not mapped to a segment are left out (counted)."""
    from apps.planning.budget import services as bs
    from apps.planning.budget.currency import base_currency
    from apps.planning.budget.models import BudgetLine, BudgetVersion
    from apps.planning.budget.segments import segments_at_hand

    if version.kind != BudgetVersion.Kind.FORECAST:
        raise ForecastError('The system forecast can only be applied to a forecast version.')
    if not version.is_editable:
        raise ForecastError('Only a draft can be changed: send the version back to draft first.')
    if not version.covers(prop):
        raise ForecastError(f'{prop.name} is not part of this version.')
    if not 1 <= int(from_month) <= 12:
        raise ForecastError('Choose the first month.')
    G, L = BudgetLine.Granularity, BudgetLine.LineType
    year = version.year
    start, end = date(year, int(from_month), 1), date(year, 12, 31)
    horizon_end = run.as_of + timedelta(days=run.horizon_days)
    if start > horizon_end:
        raise ForecastError(f'The system forecast reaches {horizon_end:%d %b %Y}: choose an earlier month or year.')
    end = min(end, horizon_end)
    code = base_currency(prop)
    gran = bs.granularity_of(version, prop) or G.MONTH
    at_hand = {s.code.upper(): s for s in segments_at_hand(prop)}
    s = series(run, start, end, 'segment')
    vals: dict = defaultdict(lambda: [Decimal(0), Decimal(0)])
    skipped_nights = 0.0
    for (d, seg), v in s.items():
        segment = at_hand.get(seg)
        if segment is None:
            skipped_nights += v.get('nights', 0)
            continue
        period = d if gran == G.DAY else d.replace(day=1)
        vals[(segment.pk, period)][0] += Decimal(str(round(v.get('nights', 0), 2)))
        vals[(segment.pk, period)][1] += Decimal(str(round(v.get('revenue', 0), 2)))
    last_period = end if gran == G.DAY else end.replace(day=1)
    BudgetLine.objects.filter(version=version, property=prop, currency=code, line_type=L.SEGMENT,
                              period__gte=start, period__lte=last_period).delete()
    lines = [BudgetLine(version=version, property=prop, line_type=L.SEGMENT, segment_id=sid, granularity=gran, period=period,
                        currency=code, room_nights=bs.q2(n), revenue=bs.q2(r), updated_by=user)
             for (sid, period), (n, r) in sorted(vals.items(), key=lambda x: (x[0][1], x[0][0])) if n or r]
    BudgetLine.objects.bulk_create(lines, batch_size=2000)
    bs.sync_nights(version, prop, code, user)
    bs.touch(version, user, [prop.id])
    return {'lines': len(lines), 'granularity': gran, 'start': start, 'end': end, 'currency': code,
            'skipped_nights': round(skipped_nights), 'as_of': run.as_of,
            'nights': float(sum(n for n, _ in vals.values())), 'revenue': float(sum(r for _, r in vals.values()))}
