"""
Time the main pages as users with different reach: the site owner (every property), a demo Owner
(one organization), a demo Manager (one or two clusters) and a demo Viewer (a few properties).
Each user works on *All properties* (their whole reach), the heaviest scope they can choose.

Per page: status, the first (cold) request, the median of the next `repeat` (warm), SQL queries
and response size. Runs in this process with Django's test client against the configured
database: no server needed, nothing is changed apart from sessions and the cache.
"""

from __future__ import annotations

import statistics
import time

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.demos.models import DemoRun
from apps.demos.services import names as N
from apps.demos.services.seed import assert_allowed

PAGES = [
    ('Dashboard', '/analytics/metrics/'),
    ('Dashboard: this year', '/analytics/metrics/?period=YTD'),
    ('Property profiles', '/properties/profiles/'),
    ('Portfolios', '/properties/portfolios/'),
    ('Mappings overview', '/settings/mappings/'),
    ('Mapping audit', '/settings/mappings/audit/'),
    ('Segmentation codes', '/settings/mappings/segmentations/details/'),
    ('Rate codes, unmapped', '/settings/mappings/rate-codes/details/?unmapped=on'),
    ('Companies', '/settings/mappings/companies/details/'),
    ('Reports', '/reports/'),
    ('Budget', '/planning/budget/'),
    ('Users', '/users/'),
    ('Data management', '/dataops/'),
    ('Analytics: executive', '/analytics/executive/'),
    ('API: properties', '/api/v1/properties/'),
    ('API: search', '/api/v1/search/?q=hotel'),
]
SLOW_MS, MANY_QUERIES = 1000, 100


def benchmark_users():
    """(label, user) for each kind of reach; a demo role is skipped when there is no such demo user."""
    User = get_user_model()
    out = []
    owner = User.objects.filter(is_superuser=True, is_active=True).order_by('pk').first()
    if owner:
        out.append(('Site owner (all)', owner))
    demo = User.objects.filter(email__endswith=f'@{N.EMAIL_DOMAIN}', is_active=True)
    for role, label in (('Owner', 'Owner (organization)'), ('Manager', 'Manager (clusters)'), ('Viewer', 'Viewer (few)')):
        u = demo.filter(groups__name=role).order_by('pk').first()
        if u:
            out.append((label, u))
    return out


def run_benchmark(*, pages=None, repeat=3, log=print, user=None) -> DemoRun:
    assert_allowed()
    pages = pages or PAGES
    run = DemoRun.objects.create(kind=DemoRun.Kind.BENCHMARK, params={'repeat': repeat, 'pages': [p for _, p in pages]},
                                 created_by=user if getattr(user, 'pk', None) else None)
    rows = []
    try:
        for who, u in benchmark_users():
            client = Client(HTTP_HOST='localhost')
            client.force_login(u)
            client.post('/properties/switch/', {'scope': 'all'})          # the user's whole reach
            from apps.core.common.access import get_accessible_properties
            reach = get_accessible_properties(u).count()
            log(f'{who}: {u.email}, {reach} properties')
            for label, url in pages:
                times, size, queries, status = [], 0, 0, 0
                for i in range(repeat + 1):
                    with CaptureQueriesContext(connection) as ctx:
                        t = time.perf_counter()
                        resp = client.get(url)
                        ms = (time.perf_counter() - t) * 1000
                    content = getattr(resp, 'content', b'') if not getattr(resp, 'streaming', False) else b''
                    if i == 0:
                        cold, status, size, queries = ms, resp.status_code, len(content), len(ctx.captured_queries)
                    else:
                        times.append(ms)
                warm = statistics.median(times) if times else cold
                row = {'user': who, 'reach': reach, 'page': label, 'url': url, 'status': status, 'cold_ms': round(cold),
                       'warm_ms': round(warm), 'queries': queries, 'kb': round(size / 1024)}
                row['flag'] = ' '.join(x for x in (
                    'SLOW' if warm >= SLOW_MS else '', 'QUERIES' if queries >= MANY_QUERIES else '',
                    'ERROR' if status >= 500 else '') if x)
                rows.append(row)
                log(f'  {label:24} {status}  cold {row["cold_ms"]:>6} ms  warm {row["warm_ms"]:>6} ms  '
                    f'{queries:>4} queries  {row["kb"]:>5} KB  {row["flag"]}')
        run.status = DemoRun.Status.DONE
        slow = [r for r in rows if r['flag']]
        run.message = f'{len(rows)} page loads timed, {len(slow)} flagged'
    except Exception as exc:
        run.status = DemoRun.Status.FAILED
        run.message = f'{exc.__class__.__name__}: {exc}'
        raise
    finally:
        run.results, run.finished_at = rows, timezone.now()
        run.save()
    return run


def table_sizes():
    """Rows and size of the biggest portal tables (estimates from the statistics, instant)."""
    with connection.cursor() as cur:
        cur.execute("""
            select c.relname, c.reltuples::bigint, pg_total_relation_size(c.oid)
              from pg_class c join pg_namespace n on n.oid = c.relnamespace
             where n.nspname = any(current_schemas(false)) and c.relkind = 'r'
             order by pg_total_relation_size(c.oid) desc limit 15""")
        return cur.fetchall()
