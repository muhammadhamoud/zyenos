"""
Put each app's tables in its own PostgreSQL schema (settings.DB_APP_SCHEMAS, e.g. mappings -> `settings`).

Django never names a schema: every schema is on the connection's search path (settings.DB_SEARCH_PATH),
so models, migrations and raw SQL keep using plain table names. New tables are created in the first
schema of the path (DB_SCHEMA, `portal`); after every `migrate` the post_migrate hook moves the tables
of the listed apps to their schema. `ALTER TABLE ... SET SCHEMA` takes the table's indexes, constraints
and owned sequences along and keeps foreign keys and views working (they point at the table, not its name).

The schemas themselves are made by scripts/app_schemas.sql, run as postgres: the portal login may not
create schemas. Until a schema exists its app's tables simply stay where they are.
"""

from dataclasses import dataclass

from django.apps import apps
from django.conf import settings
from django.db import DEFAULT_DB_ALIAS, connections, transaction


@dataclass
class Placement:
    app: str
    table: str
    schema: str | None       # where it is now (None: table not created yet)
    target: str
    status: str               # ok | move | moved | no schema | no rights | missing


def app_tables(label: str) -> list[str]:
    """Tables Django manages for one app: its models and their auto-created many-to-many tables."""
    tables = []
    for model in apps.get_app_config(label).get_models(include_auto_created=True):
        if model._meta.managed and not model._meta.proxy:
            tables.append(model._meta.db_table)
    return sorted(set(tables))


def plan(using: str = DEFAULT_DB_ALIAS, labels=None) -> list[Placement]:
    mapping = getattr(settings, 'DB_APP_SCHEMAS', {}) or {}
    labels = [label for label in (labels or mapping) if label in mapping and label in apps.app_configs]
    if not labels:
        return []
    path = list(getattr(settings, 'DB_SEARCH_PATH', [settings.DB_SCHEMA]))
    targets = {mapping[label] for label in labels}
    with connections[using].cursor() as cur:
        cur.execute("""select c.relname, n.nspname from pg_class c join pg_namespace n on n.oid = c.relnamespace
                        where c.relkind in ('r', 'p') and n.nspname = any(%s)""", [list({*path, *targets})])
        where: dict[str, list[str]] = {}
        for table, schema in cur.fetchall():
            where.setdefault(table, []).append(schema)
        cur.execute("""select nspname, has_schema_privilege(nspname, 'CREATE') from pg_namespace
                        where nspname = any(%s)""", [list(targets)])
        schemas = dict(cur.fetchall())

    out = []
    for label in labels:
        target = mapping[label]
        for table in app_tables(label):
            found = where.get(table, [])
            current = target if target in found else (found[0] if found else None)
            if current is None:
                status = 'missing'
            elif current == target:
                status = 'ok'
            elif target not in schemas:
                status = 'no schema'
            elif not schemas[target]:
                status = 'no rights'
            else:
                status = 'move'
            out.append(Placement(label, table, current, target, status))
    return out


def move(using: str = DEFAULT_DB_ALIAS, labels=None, log=None) -> list[Placement]:
    """Move every table that is ready to move, in one transaction. Returns the full plan, moved rows marked."""
    rows = plan(using, labels)
    todo = [r for r in rows if r.status == 'move']
    if not todo:
        return rows
    conn = connections[using]
    with transaction.atomic(using=using), conn.cursor() as cur:
        for r in todo:
            cur.execute(f'ALTER TABLE {conn.ops.quote_name(r.schema)}.{conn.ops.quote_name(r.table)} '
                        f'SET SCHEMA {conn.ops.quote_name(r.target)}')
            r.status = 'moved'
            if log:
                log(f'  {r.table}: {r.schema} -> {r.target}')
    return rows


def after_migrate(sender, using=DEFAULT_DB_ALIAS, verbosity=1, **kwargs):
    """post_migrate: put the tables of the app just migrated into its schema, once that schema exists."""
    if sender.label not in (getattr(settings, 'DB_APP_SCHEMAS', {}) or {}):
        return
    if connections[using].vendor != 'postgresql':
        return
    rows = move(using, [sender.label])
    moved = sum(r.status == 'moved' for r in rows)
    if moved and verbosity:
        print(f'  Moved {moved} table(s) of {sender.label} to schema {rows[0].target}.')
