"""
Budget versions and the editor grid.

Versions: create for an organization, a cluster or one property (empty or as a copy of another version,
optionally scaled), approve, lock, unlock (Owner or Admin), reopen, make active (one per target and year;
approved or locked only), deactivate, remove a property, delete. Deleting: an Owner or Admin may delete
any version that is not active; a Manager only a draft that is not older (see is_older).

Grid: one property of one version: rooms available (capacity), segments and the four extra lines by
month, or by day for one month, as room nights, room revenue, ADR, or all three. Many cells can change
in one call (`set_cells`). A month cell of a budget by day is the sum of its days; changing it spreads
the change over the days in proportion (when they are all zero: by the property's daily phasing, else
evenly). Changing a day of a budget by month first spreads that property evenly over its days
(phasing.py).
- room nights changed: ADR kept (revenue follows the nights);
- revenue changed: room nights kept (ADR follows);
- ADR changed: room nights kept, revenue = nights x ADR.
Bulk adjust: + or - a percentage on a row, a month, or everything, with the same rules.
Currencies: the grid shows one currency of the property (its own by default). Revenue and ADR change in
that currency only; room nights and rooms available are the same in every currency (sync_nights), each
other currency keeping its own ADR. add_currency copies the property's lines into a new currency at a
rate; remove_currency deletes one currency's lines (never the last one).
Every change touches the version's `updated_at`, which is the Dashboard's cache version.
"""

from __future__ import annotations

import calendar
from collections import defaultdict
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.utils import timezone

from apps.planning.budget import actuals, currency as cur
from apps.planning.budget.models import BudgetLine, BudgetPhasing, BudgetVersion
from apps.planning.budget.segments import CODE_OF_TYPE, EXTRA_CODES, EXTRA_LABELS, segments_at_hand

L, G = BudgetLine.LineType, BudgetLine.Granularity
CENT = Decimal('0.01')
MONTHS = [calendar.month_abbr[m] for m in range(1, 13)]


class BudgetError(Exception):
    """A refused action; the message is shown to the user."""


def q2(v) -> Decimal:
    return Decimal(v).quantize(CENT, rounding=ROUND_HALF_UP)


def touch(version, user, property_ids=None):
    """Record who changed the version, and load the changed properties into dashboard.budget."""
    from apps.planning.budget import publish
    version.updated_by = user
    version.save(update_fields=['updated_by', 'updated_at'])
    publish.publish(version, property_ids)


# ---------------------------------------------------------------------- versions

@transaction.atomic
def create_version(*, organization=None, year, name, description='', user, copy_from=None, percent=None,
                   scope=BudgetVersion.Scope.ORGANIZATION, cluster=None, single_property=None, kind=BudgetVersion.Kind.BUDGET):
    S = BudgetVersion.Scope
    if scope == S.CLUSTER:
        if not cluster:
            raise BudgetError('Choose the cluster.')
        organization, single_property = cluster.organization, None
    elif scope == S.PROPERTY:
        if not single_property:
            raise BudgetError('Choose the property.')
        organization, cluster = single_property.organization, None
    else:
        scope, cluster, single_property = S.ORGANIZATION, None, None
    if not organization:
        raise BudgetError('Choose the organization.')
    if BudgetVersion.objects.filter(kind=kind, organization=organization, year=year, name__iexact=name).exists():
        raise BudgetError(f'{organization.name} already has a {year} {kind} version called "{name}".')
    version = BudgetVersion.objects.create(kind=kind, organization=organization, year=year, name=name, description=description,
                                           scope=scope, cluster=cluster, single_property=single_property,
                                           based_on=copy_from, created_by=user, updated_by=user)
    if copy_from:
        if copy_from.organization_id != organization.id:
            raise BudgetError('A version can only be copied within its organization.')
        factor = Decimal(1) + Decimal(str(percent or 0)) / 100
        shift = year - copy_from.year
        lines = []
        covered = version.covered_properties().values('pk')
        actual = actuals.is_actual(kind)
        if actual and not actuals.is_actual(copy_from):
            raise BudgetError('An actual update can only be copied from another actual update.')
        for line in copy_from.lines.filter(property_id__in=covered).iterator():
            period = line.period
            if shift:
                try:
                    period = period.replace(year=period.year + shift)
                except ValueError:  # 29 Feb into a non-leap year: dropped
                    continue
            if actual and actuals.refusal(line.line_type, period):    # a month that has not started: left out
                continue
            lines.append(BudgetLine(
                version=version, property_id=line.property_id, line_type=line.line_type, segment_id=line.segment_id,
                granularity=line.granularity, period=period, currency=line.currency, room_nights=line.room_nights,
                revenue=line.revenue if line.line_type == L.CAPACITY else q2(line.revenue * factor), updated_by=user))
        BudgetLine.objects.bulk_create(lines, batch_size=2000)
        BudgetPhasing.objects.bulk_create([
            BudgetPhasing(version=version, property_id=ph.property_id, method=ph.method, weights=ph.weights,
                          edited_days=ph.edited_days, updated_by=user)
            for ph in copy_from.phasings.filter(property_id__in=covered)])
        from apps.planning.budget import publish
        publish.publish(version)
    return version


