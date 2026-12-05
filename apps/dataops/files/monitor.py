"""
What each property sent, day by day, and why a day is missing. Read-only sources:

- config.extract_runs   one row per daily file the loader loaded (resort, business_date, source_file,
                        extract_ts = when Opera produced it, created_at = first load).
- etl.load_log          per file x process: status, counts, errors, truncation. Read only when the
                        portal login may (scripts/grant_etl_read.sql); without it the page still works
                        from extract_runs, just without the per-process detail.
- the loader inbox      ROI_LANDING_DIR/<YYYYMMDD>/ROI_DAILY_<RESORT>_<YYYYMMDD>.XML: received files.
- FileUpload / ReloadRequest (portal): files users sent and reloads they asked for.

The file for business date D arrives on D+1 morning and is due at ROI_FILE_DUE_HOUR. A day with no
file is "covered" when a file of one of the next ROI_COVER_DAYS days loaded, because each daily file
also carries the last few days.
"""

from __future__ import annotations

import datetime as dt
import logging
import json
import os
import re
from dataclasses import dataclass, field

from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone
from apps.core.common.dbvendor import opera_data_available

from apps.dataops.files.models import FileUpload, ReloadRequest

FILE_RE = re.compile(r'^ROI_DAILY_(?P<resort>[A-Za-z0-9]+)_(?P<date>\d{8})\.XML$', re.IGNORECASE)

# status -> (label, tone, icon)
STATUSES = {
    'loaded': ('Loaded', 'ok', 'fa-check'),
    'warning': ('Loaded with warnings', 'warn', 'fa-exclamation-triangle'),
    'failed': ('Load failed', 'bad', 'fa-times'),
    'received': ('Received, waiting to load', 'info', 'fa-inbox'),
    'covered': ('No file, covered by a later one', 'soft', 'fa-sync-alt'),
    'missing': ('Missing', 'bad', 'fa-exclamation-circle'),
    'expected': ('Not due yet', 'idle', 'fa-clock'),
    'none': ('Not monitored yet', 'none', 'fa-minus'),
}
ATTENTION = ('failed', 'missing', 'warning')


@dataclass
class Day:
    property: object
    date: dt.date
    status: str = 'none'
    reason: str = ''
    file_name: str = ''
    extract_ts: dt.datetime | None = None
    loaded_at: dt.datetime | None = None
    received_at: dt.datetime | None = None
    covered_by: dt.date | None = None
    processes: list = field(default_factory=list)
    uploads: list = field(default_factory=list)
    requests: list = field(default_factory=list)
    stale: bool = False  # received but older than the loader's automatic window

    @property
    def label(self):
        return STATUSES[self.status][0]

    @property
    def tone(self):
        return STATUSES[self.status][1]

    @property
    def icon(self):
        return STATUSES[self.status][2]

    @property
    def needs_attention(self):
        return self.status in ATTENTION or self.stale

    @property
    def open_request(self):
        return next((r for r in self.requests if r.status == ReloadRequest.Status.OPEN), None)


# ---------------------------------------------------------------- sources
def _rows(sql, params):
    if not opera_data_available():
        return []
    with connection.cursor() as cur:
        cur.execute(sql, params)
        cols = [c.name for c in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]


def etl_readable() -> bool:
    """True when the portal login may read etl.load_log (see scripts/grant_etl_read.sql)."""
    if not opera_data_available():
        return False
    try:
        with transaction.atomic(), connection.cursor() as cur:
            cur.execute("select to_regnamespace('etl') is not null and has_schema_privilege('etl', 'USAGE')")
            if not cur.fetchone()[0]:
                return False
            cur.execute("select has_table_privilege('etl.load_log', 'SELECT')")
            return bool(cur.fetchone()[0])
    except Exception:  # missing schema / table in another setup
        return False


def _config_table(name):
    return f'"{settings.OPERA_CONFIG_SCHEMA}".{name}'


def extract_runs(resorts, date_from, date_to) -> dict:
    if not resorts:
        return {}
    rows = _rows(
        f'select upper(resort) as resort, business_date, source_file, extract_ts, created_at, updated_at '
        f'from {_config_table("extract_runs")} where upper(resort) = any(%s) and business_date between %s and %s',
        [list(resorts), date_from, date_to],
    )
    return {(r['resort'], r['business_date']): r for r in rows}


def first_file_dates(resorts) -> dict:
    if not resorts:
        return {}
    rows = _rows(f'select upper(resort) as resort, min(business_date) as first from {_config_table("extract_runs")} '
                 f'where upper(resort) = any(%s) group by 1', [list(resorts)])
    return {r['resort']: r['first'] for r in rows}


