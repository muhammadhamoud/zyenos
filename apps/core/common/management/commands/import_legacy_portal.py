"""
Copy the portal's own data from the legacy database (`django`, schema `core`) into the
current database/schema (default `opera.portal`). Read-only on the legacy side.

    python manage.py import_legacy_portal                    # dry run: shows what would be copied
    python manage.py import_legacy_portal --commit           # copy (target tables must be empty)

Only tables that exist on both sides are copied, using the columns they share. Django's own
bookkeeping (migrations, content types, permissions, sessions, admin log) is not copied:
`migrate` and `seed_roles` recreate it. Mapping codes are upper-cased; rows that would then
collide on (property, code) are skipped and reported.
"""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

# Parent tables first so foreign keys resolve.
TABLE_ORDER = [
    'organizations', 'properties', 'auth_group', 'users', 'users_groups', 'user_property_access', 'profiles',
    'notifications', 'announcements', 'announcements_properties', 'announcement_acknowledgements',
    'powerbi_report_groups', 'powerbi_property_report_group_subscriptions', 'powerbi_reports',
    'dataops_source_systems', 'dataops_expected_file_definitions', 'dataops_file_records',
    'security_events', 'analytics_property_daily_metrics',
]
MAPPING_PREFIX = 'settings_'
# Mapping tables: groups -> categories -> mappings -> details (rate codes last: they reference details).
MAPPING_LEVEL_ORDER = ['_groups', '_categories', '_mappings', 'settings_segments', '_details']
SKIP = {'django_migrations', 'django_content_type', 'django_session', 'django_admin_log', 'auth_permission',
        'auth_group_permissions', 'users_user_permissions', 'django_cache'}


def mapping_sort_key(table: str):
    if table == 'settings_rate_code_details':
        return (9, table)
    for rank, marker in enumerate(MAPPING_LEVEL_ORDER):
        if table == marker or table.endswith(marker):
            return (rank, table)
    return (8, table)