def approve(version, user):
    if version.status != BudgetVersion.Status.DRAFT:
        raise BudgetError('Only a draft can be approved.')
    if not version.lines.exists():
        raise BudgetError('This version has no figures yet.')
    submitter = version.submitted_by
    version.status, version.approved_by, version.approved_at = BudgetVersion.Status.APPROVED, user, timezone.now()
    version.submitted_at, version.submitted_by, version.submit_note, version.review_note = None, None, '', ''
    version.updated_by = user
    version.save()
    _status_changed(version)
    from apps.planning.budget import approval
    approval.approved(version, user, submitter)


def lock(version, user):
    if version.status != BudgetVersion.Status.APPROVED:
        raise BudgetError('Approve the version before locking it.')
    version.status, version.updated_by = BudgetVersion.Status.LOCKED, user
    version.save()
    _status_changed(version)


def reopen(version, user):
    if version.status != BudgetVersion.Status.APPROVED:
        raise BudgetError('Only an approved version can go back to draft (unlock a locked one first).')
    if version.is_active:
        raise BudgetError('This is the active version: make another one active first.')
    version.status, version.approved_by, version.approved_at, version.updated_by = BudgetVersion.Status.DRAFT, None, None, user
    version.save()
    _status_changed(version)


def unlock(version, user):
    """Locked -> approved (Owner or Admin; the view checks the role). An active version stays active."""
    if version.status != BudgetVersion.Status.LOCKED:
        raise BudgetError('Only a locked version can be unlocked.')
    version.status, version.updated_by = BudgetVersion.Status.APPROVED, user
    version.save()
    _status_changed(version)


def is_older(version) -> bool:
    """A version of a past year, or one with a newer version of the same target (organization, cluster or
    property) and year. Only an Owner or Admin may delete it."""
    if version.year < timezone.localdate().year:
        return True
    return BudgetVersion.objects.filter(kind=version.kind, organization_id=version.organization_id, year=version.year, scope=version.scope,
                                        cluster_id=version.cluster_id, single_property_id=version.single_property_id,
                                        created_at__gt=version.created_at).exclude(pk=version.pk).exists()


def can_delete(version, *, admin=False) -> bool:
    return not version.is_active and (admin or (version.status == BudgetVersion.Status.DRAFT and not is_older(version)))


@transaction.atomic
def make_active(version, user):
    if version.status == BudgetVersion.Status.DRAFT:
        raise BudgetError(f'Approve the version before making it the active {version.kind}.')
    BudgetVersion.objects.filter(kind=version.kind, organization=version.organization, year=version.year, scope=version.scope,
                                 cluster=version.cluster, single_property=version.single_property, is_active=True) \
        .exclude(pk=version.pk).update(is_active=False, updated_at=timezone.now())
    version.is_active, version.updated_by = True, user
    version.save()
    _status_changed(*BudgetVersion.objects.filter(kind=version.kind, organization=version.organization, year=version.year))


@transaction.atomic
def deactivate(version, user):
    if not version.is_active:
        raise BudgetError('This version is not active.')
    version.is_active, version.updated_by = False, user
    version.save()
    _status_changed(*BudgetVersion.objects.filter(kind=version.kind, organization=version.organization, year=version.year))