def opera_resorts() -> set[str]:
    """Resorts the loader knows: in property_def or with at least one loaded file."""
    rows = _rows(f'select upper(resort) as resort from {_config_table("property_def")} '
                 f'union select upper(resort) from {_config_table("extract_runs")}', [])
    return {r['resort'] for r in rows if r['resort']}


def load_log(resorts, date_from, date_to) -> dict:
    """{(resort, date): {file_name: [latest row per process]}} from etl.load_log."""
    if not resorts:
        return {}
    rows = _rows(
        'select distinct on (file_name, process) upper(resort) as resort, business_date, file_name, process, status, '
        'details, started_at, finished_at from etl.load_log '
        'where upper(resort) = any(%s) and business_date between %s and %s '
        'order by file_name, process, load_id desc',
        [list(resorts), date_from, date_to],
    )
    out = {}
    for r in rows:
        details = r['details']
        r['details'] = json.loads(details) if isinstance(details, str) else (details or {})
        out.setdefault((r['resort'], r['business_date']), {}).setdefault(r['file_name'], []).append(r)
    return out


def inbox(resorts, date_from, date_to) -> dict:
    """{(resort, date): {'name', 'path', 'size', 'received_at'}} for files in the loader inbox."""
    out, root = {}, settings.ROI_LANDING_DIR
    day = date_from
    while day <= date_to:
        folder = os.path.join(root, day.strftime('%Y%m%d'))
        if os.path.isdir(folder):
            for name in os.listdir(folder):
                m = FILE_RE.match(name)
                if m and m['resort'].upper() in resorts and m['date'] == day.strftime('%Y%m%d'):
                    path = os.path.join(folder, name)
                    stat = os.stat(path)
                    out[(m['resort'].upper(), day)] = {
                        'name': name, 'path': path, 'size': stat.st_size,
                        'received_at': dt.datetime.fromtimestamp(stat.st_mtime, tz=dt.timezone.utc),
                    }
        day += dt.timedelta(days=1)
    return out


def last_complete(resorts) -> dict:
    """{(resort, 'config.<table>'): latest business date whose file loaded that table complete (not cut)}.

    Config tables keep one current row per code, so a later complete file repairs an earlier cut one.
    Other tables (reservations ...) are not repaired that way: a later file only resends some records."""
    if not resorts:
        return {}
    rows = _rows(
        "select upper(l.resort) as resort, l.process || '.' || t.key as tbl, max(l.business_date) as last_date "
        'from etl.load_log l, jsonb_each(l.details::jsonb) t '
        "where upper(l.resort) = any(%s) and l.process = 'config' and l.status = 'SUCCESS' and l.file_name not ilike 'ROI_SETUP_ONETIME%%' "
        "and jsonb_typeof(t.value) = 'object' and not (t.value ? 'truncated') "
        "and coalesce((t.value ->> 'received')::int, 0) > 0 "
        'group by 1, 2',
        [list(resorts)],
    )
    return {(r['resort'], r['tbl']): r['last_date'] for r in rows}


# ---------------------------------------------------------------- per-process detail
def _process_summary(rows):
    """Processes of one file -> (rows for display, failed rows, running rows, truncated table names)."""
    shown, failed, running, truncated = [], [], [], []
    for r in sorted(rows, key=lambda x: x['process']):
        details = r['details'] or {}
        tables = {k: v for k, v in details.items() if isinstance(v, dict)}
        cut = [t for t, v in tables.items() if 'truncated' in v or 'truncated_reservations' in v]
        counts = {k: sum(int(v.get(k) or 0) for v in tables.values()) for k in ('received', 'inserted', 'updated', 'deleted')}
        item = {'process': r['process'], 'status': r['status'], 'error': details.get('_error') or '',
                'truncated': cut, 'finished_at': r['finished_at'], **counts}
        shown.append(item)
        if r['status'] == 'FAILED':
            failed.append(item)
        elif r['status'] == 'RUNNING':
            running.append(item)
        truncated += [f"{r['process']}.{t}" for t in cut]
    return shown, failed, running, truncated


# ---------------------------------------------------------------- grid
def business_dates(days: int, now=None) -> list[dt.date]:
    """The last `days` business dates whose file could have arrived, newest last (ends yesterday)."""
    today = timezone.localtime(now or timezone.now()).date()
    return [today - dt.timedelta(days=i) for i in range(days, 0, -1)]