class Command(BaseCommand):
    help = 'Copy portal data from the legacy database into the current one.'

    def add_arguments(self, parser):
        parser.add_argument('--legacy-db', default='django')
        parser.add_argument('--legacy-schema', default='core')
        parser.add_argument('--commit', action='store_true', help='Write the data (default is a dry run).')

    def handle(self, *args, legacy_db, legacy_schema, commit, **options):
        db = settings.DATABASES['default']
        legacy = psycopg.connect(
            dbname=legacy_db, user=db['USER'], password=db['PASSWORD'], host=db['HOST'], port=db['PORT'],
        )
        legacy.read_only = True
        legacy_tables = self._tables(legacy, legacy_schema)
        with connection.cursor() as cur:
            # The portal's tables sit in DB_SCHEMA and the app schemas (DB_APP_SCHEMAS): look in all of them.
            target_tables = self._tables(cur.connection, settings.DB_SEARCH_PATH)
            table_schema = self._table_schemas(cur.connection, settings.DB_SEARCH_PATH)

        common = (legacy_tables.keys() & target_tables.keys()) - SKIP
        ordered = [t for t in TABLE_ORDER if t in common]
        ordered += sorted((t for t in common if t.startswith(MAPPING_PREFIX)), key=mapping_sort_key)
        ordered += sorted(common - set(ordered))
        not_copied = sorted(set(legacy_tables) - common - SKIP)

        if commit:
            with connection.cursor() as cur:
                non_empty = [t for t in ordered if self._count(cur.connection, table_schema[t], t)]
            if non_empty:
                raise CommandError(f'Target tables are not empty: {", ".join(non_empty[:5])} ...')

        total = 0
        with transaction.atomic():
            with connection.cursor() as cur:
                target = cur.connection
                for table in ordered:
                    columns = [c for c in target_tables[table] if c in legacy_tables[table]]
                    rows = self._fetch(legacy, legacy_schema, table, columns)
                    skipped = 0
                    if commit and rows:
                        skipped = self._load(target, table_schema[table], table, columns, target_tables[table], rows)
                    total += len(rows) - skipped
                    note = f'  ({skipped} skipped: duplicate code after upper-casing)' if skipped else ''
                    self.stdout.write(f'{table:55} {len(rows):>7}{note}')
                if commit:
                    self._reset_sequences(target, table_schema, ordered)
        legacy.close()

        if not_copied:
            self.stdout.write(self.style.WARNING('Legacy tables with no target (not copied): ' + ', '.join(not_copied)))
        verb = 'Copied' if commit else 'Would copy'
        self.stdout.write(self.style.SUCCESS(f'{verb} {total} rows across {len(ordered)} tables.'))
        if commit:
            self.stdout.write('Next: python manage.py seed_roles   (re-attach role permissions)')

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _tables(conn, schema) -> dict[str, dict[str, dict]]:
        schemas = [schema] if isinstance(schema, str) else list(schema)
        rows = conn.execute(
            """select table_name, column_name, is_nullable, data_type, column_default
                 from information_schema.columns where table_schema = any(%s) order by ordinal_position""",
            [schemas],
        ).fetchall()
        tables: dict[str, dict[str, dict]] = {}
        for table, column, nullable, data_type, default in rows:
            tables.setdefault(table, {})[column] = {'nullable': nullable == 'YES', 'type': data_type, 'default': default}
        return tables

    @staticmethod
    def _table_schemas(conn, schemas) -> dict[str, str]:
        rows = conn.execute('select table_name, table_schema from information_schema.tables where table_schema = any(%s)',
                            [list(schemas)]).fetchall()
        order = {s: i for i, s in enumerate(schemas)}
        out: dict[str, str] = {}
        for table, schema in sorted(rows, key=lambda r: order[r[1]]):
            out.setdefault(table, schema)
        return out

    @staticmethod
    def _count(conn, schema, table) -> int:
        return conn.execute(sql.SQL('select count(*) from {}.{}').format(sql.Identifier(schema), sql.Identifier(table))).fetchone()[0]

    @staticmethod
    def _fetch(conn, schema, table, columns):
        query = sql.SQL('select {} from {}.{}').format(
            sql.SQL(', ').join(map(sql.Identifier, columns)), sql.Identifier(schema), sql.Identifier(table)
        )
        return conn.execute(query).fetchall()

    @staticmethod
    def _load(conn, schema, table, columns, target_cols, rows) -> int:
        """COPY into a temp table, then insert with NOT NULL fallbacks and code normalisation."""
        conn.execute(sql.SQL('create temp table _import (like {}.{} including defaults) on commit drop').format(
            sql.Identifier(schema), sql.Identifier(table)))
        for column, meta in target_cols.items():
            if not meta['nullable']:
                conn.execute(sql.SQL('alter table _import alter column {} drop not null').format(sql.Identifier(column)))
        with conn.cursor().copy(sql.SQL('copy _import ({}) from stdin').format(
                sql.SQL(', ').join(map(sql.Identifier, columns)))) as copy:
            for row in rows:
                copy.write_row([Jsonb(v) if isinstance(v, (dict, list)) else v for v in row])

        insert_cols = [c for c in target_cols if c in columns or not target_cols[c]['nullable']]
        exprs = []
        for column in insert_cols:
            meta = target_cols[column]
            ident = sql.Identifier(column)
            if column == 'code' and table.startswith(MAPPING_PREFIX):
                exprs.append(sql.SQL('upper(trim({}))').format(ident))
            elif meta['nullable']:
                exprs.append(ident)
            elif meta['default']:
                exprs.append(sql.SQL('coalesce({}, {})').format(ident, sql.SQL(meta['default'])))
            elif meta['type'] in ('jsonb', 'json'):
                exprs.append(sql.SQL("coalesce({}, '{{}}'::jsonb)").format(ident))
            elif meta['type'] in ('character varying', 'text'):
                exprs.append(sql.SQL("coalesce({}, '')").format(ident))
            elif meta['type'] == 'boolean':
                exprs.append(sql.SQL('coalesce({}, false)').format(ident))
            elif meta['type'] in ('integer', 'bigint', 'smallint', 'numeric'):
                exprs.append(sql.SQL('coalesce({}, 0)').format(ident))
            else:
                exprs.append(ident)
        order = sql.SQL(' order by id') if 'id' in columns else sql.SQL('')
        result = conn.execute(sql.SQL('insert into {}.{} ({}) select {} from _import{} on conflict do nothing').format(
            sql.Identifier(schema), sql.Identifier(table),
            sql.SQL(', ').join(map(sql.Identifier, insert_cols)), sql.SQL(', ').join(exprs), order,
        ))
        inserted = result.rowcount
        conn.execute('drop table _import')
        return len(rows) - inserted

    @staticmethod
    def _reset_sequences(conn, table_schema, tables):
        for table in tables:
            schema = table_schema[table]
            seq = conn.execute("select pg_get_serial_sequence(%s, 'id')", [f'{schema}."{table}"']).fetchone()
            if seq and seq[0]:
                conn.execute(sql.SQL('select setval(%s, coalesce((select max(id) from {}.{}), 0) + 1, false)').format(
                    sql.Identifier(schema), sql.Identifier(table)), [seq[0]])