def delete_version(version, *, admin=False):
    """Remove a version and its figures (portal and dashboard.budget). Not the active one; an approved or
    locked version, or an older one (is_older), only by an Owner or Admin."""
    if version.is_active:
        raise BudgetError('This is the active version: deactivate it, or make another one active, first.')
    if version.status != BudgetVersion.Status.DRAFT and not admin:
        raise BudgetError('Only an Owner or Admin can delete an approved or locked version.')
    if not admin and is_older(version):
        raise BudgetError('Only an Owner or Admin can delete an older version (a past year, or one with a newer version).')
    from apps.planning.budget import publish
    pk, org_id, year, kind = version.pk, version.organization_id, version.year, version.kind
    from apps.planning.budget import approval
    approval._close(version)
    version.delete()
    publish.unpublish(pk, org_id, year, kind)


def _status_changed(*versions):
    from apps.planning.budget import publish
    publish.publish_status(versions)


@transaction.atomic
def remove_property(version, prop, user):
    if not version.is_editable:
        raise BudgetError('Only a draft can be changed.')
    n, _ = BudgetLine.objects.filter(version=version, property=prop).delete()
    BudgetPhasing.objects.filter(version=version, property=prop).delete()
    touch(version, user, [prop.id])
    return n


# ---------------------------------------------------------------------- grid

def _row_key(line_type, segment_id):
    return f'seg:{segment_id}' if line_type == L.SEGMENT else f'x:{line_type}'


def _parse_key(key: str):
    kind, _, val = (key or '').partition(':')
    if kind == 'seg' and val.isdigit():
        return L.SEGMENT, int(val)
    if kind == 'x' and val in CODE_OF_TYPE:
        return val, None
    raise BudgetError('Unknown row.')


def granularity_of(version, prop):
    return BudgetLine.objects.filter(version=version, property=prop).values_list('granularity', flat=True).first()


def currency_of(version, prop, code=None) -> str:
    """The currency to show or change: the one asked for, else the property's own."""
    try:
        return cur.clean(code, prop)
    except cur.CurrencyError as exc:
        raise BudgetError(str(exc))