def is_due(day: dt.date, now=None) -> bool:
    now = timezone.localtime(now or timezone.now())
    due = timezone.make_aware(dt.datetime.combine(day + dt.timedelta(days=1), dt.time(settings.ROI_FILE_DUE_HOUR)))
    return now >= due


def build(properties, days: int = 14, now=None) -> dict:
    """
    Status of every (property, business date) in the window, for properties connected to Opera.
    Returns {'rows': [{'property', 'days': [Day], 'attention': [Day], 'last_loaded'}], 'dates', 'latest',
             'not_connected', 'etl': bool, 'totals': {...}}
    """
    now = now or timezone.now()
    today = timezone.localtime(now).date()
    dates = business_dates(days, now)
    known = opera_resorts()
    connected = [p for p in properties if (p.resort or '').upper() in known]
    resorts = {p.resort.upper() for p in connected}
    # look a few days past the window end for "covered by a later file"
    d_from, d_to = dates[0], dates[-1] + dt.timedelta(days=settings.ROI_COVER_DAYS)
    runs = extract_runs(resorts, d_from, d_to)
    has_etl = etl_readable()
    log = load_log(resorts, d_from, d_to) if has_etl else {}
    complete = last_complete(resorts) if has_etl else {}
    received = inbox(resorts, d_from, min(d_to, today))
    firsts = first_file_dates(resorts)
    uploads, requests = {}, {}
    for u in FileUpload.objects.filter(property__in=connected, business_date__range=(d_from, d_to)).select_related('uploaded_by'):
        uploads.setdefault((u.property_id, u.business_date), []).append(u)
    for r in ReloadRequest.objects.filter(property__in=connected, business_date__range=(d_from, d_to)).select_related('requested_by', 'resolved_by'):
        requests.setdefault((r.property_id, r.business_date), []).append(r)
    window_start = today - dt.timedelta(days=settings.ROI_LOADER_DAYS_BACK)

    def loaded_ok(resort, day):
        files = log.get((resort, day))
        if files:
            return all(p['status'] == 'SUCCESS' for rows in files.values() for p in rows)
        return (resort, day) in runs

    rows = []
    for prop in sorted(connected, key=lambda p: p.name):
        resort = prop.resort.upper()
        start = firsts.get(resort) or timezone.localtime(prop.created_at).date()
        cells = []
        for day in dates:
            cell = Day(property=prop, date=day, uploads=uploads.get((prop.id, day), []), requests=requests.get((prop.id, day), []))
            run, files, got = runs.get((resort, day)), log.get((resort, day)), received.get((resort, day))
            if run:
                cell.file_name, cell.extract_ts, cell.loaded_at = run['source_file'], run['extract_ts'], run['created_at']
            if got:
                cell.file_name, cell.received_at = cell.file_name or got['name'], got['received_at']
            if files:
                name = cell.file_name if cell.file_name in files else sorted(files)[-1]
                cell.file_name = name
                cell.processes, failed, running, truncated = _process_summary(files[name])
                if failed:
                    cell.status = 'failed'
                    cell.reason = f'{len(failed)} of {len(cell.processes)} parts failed to load: ' + '; '.join(
                        f"{f['process']}: {f['error'][:140] or 'no detail'}" for f in failed)
                elif running:
                    cell.status, cell.reason = 'received', 'Loading now.'
                else:
                    # a cut config table is repaired once a later file loaded it complete
                    repaired = {t: complete[(resort, t)] for t in truncated
                                if complete.get((resort, t)) and complete[(resort, t)] > day}
                    open_cut = [t for t in truncated if t not in repaired]
                    if open_cut:
                        cell.status = 'warning'
                        cell.reason = ('Loaded, but the PMS cut these sections at 32,000 characters, so some rows may be missing: '
                                       + ', '.join(open_cut[:6]) + ('…' if len(open_cut) > 6 else '') + '.')
                        if all(t.startswith('config.') for t in open_cut):
                            cell.reason += (' It clears when a later file sends them complete (the row-based ROOM_TYPES / '
                                            'RATE_HEADER query has to be deployed on this property\'s PMS database).')
                    else:
                        cell.status, cell.reason = 'loaded', 'All parts loaded.'
                    if repaired:
                        cell.reason += ' The PMS cut ' + ', '.join(
                            f'{t} (repaired by the {d:%d %b} file)' for t, d in repaired.items()) + ' in this file.'
            elif run:
                cell.status = 'loaded'
                cell.reason = 'Loaded.' + ('' if has_etl else ' Per-part detail needs read access to etl.load_log.')
            elif got or cell.uploads:
                cell.status = 'received'
                when = got['received_at'] if got else cell.uploads[0].created_at
                cell.received_at = cell.received_at or when
                if day < window_start:
                    cell.stale = True
                    cell.reason = (f'Received but older than the automatic load window ({settings.ROI_LOADER_DAYS_BACK} days): '
                                   'the site team has to load it.')
                else:
                    cell.reason = 'Received; the next scheduled load picks it up.'
            elif day < start:
                cell.status, cell.reason = 'none', 'Before the first file of this property.'
            elif not is_due(day, now):
                cell.status = 'expected'
                cell.reason = f'The file arrives on {day + dt.timedelta(days=1):%d %b} morning (due {settings.ROI_FILE_DUE_HOUR:02d}:00).'
            else:
                later = next((day + dt.timedelta(days=k) for k in range(1, settings.ROI_COVER_DAYS + 1)
                              if loaded_ok(resort, day + dt.timedelta(days=k))), None)
                if later:
                    cell.status, cell.covered_by = 'covered', later
                    cell.reason = (f'No file for this day, but the {later:%d %b} file loaded it '
                                   f'(each daily file also carries the last {settings.ROI_COVER_DAYS} days).')
                else:
                    cell.status = 'missing'
                    cell.reason = 'No file received from the property (nothing on SFTP or in the inbox).'
            if cell.open_request:
                cell.reason += f' Reload requested by {cell.open_request.requested_by or "a user"} on {timezone.localtime(cell.open_request.created_at):%d %b %H:%M}.'
            cells.append(cell)
        loaded_days = [k[1] for k in runs if k[0] == resort]
        rows.append({
            'property': prop, 'days': cells,
            'attention': [c for c in cells if c.needs_attention],
            'last_loaded': max(loaded_days) if loaded_days else None,
        })

    latest = [r['days'][-1] for r in rows]
    window = [c for r in rows for c in r['days']]
    count = lambda cells, *st: sum(1 for c in cells if c.status in st)
    return {
        'rows': rows, 'dates': dates, 'etl': has_etl,
        'latest_date': dates[-1] if dates else None,
        'not_connected': [p for p in properties if p not in connected],
        'totals': {
            'properties': sum(1 for c in latest if c.status != 'none'),
            'latest_loaded': count(latest, 'loaded', 'warning'),
            'latest_waiting': count(latest, 'received', 'expected'),
            'latest_missing': count(latest, 'missing', 'failed'),
            'missing_days': count(window, 'missing'),
            'failed_days': count(window, 'failed'),
            'warning_days': count(window, 'warning'),
            'covered_days': count(window, 'covered'),
            'attention_properties': sum(1 for r in rows if r['attention']),
        },
    }


