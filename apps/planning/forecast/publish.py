"""
Load the latest system forecast of each property into the table `dashboard.system_forecast` (hotel data database,
created by scripts/dashboard_views.sql), for Power BI and SQL.

It used to be a view over the portal's tables. The portal and the hotel data are separate databases now, maybe
on different servers, so the portal copies the rows instead: after every run (services.calculate), and all of
them with `budget_rebuild --publish`. One row per property, stay date and market code of the latest run;
a property's rows are replaced as a whole. If the table does not exist yet, runs still work and nothing is loaded.
"""

from __future__ import annotations

import logging

from django.conf import settings
from django.db import DatabaseError

from apps.core.common.dbvendor import opera_atomic, opera_cursor, opera_data_available
from apps.planning.forecast.models import SystemForecastLine, SystemForecastRun

log = logging.getLogger(__name__)

COLUMNS = ('run_id', 'property_id', 'resort', 'property_name', 'as_of', 'calculated_at', 'currency', 'stay_date',
           'market_code', 'segment_code', 'segment_name', 'method', 'otb_nights', 'otb_revenue', 'nights', 'revenue',
           'nights_low', 'nights_high', 'nights_ml', 'nights_pickup', 'ly_nights')


def table() -> str:
    return f'{getattr(settings, "OPERA_DASHBOARD_SCHEMA", "dashboard")}.system_forecast'


def available() -> bool:
    """The table exists (a table, not the old view) and the portal may write to it."""
    if not opera_data_available():
        return False
    try:
        with opera_atomic(), opera_cursor() as cur:
            cur.execute("""SELECT c.relkind = 'r' AND has_table_privilege(c.oid, 'INSERT') AND has_table_privilege(c.oid, 'DELETE')
                             FROM pg_class c WHERE c.oid = to_regclass(%s)""", [table()])
            row = cur.fetchone()
    except DatabaseError:
        return False
    return bool(row and row[0])


def _rows(runs):
    for run in runs:
        prop = run.property
        lines = (SystemForecastLine.objects.filter(run=run).select_related('segment')
                 .order_by('stay_date', 'market_code'))
        for ln in lines.iterator(chunk_size=5000):
            yield (run.pk, prop.pk, prop.resort, prop.name, run.as_of, run.created_at, run.currency, ln.stay_date,
                   ln.market_code, ln.segment_code, ln.segment.name if ln.segment_id else None, ln.method,
                   ln.otb_nights, ln.otb_revenue, ln.nights, ln.revenue, ln.nights_low, ln.nights_high, ln.nights_ml,
                   ln.nights_pickup, ln.ly_nights)


def publish(property_ids) -> int | None:
    """Replace these properties' rows with their latest run (none: rows removed). Returns rows written, None if
    not done (no table, or it failed: logged; the run itself is kept)."""
    ids = sorted(set(property_ids))
    if not ids or not available():
        return None
    runs = list(SystemForecastRun.objects.filter(property_id__in=ids, is_latest=True).select_related('property'))
    try:
        with opera_atomic(), opera_cursor() as cur:
            cur.execute(f'DELETE FROM {table()} WHERE property_id = ANY(%s)', [ids])
            n = 0
            with cur.cursor.copy(f'COPY {table()} ({", ".join(COLUMNS)}) FROM STDIN') as copy:
                for row in _rows(runs):
                    copy.write_row(row)
                    n += 1
            return n
    except DatabaseError:
        log.exception('loading the system forecast into %s failed', table())
        return None


def rebuild() -> dict:
    """Reload every property's latest run; drop rows of properties that have none."""
    if not available():
        return {'available': False}
    with_runs = list(SystemForecastRun.objects.filter(is_latest=True).values_list('property_id', flat=True).distinct())
    try:
        with opera_atomic(), opera_cursor() as cur:
            cur.execute(f'DELETE FROM {table()} WHERE NOT (property_id = ANY(%s))', [with_runs])
    except DatabaseError:
        log.exception('clearing %s failed', table())
        return {'available': False}
    rows = publish(with_runs) if with_runs else 0
    return {'available': True, 'properties': len(with_runs), 'rows': rows or 0}