def grid(version, prop, rooms: int | None = None, month: int | None = None, currency: str | None = None) -> dict:
    """Rows x 12 months (or x the days of `month`) of nights / revenue for one property in one currency,
    plus totals. JSON-ready. In the day view a month of a budget by month shows as an even spread."""
    from apps.planning.budget import phasing as ph
    year = version.year
    shown = currency_of(version, prop, currency)
    lines = BudgetLine.objects.filter(version=version, property=prop, currency=shown, period__year=year).select_related('segment')
    if month:
        nd = calendar.monthrange(year, month)[1]
        days = [date(year, month, d) for d in range(1, nd + 1)]
        labels = [f'{calendar.day_abbr[d.weekday()]} {d.day}' for d in days]
        weekend = [d.weekday() >= 5 for d in days]
        lines = lines.filter(period__month=month)
        slots = lambda l: [(l.period.day - 1, 1.0)] if l.granularity == G.DAY else [(i, 1.0 / nd) for i in range(nd)]  # noqa: E731
        rooms_by_col = [rooms if rooms else None for _ in days]
    else:
        nd, labels, weekend = 12, MONTHS, [False] * 12
        slots = lambda l: [(l.period.month - 1, 1.0)]  # noqa: E731
        rooms_by_col = [rooms * calendar.monthrange(year, m + 1)[1] if rooms else None for m in range(12)]
    cells = defaultdict(lambda: [[0.0, 0.0] for _ in range(nd)])
    seen_segments = {}
    cap_budget = [None] * nd
    actual = actuals.is_actual(version)
    if actual:          # the four extra lines only, by month
        lines = lines.filter(line_type__in=actuals.LINE_TYPES)
        actual_rooms = [None] * nd
    for line in lines:
        for i, f in slots(line):
            if line.line_type == L.CAPACITY:
                cap_budget[i] = (cap_budget[i] or 0.0) + float(line.room_nights or 0) * f
                continue
            c = cells[_row_key(line.line_type, line.segment_id)][i]
            c[0] += float(line.room_nights or 0) * f
            c[1] += float(line.revenue or 0) * f
        if line.segment_id:
            seen_segments[line.segment_id] = line.segment

    rows = []
    at_hand = [] if actual else segments_at_hand(prop)
    segs = at_hand + [s for sid, s in seen_segments.items() if sid not in {x.id for x in at_hand}]
    for s in segs:
        key = _row_key(L.SEGMENT, s.id)
        cat = getattr(s, 'category', None)
        rows.append({'key': key, 'code': s.code, 'name': s.name, 'kind': 'segment',
                     'group': getattr(cat, 'name', '') or 'Other', 'cells': cells[key], 'at_hand': s in at_hand})
    for code, lt in EXTRA_CODES.items():
        key = _row_key(lt, None)
        rows.append({'key': key, 'code': code, 'name': EXTRA_LABELS[lt], 'kind': 'extra', 'group': 'Extra lines', 'cells': cells[key]})

    room = [[sum(r['cells'][m][0] for r in rows if r['kind'] == 'segment'),
             sum(r['cells'][m][1] for r in rows if r['kind'] == 'segment')] for m in range(nd)]
    extra = [sum(r['cells'][m][1] for r in rows if r['kind'] == 'extra') for m in range(nd)]
    capacity = [cap_budget[m] if cap_budget[m] is not None else (actual_rooms if actual else rooms_by_col)[m] for m in range(nd)]
    gran = granularity_of(version, prop)
    phasing = BudgetPhasing.objects.filter(version=version, property=prop).first()
    return {
        'months': labels,                   # column labels: Jan..Dec, or "Mon 1".. for the days of `month`
        'month': month,
        'weekend': weekend,
        'rows': rows,
        'room': room,                       # [[nights, revenue]] per column, segments only
        'extra': extra,                     # extra lines' revenue per column
        'total_revenue': [room[m][1] + extra[m] for m in range(nd)],
        'capacity': capacity,               # rooms available: the budget's own, else actual rooms (x days)
        'capacity_set': [v is not None for v in cap_budget],
        'rooms': rooms,
        'granularity': gran,
        'phasing': ph.label(phasing, gran),
        'phasing_method': phasing.method if phasing and gran == G.DAY else None,
        'editable': version.is_editable,
        'kind': version.kind,
        # columns that can change: an actual update only the months that have started (always by month)
        'open': actuals.open_months(year) if actual else [True] * nd,
        'currency': shown,                  # the currency shown
        'base_currency': cur.base_currency(prop),
        'currencies': cur.of_property(version, prop),
    }


def _month_lines(version, prop, line_type, segment_id, month, user, create_gran, currency):
    """The lines behind one cell; creates them (all days, or the 1st) when there are none yet."""
    qs = BudgetLine.objects.filter(version=version, property=prop, line_type=line_type, segment_id=segment_id,
                                   currency=currency, period__year=version.year, period__month=month)
    lines = list(qs.select_for_update())
    if lines:
        return lines
    gran = create_gran
    days = [date(version.year, month, 1)] if gran == G.MONTH else \
        [date(version.year, month, d) for d in range(1, calendar.monthrange(version.year, month)[1] + 1)]
    return [BudgetLine(version=version, property=prop, line_type=line_type, segment_id=segment_id, granularity=gran,
                       period=d, currency=currency, room_nights=Decimal(0) if line_type in (L.SEGMENT, L.CAPACITY) else None,
                       revenue=Decimal(0), updated_by=user)
            for d in days]


def _spread(lines, attr, target: Decimal, weights=None):
    """Set sum(attr) to target: in proportion to the current values; if they are all zero, by `weights`
    (one per line: the daily phasing) or evenly. Rounding remainder goes to the last line so the total is exact."""
    current = sum((getattr(l, attr) or 0) for l in lines)
    if not current and weights and len(weights) == len(lines) and sum(weights) > 0:
        from apps.planning.budget.phasing import split
        for l, v in zip(lines, split(target, weights)):
            setattr(l, attr, v)
        return
    out = []
    for l in lines:
        share = (Decimal(getattr(l, attr) or 0) / current) if current else Decimal(1) / len(lines)
        out.append(q2(target * share))
    out[-1] += q2(target) - sum(out)
    for l, v in zip(lines, out):
        setattr(l, attr, v)


