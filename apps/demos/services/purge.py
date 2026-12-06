"""
Remove every demo row: dashboard demo feed rows, demo properties (with all their mappings, attributes,
KPI rows, subscriptions, access rows), demo users and demo organizations.

Deletes with plain SQL, children first, following every relation Django knows (foreign keys,
one-to-one, many-to-many link tables; SET NULL links are cleared). Django's own delete would load
millions of mapping rows into memory. Batches of properties, one transaction each.

Only rows tagged as demo are touched: organizations ZDEMO-*, properties of those organizations whose
resort starts with ZD, users @demo.invalid.
"""

from __future__ import annotations

import time
from collections import defaultdict

from django.contrib.auth import get_user_model
from django.db import connection, models, transaction
from django.utils import timezone

from apps.core.common.dbvendor import opera_atomic, opera_cursor
from apps.demos.models import DemoRun
from apps.demos.services import names as N
from apps.demos.services.seed import assert_allowed, dashboard, relation_ready

DELETE_RULES = {models.CASCADE, models.PROTECT, models.RESTRICT}


def _q(name):
    return connection.ops.quote_name(name)


def _purge(cur, model, where, params, counts, depth=0):
    """Delete the rows of `model` matching `where` (SQL on its table), and everything that points at them."""
    if depth > 8:
        raise RuntimeError(f'Relations too deep at {model.__name__}')
    table, pk = _q(model._meta.db_table), _q(model._meta.pk.column)
    sub = f'select {pk} from {table} where {where}'
    # link tables of this model's own many-to-many fields (e.g. user groups)
    for f in model._meta.local_many_to_many:
        through = f.remote_field.through
        col = next(x.column for x in through._meta.concrete_fields if x.is_relation and x.related_model is model)
        cur.execute(f'delete from {_q(through._meta.db_table)} where {_q(col)} in ({sub})', params)
    for rel in model._meta.related_objects:
        child = rel.related_model
        if rel.many_to_many:            # e.g. portfolio <-> property
            through = rel.through
            col = next(x.column for x in through._meta.concrete_fields if x.is_relation and x.related_model is model)
            cur.execute(f'delete from {_q(through._meta.db_table)} where {_q(col)} in ({sub})', params)
            continue
        if child is model:
            continue                    # self links: the same rows go in this statement
        col = _q(rel.field.column)
        if rel.on_delete is models.SET_NULL:
            cur.execute(f'update {_q(child._meta.db_table)} set {col} = null where {col} in ({sub})', params)
        elif rel.on_delete in DELETE_RULES:
            _purge(cur, child, f'{col} in ({sub})', params, counts, depth + 1)
    cur.execute(f'delete from {table} where {where}', params)
    if cur.rowcount:
        counts[model._meta.verbose_name_plural.title() if depth == 0 else model.__name__] += cur.rowcount


def demo_inventory():
    """What demo data there is: organizations, properties, users, and anything that would block a purge."""
    from apps.properties.core.models import Organization, Property

    User = get_user_model()
    orgs = Organization.objects.filter(code__startswith=N.ORG_PREFIX)
    props = Property.objects.filter(organization__in=orgs, resort__startswith=N.RESORT_PREFIX)
    foreign = Property.objects.filter(organization__in=orgs).exclude(resort__startswith=N.RESORT_PREFIX)
    users = User.objects.filter(email__endswith=f'@{N.EMAIL_DOMAIN}', is_superuser=False)
    return {'organizations': orgs, 'properties': props, 'foreign': foreign, 'users': users}


def purge_demo_data(*, log=print, batch=50, user=None) -> DemoRun:
    assert_allowed()
    from apps.properties.core.models import Organization, Property

    inv = demo_inventory()
    run = DemoRun.objects.create(kind=DemoRun.Kind.PURGE, created_by=user if getattr(user, 'pk', None) else None,
                                 params={'batch': batch})
    counts, timings = defaultdict(int), {}
    started = time.perf_counter()
    try:
        for name in ('demo_daily', 'demo_status'):      # the demo feed, in the hotel data database
            if relation_ready(dashboard(name), 'DELETE'):
                with opera_atomic(), opera_cursor() as ocur:
                    ocur.execute(f'delete from {dashboard(name)} where resort like %s', [f'{N.RESORT_PREFIX}%'])
                    counts[f'dashboard.{name}'] += ocur.rowcount
        timings['dashboard feed'] = round(time.perf_counter() - started, 2)

        with connection.cursor() as cur:
            t = time.perf_counter()
            ids = list(inv['properties'].values_list('pk', flat=True))
            for i in range(0, len(ids), batch):
                chunk = ids[i:i + batch]
                with transaction.atomic():
                    _purge(cur, Property, f'{_q(Property._meta.pk.column)} = any(%s)', [chunk], counts)
                log(f'  properties: {min(i + batch, len(ids))} of {len(ids)} removed')
            timings['properties'] = round(time.perf_counter() - t, 2)

            t = time.perf_counter()
            User = get_user_model()
            uids = list(inv['users'].values_list('pk', flat=True))
            for i in range(0, len(uids), 500):
                with transaction.atomic():
                    _purge(cur, User, f'{_q(User._meta.pk.column)} = any(%s)', [uids[i:i + 500]], counts)
            timings['users'] = round(time.perf_counter() - t, 2)

            t = time.perf_counter()
            keep = set(inv['foreign'].values_list('organization_id', flat=True))
            org_ids = list(inv['organizations'].exclude(pk__in=keep).values_list('pk', flat=True))
            if org_ids:
                with transaction.atomic():
                    _purge(cur, Organization, f'{_q(Organization._meta.pk.column)} = any(%s)', [org_ids], counts)
            if keep:
                log(f'  kept {len(keep)} demo organization(s): they hold properties that are not demo properties')
            timings['organizations'] = round(time.perf_counter() - t, 2)
        run.status = DemoRun.Status.DONE
        run.message = f'{len(ids)} properties, {len(uids)} users, {len(org_ids)} organizations removed'
    except Exception as exc:
        run.status = DemoRun.Status.FAILED
        run.message = f'{exc.__class__.__name__}: {exc}'
        raise
    finally:
        run.counts, run.timings, run.finished_at = dict(counts), timings, timezone.now()
        run.save()
    return run