def day(prop, business_date, now=None) -> Day:
    """One property's day, with the same rules as the grid."""
    today = timezone.localtime(now or timezone.now()).date()
    span = max(1, (today - business_date).days)
    result = build([prop], days=span, now=now)
    for row in result['rows']:
        for cell in row['days']:
            if cell.date == business_date:
                return cell
    return Day(property=prop, date=business_date, status='none', reason='This property is not connected to the PMS yet.')


ATTENTION_DAYS = 14
ATTENTION_CACHE_SECONDS = 120


def attention_summary(user) -> dict:
    """Problems in the last ATTENTION_DAYS days across the user's properties, for the header chip:
    {'properties': n with a missing/failed/warning day, 'missing': n with a missing or failed day, 'days': problem days}.
    Cached per user for two minutes; never raises."""
    from django.core.cache import cache
    from apps.core.common.access import get_accessible_properties
    key = f'dataops:attention:{user.pk}'
    hit = cache.get(key)
    if hit is not None:
        return hit
    try:
        rows = build(list(get_accessible_properties(user)), days=ATTENTION_DAYS)['rows']
        result = {
            'properties': sum(1 for r in rows if r['attention']),
            'missing': sum(1 for r in rows if any(c.status in ('missing', 'failed') for c in r['attention'])),
            'days': sum(len(r['attention']) for r in rows),
        }
    except Exception:  # noqa: BLE001 - the header must render even if the loader schemas are unreachable
        logging.getLogger(__name__).exception('dataops attention summary failed')
        result = {'properties': 0, 'missing': 0, 'days': 0}
    cache.set(key, result, ATTENTION_CACHE_SECONDS)
    return result