def _apply(lines, metric, target: Decimal, line_type, weights=None):
    weights = weights or {}
    if line_type == L.CAPACITY:
        _spread(lines, 'room_nights', target)
        return
    if line_type != L.SEGMENT or metric == 'revenue':
        _spread(lines, 'revenue', target, weights.get('revenue'))
    elif metric == 'nights':
        old = {id(l): (Decimal(l.room_nights or 0), Decimal(l.revenue or 0)) for l in lines}
        _spread(lines, 'room_nights', target, weights.get('room_nights'))
        total_old_n = sum(v[0] for v in old.values())
        total_old_r = sum(v[1] for v in old.values())
        adr = (total_old_r / total_old_n) if total_old_n else None
        for l in lines:
            n0, r0 = old[id(l)]
            if n0:
                l.revenue = q2(r0 * Decimal(l.room_nights) / n0)        # keep this line's ADR
            elif adr is not None:
                l.revenue = q2(adr * Decimal(l.room_nights))            # keep the month's ADR
    elif metric == 'adr':
        if not sum((l.room_nights or 0) for l in lines):
            raise BudgetError('Set room nights first: ADR needs nights.')
        for l in lines:
            l.revenue = q2(Decimal(l.room_nights or 0) * target)
    else:
        raise BudgetError('Unknown measure.')


def _save(lines, user):
    new = [l for l in lines if l.pk is None]
    old = [l for l in lines if l.pk is not None]
    for l in lines:
        l.updated_by = user
    if new:
        BudgetLine.objects.bulk_create(new)
    if old:
        now = timezone.now()
        for l in old:
            l.updated_at = now
        BudgetLine.objects.bulk_update(old, ['room_nights', 'revenue', 'updated_by', 'updated_at'])


def _pattern(version, prop, ctx):
    """The property's daily phasing pattern (cached in ctx for one call), or None."""
    if 'pattern' not in ctx:
        from apps.planning.budget.phasing import Pattern
        p = BudgetPhasing.objects.filter(version=version, property=prop).select_related('version', 'property').first()
        ctx['pattern'] = Pattern.of(p) if p and p.method != BudgetPhasing.Method.EVEN else None
    return ctx['pattern']


def _set_day(version, prop, line_type, segment_id, d: date, metric, target, user, currency):
    """One day of one line. A property by month is first spread evenly over its days."""
    from apps.planning.budget import phasing as ph
    if granularity_of(version, prop) == G.MONTH:
        ph.apply_pattern(version, prop, ph.Pattern(prop, version.year, ph.M.EVEN), user)
    qs = BudgetLine.objects.filter(version=version, property=prop, line_type=line_type, segment_id=segment_id,
                                   currency=currency, period=d)
    lines = list(qs.select_for_update()) or [BudgetLine(
        version=version, property=prop, line_type=line_type, segment_id=segment_id, granularity=G.DAY, period=d, currency=currency,
        room_nights=Decimal(0) if line_type in (L.SEGMENT, L.CAPACITY) else None, revenue=Decimal(0), updated_by=user)]
    _apply(lines, metric, target, line_type)
    _save(lines, user)
    BudgetPhasing.objects.filter(version=version, property=prop).update(edited_days=True)


