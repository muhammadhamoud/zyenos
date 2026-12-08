"""
Load budget versions into the database table `dashboard.budget`, forecast versions (kind forecast) into
`dashboard.forecast` and actual updates (kind actual: adjustments to past actuals) into
`dashboard.actual_adjustment` (same columns; all three created by scripts/dashboard_views.sql).

Every version is kept in the table (draft, approved, locked), one row per property, day, budget line and
currency (`currency`: filter on it, e.g. the property's own currency, as nights repeat in each currency).
`is_active`: the version is active for its target (organization, cluster or property). `in_force`: this
version is the budget in force for that property and year (its most specific active version); a month of a budget by month is spread evenly over its days. The table is
written on every change: lines of the properties a change touched are replaced, status changes only update
the version's columns. `budget_rebuild` reloads everything.

The table is in the hotel data database (`opera`), which may be on another server than the portal: the rows
are built here from the portal's budget lines and written with COPY, never with a query joining both. The
portal's save and the load are separate transactions: when the load fails the save stands, and the version
shows as not loaded (summary / up_to_date) until "Load into database" or `budget_rebuild --publish` runs.

The table belongs to the database owner; the portal login has SELECT, INSERT, UPDATE and DELETE on it. If it
does not exist yet, saving in the portal still works and the page says the table is waiting for the script.
"""

from __future__ import annotations

import calendar
import logging
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db import DatabaseError
from django.utils import timezone

from apps.core.common.dbvendor import opera_atomic, opera_cursor, opera_data_available
from apps.planning.budget.models import BudgetLine, BudgetVersion

log = logging.getLogger(__name__)


KINDS = (BudgetVersion.Kind.BUDGET, BudgetVersion.Kind.FORECAST, BudgetVersion.Kind.ACTUAL)
TABLES = {BudgetVersion.Kind.FORECAST: 'forecast', BudgetVersion.Kind.ACTUAL: 'actual_adjustment'}


def table(kind: str = BudgetVersion.Kind.BUDGET) -> str:
    name = TABLES.get(kind, 'budget')
    return f'{getattr(settings, "OPERA_DASHBOARD_SCHEMA", "dashboard")}.{name}'


COLUMNS = ('in_force', 'scope', 'capacity', 'currency')     # added after the first release: the script adds them

ROW_COLUMNS = ('version_id', 'version', 'year', 'status', 'is_active', 'in_force', 'scope', 'organization', 'property_id',
               'resort', 'property_name', 'stay_date', 'line_type', 'segment_group', 'segment_category', 'segment_code',
               'segment_name', 'granularity', 'currency', 'capacity', 'room_nights', 'room_revenue', 'other_revenue',
               'total_revenue', 'published_at')
_SIX = Decimal('0.000001')
_ZERO = Decimal('0')


def state(kind: str = BudgetVersion.Kind.BUDGET) -> str:
    """'ok', 'outdated' (table from an older script: run it again) or 'missing'."""
    if not opera_data_available():
        return 'missing'
    try:
        with opera_atomic(), opera_cursor() as cur:
            cur.execute("""SELECT c.relkind = 'r' AND has_table_privilege(c.oid, 'INSERT') AND has_table_privilege(c.oid, 'DELETE'),
                                  (SELECT count(*) FROM pg_attribute a WHERE a.attrelid = c.oid AND a.attname = ANY(%s) AND NOT a.attisdropped)
                             FROM pg_class c WHERE c.oid = to_regclass(%s)""", [list(COLUMNS), table(kind)])
            row = cur.fetchone()
    except DatabaseError:
        return 'missing'
    if not row or not row[0]:
        return 'missing'
    return 'ok' if row[1] == len(COLUMNS) else 'outdated'


def available(kind: str = BudgetVersion.Kind.BUDGET) -> bool:
    """dashboard.budget (or .forecast) exists as a table with every column, and the portal may write to it."""
    return state(kind) == 'ok'


def _per_day(value, days: int) -> Decimal:
    return (Decimal(value or 0) / days).quantize(_SIX, rounding=ROUND_HALF_UP)


def _rows(version, property_ids=None):
    """The table's rows of a version, from the portal: one per property, day, line and currency. A line by month
    is spread evenly over the days of its month. in_force starts false (set afterwards by _in_force_sql)."""
    lines = (BudgetLine.objects.filter(version=version)
             .select_related('property', 'segment__category__group').order_by('pk'))
    if property_ids is not None:
        lines = lines.filter(property_id__in=list(property_ids))
    org = version.organization.name
    now = timezone.now()
    head = (version.pk, version.name, version.year, version.status, version.is_active, False, version.scope, org)
    for line in lines.iterator(chunk_size=5000):
        days = calendar.monthrange(line.period.year, line.period.month)[1] if line.granularity == 'month' else 1
        seg = line.segment
        cat = seg.category if seg else None
        grp = cat.group if cat else None
        lt = line.line_type
        total = _per_day(line.revenue, days)
        nights = _per_day(line.room_nights, days)
        row = (
            line.property_id, line.property.resort, line.property.name,
            None,  # stay_date, per day below
            lt, grp.name if grp else None, cat.name if cat else None,
            seg.code if seg else lt.upper(), seg.name if seg else lt.replace('_', ' ').title(),
            line.granularity, line.currency,
            nights if lt == 'capacity' else _ZERO,
            nights if lt == 'segment' else _ZERO,
            total if lt == 'segment' else _ZERO,
            _ZERO if lt in ('segment', 'capacity') else total,
            total, now,
        )
        start = line.period.toordinal()
        for d in range(days):
            yield head + row[:3] + (line.period.fromordinal(start + d),) + row[4:]