def _set_cell(version, prop, row_key, month: int, metric: str, value, user, day=None, ctx=None, currency=None):
    """One cell. Returns True when room nights or rooms available changed (other currencies follow)."""
    currency = currency or cur.base_currency(prop)
    if not 1 <= int(month or 0) <= 12:
        raise BudgetError('Unknown month.')
    line_type, segment_id = _parse_key(row_key)
    try:
        target = Decimal(str(value).replace(',', '').strip() or '0')
    except Exception:  # noqa: BLE001
        raise BudgetError('Enter a number.')
    if actuals.is_actual(version):
        reason = actuals.refusal(line_type, date(version.year, int(month), 1), day=bool(day))
        if reason:
            raise BudgetError(reason)
    if line_type in (L.SEGMENT, L.CAPACITY) and target < 0:
        raise BudgetError('Room nights, room revenue, ADR and rooms available cannot be negative.')
    if line_type == L.CAPACITY:
        metric = 'capacity'
    elif line_type != L.SEGMENT:
        metric = 'revenue'
    elif metric not in ('nights', 'revenue', 'adr'):
        raise BudgetError('Unknown measure.')
    if segment_id and not prop.segmentmappings.filter(pk=segment_id).exists():
        raise BudgetError('That segment is not part of this property.')
    if day:
        try:
            d = date(version.year, int(month), int(day))
        except (TypeError, ValueError):
            raise BudgetError('Unknown day.')
        _set_day(version, prop, line_type, segment_id, d, metric, target, user, currency)
        return metric in ('nights', 'capacity')
    gran = granularity_of(version, prop) or G.MONTH
    lines = _month_lines(version, prop, line_type, segment_id, int(month), user, gran, currency)
    weights = None
    if gran == G.DAY and all(l.pk is None for l in lines):
        pattern = _pattern(version, prop, {} if ctx is None else ctx)
        if pattern:
            weights = pattern.for_line(line_type, int(month))
    _apply(lines, metric, target, line_type, weights)
    _save(lines, user)
    return metric in ('nights', 'capacity')


def sync_nights(version, prop, source: str, user) -> int:
    """Room nights and rooms available of the property's other currencies = those of `source`. Each changed
    segment line keeps its ADR (revenue follows the nights); a line missing in a currency is added without
    revenue. Returns lines written."""
    others = set(BudgetLine.objects.filter(version=version, property=prop).exclude(currency=source)
                 .values_list('currency', flat=True).distinct())
    if not others:
        return 0
    kinds = [L.SEGMENT, L.CAPACITY]
    src = {(l.line_type, l.segment_id, l.period): l
           for l in BudgetLine.objects.filter(version=version, property=prop, currency=source, line_type__in=kinds)}
    written = 0
    for code in sorted(others):
        tgt = {(l.line_type, l.segment_id, l.period): l for l in BudgetLine.objects.select_for_update()
               .filter(version=version, property=prop, currency=code, line_type__in=kinds)}
        out = []
        for k, s in src.items():
            n, t = Decimal(s.room_nights or 0), tgt.get(k)
            if t is None:
                out.append(BudgetLine(version=version, property=prop, line_type=s.line_type, segment_id=s.segment_id,
                                      granularity=s.granularity, period=s.period, currency=code, room_nights=n,
                                      revenue=Decimal(0), updated_by=user))
            elif Decimal(t.room_nights or 0) != n:
                n0 = Decimal(t.room_nights or 0)
                if n0 and t.line_type == L.SEGMENT:
                    t.revenue = q2(Decimal(t.revenue) * n / n0)
                t.room_nights = n
                out.append(t)
        _save(out, user)
        written += len(out)
    return written


@transaction.atomic
def set_cell(version, prop, row_key, month: int, metric: str, value, user, day=None, currency=None):
    if not version.is_editable:
        raise BudgetError('Only a draft can be changed.')
    code = currency_of(version, prop, currency)
    if _set_cell(version, prop, row_key, month, metric, value, user, day=day, currency=code):
        sync_nights(version, prop, code, user)
    touch(version, user, [prop.id])


MAX_CHANGES = 5000


@transaction.atomic
def set_cells(version, prop, changes, user, currency=None) -> int:
    """Several cells at once (typing, paste, clear), in order, all or none: [{row, month, day?, metric, value}],
    in one currency (the property's own by default)."""
    if not version.is_editable:
        raise BudgetError('Only a draft can be changed.')
    changes = list(changes or [])
    if not changes:
        return 0
    if len(changes) > MAX_CHANGES:
        raise BudgetError(f'At most {MAX_CHANGES:,} cells at a time.')
    code, ctx, nights = currency_of(version, prop, currency), {}, False
    for c in changes:
        nights |= bool(_set_cell(version, prop, c.get('row'), c.get('month'), c.get('metric'), c.get('value'), user,
                                 day=c.get('day'), ctx=ctx, currency=code))
    if nights:
        sync_nights(version, prop, code, user)
    touch(version, user, [prop.id])
    return len(changes)