def _copy(cur, kind: str, rows) -> int:
    n = 0
    with cur.cursor.copy(f'COPY {table(kind)} ({", ".join(ROW_COLUMNS)}) FROM STDIN') as copy:
        for row in rows:
            copy.write_row(row)
            n += 1
    return n


def _run(statements, kind: str = BudgetVersion.Kind.BUDGET, rows=None, after=()) -> int | None:
    """Run on the opera database in one transaction: statements, then the rows (COPY), then `after`. A failure
    rolls back only this work and never breaks the portal's own save. Returns rows inserted, None if not done."""
    if not available(kind):
        return None
    try:
        with opera_atomic(), opera_cursor() as cur:
            for sql, params in statements:
                cur.execute(sql, params)
            inserted = _copy(cur, kind, rows) if rows is not None else 0
            for sql, params in after:
                cur.execute(sql, params)
            return inserted
    except DatabaseError:
        log.exception('loading the %s into %s failed', kind, table(kind))
        return None


def _in_force_sql(organization_id: int, year: int, kind: str = BudgetVersion.Kind.BUDGET):
    """Statement setting in_force on every row of the organization's versions (of this kind) of that year."""
    from apps.planning.budget.models import budgets_in_force
    from apps.properties.core.models import Property
    winners = budgets_in_force(Property.objects.filter(organization_id=organization_id), [year], kind)
    vids = [v.pk for v in winners.values()]
    pids = [pid for pid, _ in winners]
    org_versions = list(BudgetVersion.objects.filter(kind=kind, organization_id=organization_id, year=year).values_list('pk', flat=True))
    return (f'UPDATE {table(kind)} t SET in_force = EXISTS (SELECT 1 FROM unnest(%s::int[], %s::int[]) w(v, p) '
            f'WHERE w.v = t.version_id AND w.p = t.property_id) WHERE t.year = %s AND t.version_id = ANY(%s)',
            [vids, pids, year, org_versions])


def publish(version, property_ids=None) -> int | None:
    """Replace the version's rows (only these properties when given). Returns rows written, None if not done."""
    k = version.kind
    if property_ids is not None:
        ids = list(property_ids)
        if not ids:
            return 0
        delete = (f'DELETE FROM {table(k)} WHERE version_id = %s AND property_id = ANY(%s)', [version.pk, ids])
    else:
        ids = None
        delete = (f'DELETE FROM {table(k)} WHERE version_id = %s', [version.pk])
    return _run([delete], k, rows=_rows(version, ids), after=[_in_force_sql(version.organization_id, version.year, k)])


def publish_status(versions) -> None:
    """Name, status and active flag of these versions, and who is in force, without rewriting their rows."""
    versions = list(versions)
    for k in KINDS:
        mine = [v for v in versions if v.kind == k]
        now = timezone.now()
        stmts = [(f'UPDATE {table(k)} SET version = %s, status = %s, is_active = %s, published_at = %s WHERE version_id = %s',
                  [v.name, v.status, v.is_active, now, v.pk]) for v in mine]
        stmts += [_in_force_sql(o, y, k) for o, y in sorted({(v.organization_id, v.year) for v in mine})]
        if stmts:
            _run(stmts, k)


def unpublish(version_id: int, organization_id: int | None = None, year: int | None = None,
              kind: str = BudgetVersion.Kind.BUDGET) -> None:
    stmts = [(f'DELETE FROM {table(kind)} WHERE version_id = %s', [version_id])]
    if organization_id and year:
        stmts.append(_in_force_sql(organization_id, year, kind))
    _run(stmts, kind)


def rebuild(kind: str = BudgetVersion.Kind.BUDGET) -> dict:
    """Reload every version of this kind; drop rows of versions that no longer exist."""
    if not available(kind):
        return {'available': False}
    ids = list(BudgetVersion.objects.filter(kind=kind).values_list('pk', flat=True))
    _run([(f'DELETE FROM {table(kind)} WHERE NOT (version_id = ANY(%s))', [ids])], kind)
    rows = {v.pk: publish(v) for v in BudgetVersion.objects.filter(kind=kind)}
    return {'available': True, 'versions': len(rows), 'rows': sum(r or 0 for r in rows.values())}


def summary(version) -> dict:
    """What the table holds for a version: rows, properties, when, and whether it matches the version's status."""
    st = state(version.kind)
    if st != 'ok':
        return {'available': False, 'table': table(version.kind), 'outdated': st == 'outdated'}
    with opera_cursor() as cur:
        cur.execute(f'SELECT count(*), count(DISTINCT resort), max(published_at), sum(total_revenue), bool_and(status = %s AND is_active = %s), '
                    f'count(DISTINCT property_id) FILTER (WHERE in_force) '
                    f'FROM {table(version.kind)} WHERE version_id = %s', [version.status, version.is_active, version.pk])
        n, props, at, total, in_step, in_force = cur.fetchone()
    return {'available': True, 'table': table(version.kind), 'rows': n, 'properties': props, 'published_at': at,
            'total_revenue': float(total or 0), 'in_step': n == 0 or bool(in_step), 'in_force': in_force or 0}


def up_to_date(version, summary=None) -> bool:
    """The table already holds this version as it is: rows loaded after its last change (the version or any of
    its lines) and with its current status. Then "Load into database" has nothing to do."""
    from datetime import timedelta
    from django.db.models import Max
    summary = summary if summary is not None else globals()['summary'](version)
    if not summary.get('available') or not summary.get('rows') or not summary.get('in_step') or not summary.get('published_at'):
        return False
    changed = max(x for x in (version.updated_at, version.lines.aggregate(m=Max('updated_at'))['m']) if x)
    return summary['published_at'] >= changed - timedelta(seconds=2)