@transaction.atomic
def adjust(version, prop, *, metric: str, percent, row_key=None, month=None, user, currency=None):
    """+/- percent on one row, one month, or the whole property (row_key and month both None), in one currency."""
    if not version.is_editable:
        raise BudgetError('Only a draft can be changed.')
    factor = Decimal(1) + Decimal(str(percent)) / 100
    if factor < 0:
        raise BudgetError('A reduction cannot be more than 100%.')
    code = currency_of(version, prop, currency)
    qs = BudgetLine.objects.filter(version=version, property=prop, currency=code)
    if actuals.is_actual(version):
        if metric not in ('revenue', 'adr'):
            raise BudgetError('An actual update holds amounts only: adjust the amounts.')
        qs = qs.filter(line_type__in=actuals.LINE_TYPES)
    if row_key:
        lt, sid = _parse_key(row_key)
        qs = qs.filter(line_type=lt, segment_id=sid)
    if month:
        qs = qs.filter(period__month=int(month))
    lines = list(qs.select_for_update())
    if metric not in ('nights', 'revenue', 'adr', 'capacity'):
        raise BudgetError('Unknown measure.')
    for l in lines:
        if l.line_type == L.CAPACITY or metric == 'capacity':
            if l.line_type == L.CAPACITY and metric == 'capacity':
                l.room_nights = q2(Decimal(l.room_nights or 0) * factor)
            continue
        if metric == 'nights' and l.line_type == L.SEGMENT:
            l.room_nights = q2(Decimal(l.room_nights or 0) * factor)
            l.revenue = q2(Decimal(l.revenue) * factor)                  # ADR kept
        elif metric in ('revenue', 'adr') or l.line_type != L.SEGMENT:
            l.revenue = q2(Decimal(l.revenue) * factor)                  # nights kept
    _save(lines, user)
    if metric in ('nights', 'capacity'):
        sync_nights(version, prop, code, user)
    touch(version, user, [prop.id])
    return len(lines)


# ---------------------------------------------------------------------- currencies

@transaction.atomic
def add_currency(version, prop, code, rate, user, source=None) -> int:
    """Copy the property's lines from `source` (its own currency by default) into currency `code`, revenue
    multiplied by `rate` (1 source unit = rate units of `code`); nights and rooms available as they are."""
    if not version.is_editable:
        raise BudgetError('Only a draft can be changed.')
    code = currency_of(version, prop, code)
    if BudgetLine.objects.filter(version=version, property=prop, currency=code).exists():
        raise BudgetError(f'{prop.resort} already has its budget in {code} in this version.')
    source = currency_of(version, prop, source)
    lines = list(BudgetLine.objects.filter(version=version, property=prop, currency=source))
    if not lines:
        raise BudgetError(f'{prop.resort} has no figures in {source} to start {code} from.')
    try:
        r = Decimal(str(rate).replace(',', '').strip())
    except Exception:  # noqa: BLE001
        raise BudgetError('The rate must be a number, e.g. 0.2723 for AED to USD.')
    if r <= 0:
        raise BudgetError(f'Give the rate: how many {code} one {source} is worth (more than 0).')
    BudgetLine.objects.bulk_create([
        BudgetLine(version=version, property=prop, line_type=l.line_type, segment_id=l.segment_id, granularity=l.granularity,
                   period=l.period, currency=code, room_nights=l.room_nights,
                   revenue=Decimal(0) if l.line_type == L.CAPACITY else q2(Decimal(l.revenue) * r), updated_by=user)
        for l in lines], batch_size=2000)
    touch(version, user, [prop.id])
    return len(lines)


@transaction.atomic
def remove_currency(version, prop, code, user) -> int:
    if not version.is_editable:
        raise BudgetError('Only a draft can be changed.')
    code = currency_of(version, prop, code)
    present = set(BudgetLine.objects.filter(version=version, property=prop).values_list('currency', flat=True).distinct())
    if code not in present:
        raise BudgetError(f'{prop.resort} has no {code} figures in this version.')
    if len(present) == 1:
        raise BudgetError(f'{code} is the only currency of {prop.resort} here: remove the property instead.')
    n, _ = BudgetLine.objects.filter(version=version, property=prop, currency=code).delete()
    touch(version, user, [prop.id])
    return n
