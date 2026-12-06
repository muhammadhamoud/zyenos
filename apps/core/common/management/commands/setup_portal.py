"""
First-time setup (and health check) of the portal, step by step. Safe to run again: every step
only adds what is missing.

    python manage.py setup_portal --check                 # what is done and what is left; changes nothing
    python manage.py setup_portal                         # run every step that can run unattended
    python manage.py setup_portal --only standard,opera   # some steps only (see --list)
    python manage.py setup_portal --admin-email me@example.com          # + first site owner
          (password from the DJANGO_SUPERUSER_PASSWORD environment variable, never on the command line)
    python manage.py setup_portal --properties-csv ..\\..\\data\\properties.csv --organization HAMOUD
    python manage.py setup_portal --standard-from DXBJV  # Standard organization from a real property

Steps, in order: database, migrate, cache, roles, admin, standard, properties, opera, dashboard,
reports. Steps that need the postgres login (the SQL scripts) or a decision (which properties,
which reports) are checked and explained, not run.
"""

from __future__ import annotations

import os

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

OK, TODO, WARN, DONE, SKIP = 'ok', 'todo', 'warn', 'done', 'skip'
MARK = {OK: '[ok]  ', TODO: '[todo]', WARN: '[warn]', DONE: '[done]', SKIP: '[skip]'}


class Command(BaseCommand):
    help = 'First-time setup and health check of the portal, step by step (--check changes nothing).'

    STEPS = [
        ('database', 'Database connections (portal and hotel data)'),
        ('migrate', 'Django tables (migrations)'),
        ('cache', 'Cache table (login lock-out counters)'),
        ('roles', 'Roles and job titles'),
        ('admin', 'First site owner (superuser)'),
        ('standard', 'Standard organization with the standard mappings'),
        ('properties', 'Organizations and properties'),
        ('opera', 'Source codes from Opera (config schema)'),
        ('dashboard', 'Dashboard feed (schema dashboard)'),
        ('reports', 'Power BI report catalog'),
    ]

    def add_arguments(self, parser):
        parser.add_argument('--check', action='store_true', help='Only report what is done and what is left.')
        parser.add_argument('--list', action='store_true', help='List the steps and stop.')
        parser.add_argument('--only', help='Comma separated steps to run.')
        parser.add_argument('--skip', help='Comma separated steps to leave out.')
        parser.add_argument('--admin-email', help='Create this site owner when there is none (password: DJANGO_SUPERUSER_PASSWORD).')
        parser.add_argument('--standard-from', action='append', default=[],
                            help='Property (resort) the Standard organization takes its standards from (repeatable).')
        parser.add_argument('--properties-csv', help='Import properties from this CSV (see README, Importing real properties).')
        parser.add_argument('--organization', help='Organization code for --properties-csv.')

    # ------------------------------------------------------------------ driver
    def handle(self, *args, **o):
        keys = [k for k, _ in self.STEPS]
        if o['list']:
            for k, title in self.STEPS:
                self.stdout.write(f'{k:12} {title}')
            return
        chosen = keys
        if o['only']:
            chosen = [k.strip() for k in o['only'].split(',') if k.strip()]
        if o['skip']:
            skip = {k.strip() for k in o['skip'].split(',')}
            chosen = [k for k in chosen if k not in skip]
        unknown = [k for k in chosen if k not in keys]
        if unknown:
            raise CommandError(f'Unknown step {", ".join(unknown)}. Steps: {", ".join(keys)}.')

        self.o, self.check = o, o['check']
        self.stdout.write(self.style.MIGRATE_HEADING(
            ('Checking' if self.check else 'Setting up') + f' the portal: database {connection.settings_dict["NAME"]}, '
            f'schema {getattr(settings, "DB_SCHEMA", "portal")}, settings {os.environ.get("DJANGO_SETTINGS_MODULE", "")}'))
        todo = []
        for n, (key, title) in enumerate(self.STEPS, start=1):
            if key not in chosen:
                continue
            try:
                status, detail, hint = getattr(self, f'step_{key}')()
            except Exception as exc:   # report and go on: later steps tell what they need
                status, detail, hint = WARN, f'{exc.__class__.__name__}: {exc}', ''
            style = {OK: self.style.SUCCESS, DONE: self.style.SUCCESS, TODO: self.style.WARNING,
                     WARN: self.style.ERROR, SKIP: self.style.NOTICE}[status]
            self.stdout.write(style(f'{MARK[status]} {n:>2}. {title}') + (f': {detail}' if detail else ''))
            if hint and status in (TODO, WARN, SKIP):
                self.stdout.write(f'            -> {hint}')
                todo.append((title, hint))
            if key == 'database' and status == WARN:
                self.stdout.write(self.style.ERROR('Stopping: the database is not reachable.'))
                return
        self.stdout.write('')
        if todo:
            self.stdout.write(self.style.MIGRATE_HEADING(f'{len(todo)} thing{"s" if len(todo) != 1 else ""} left:'))
            for title, hint in todo:
                self.stdout.write(f'  - {title}: {hint}')
        else:
            self.stdout.write(self.style.SUCCESS('All set. Start the server: python manage.py runserver, then open /accounts/login/.'))

    # ------------------------------------------------------------------ helpers
    def _relation_exists(self, name, conn=None):
        """A table or view of the portal database (conn: another connection, e.g. the hotel data's)."""
        conn = conn or connection
        if conn.vendor != 'postgresql':
            return name in conn.introspection.table_names()
        with conn.cursor() as c:
            c.execute('select to_regclass(%s) is not null', [name])
            return c.fetchone()[0]

    def _can_select(self, name, conn):
        with conn.cursor() as c:
            c.execute("select has_table_privilege(%s, 'select')", [name])
            return c.fetchone()[0]

    def _quiet(self, *args, **kw):
        kw.setdefault('verbosity', 0)
        call_command(*args, **kw)

    # ------------------------------------------------------------------ steps
    def step_database(self):
        schema = getattr(settings, 'DB_SCHEMA', 'portal')
        cfg = connection.settings_dict
        detail = f'portal: {connection.vendor} {cfg["USER"]}@{cfg["HOST"] or "local"}/{cfg["NAME"]}'
        connection.ensure_connection()
        if connection.vendor == 'postgresql':
            with connection.cursor() as c:
                c.execute('select exists(select 1 from information_schema.schemata where schema_name = %s)', [schema])
                has_schema = c.fetchone()[0]
            if not has_schema:
                return TODO, detail + f', schema {schema} missing', ('run scripts/portal_database.sql, then scripts/app_schemas.sql '
                                                                     'in the portal database, as postgres')
        from apps.core.common.dbvendor import OPERA, opera_configured, opera_data_available
        if not opera_configured():
            return OK, detail + '; hotel data: none configured (OPERA_DB_NAME empty)', ''
        ocfg = settings.DATABASES[OPERA]
        odetail = f'hotel data: {ocfg["USER"]}@{ocfg["HOST"] or "local"}/{ocfg["NAME"]}'
        if not opera_data_available():
            return WARN, f'{detail}; {odetail} not reachable or not PostgreSQL', 'check OPERA_DB_* in .env'
        return OK, f'{detail}; {odetail}', ''

    def step_migrate(self):
        from django.db.migrations.executor import MigrationExecutor
        plan = MigrationExecutor(connection).migration_plan(MigrationExecutor(connection).loader.graph.leaf_nodes())
        if not plan:
            return OK, 'up to date', ''
        if self.check:
            return TODO, f'{len(plan)} migrations to apply', 'python manage.py migrate'
        self._quiet('migrate', interactive=False)
        return DONE, f'{len(plan)} migrations applied', ''

    def step_cache(self):
        table = settings.CACHES['default'].get('LOCATION', '')
        if 'DatabaseCache' not in settings.CACHES['default']['BACKEND'] or self._relation_exists(table):
            return OK, table or 'not a database cache', ''
        if self.check:
            return TODO, f'table {table} missing', 'python manage.py createcachetable'
        self._quiet('createcachetable')
        return DONE, f'table {table} created', ''

    def step_roles(self):
        from django.contrib.auth.models import Group

        from apps.usermanagement.roles.services import seed_default_groups
        groups = Group.objects.count()
        if self.check:
            return (OK, f'{groups} role groups', '') if groups else (TODO, 'no role groups', 'python manage.py seed_roles')
        seed_default_groups()
        from apps.usermanagement.profiles.management.commands.seed_job_titles import seed_job_titles
        titles = seed_job_titles()
        return DONE, f'{Group.objects.count()} role groups (+{Group.objects.count() - groups}), {titles} job titles added', ''

    def step_admin(self):
        from django.contrib.auth import get_user_model
        User = get_user_model()
        owners = User.objects.filter(is_superuser=True, is_active=True)
        if owners.exists():
            return OK, f'{owners.count()} site owner{"s" if owners.count() != 1 else ""} ({owners.order_by("pk").first().email}, …)', ''
        email, password = self.o['admin_email'], os.environ.get('DJANGO_SUPERUSER_PASSWORD')
        if self.check or not email or not password:
            return TODO, 'no site owner yet', ('python manage.py createsuperuser  (or --admin-email you@example.com '
                                               'with DJANGO_SUPERUSER_PASSWORD set in the environment)')
        User.objects.create_superuser(email=email, username=email.split('@')[0], password=password)
        return DONE, f'site owner {email} created', ''

    def step_standard(self):
        from apps.properties.core.models import Property
        from apps.settings.mappings.services.standard_org import setup_standard, standard_property
        from apps.settings.mappings.services.standardize import hierarchy_domains

        def coverage(prop):
            return sum(1 for d in hierarchy_domains() if d.mapping_model.objects.filter(property=prop).exists())

        master = standard_property()
        total = len(hierarchy_domains())
        if self.check:
            if master is None:
                return TODO, 'not set up', 'python manage.py setup_standard --commit [--from DXBJV]'
            return OK, f'{master.resort}: standards in {coverage(master)} of {total} domains', ''
        sources = []
        for ref in self.o['standard_from']:
            p = Property.objects.filter(resort__iexact=ref).first()
            if p is None:
                raise CommandError(f'--standard-from: no property {ref}.')
            sources.append(p)
        out = setup_standard(from_properties=sources)
        added = [line for line in out.lines if '+' in line]
        detail = (f'{out.property.resort}: standards in {coverage(out.property)} of {total} domains'
                  + (f', {len(added)} domains filled' if added else ', nothing missing'))
        return (DONE if (added or out.property_created) else OK), detail, ''

    def step_properties(self):
        from apps.properties.core.models import Organization, Property
        from apps.settings.mappings.services.standard_org import standard_codes
        std_org = standard_codes()[0]
        real = Property.objects.exclude(organization__code=std_org)
        orgs = Organization.objects.exclude(code=std_org).count()
        csv = self.o['properties_csv']
        if csv and not self.check:
            args = [csv] + (['--organization', self.o['organization']] if self.o['organization'] else [])
            call_command('import_properties', *args, stdout=self.stdout)
            return DONE, f'{orgs} organizations, {real.count()} properties after the import', ''
        if not real.exists():
            return TODO, f'{orgs} organizations, no properties', (
                'create an organization (/properties/organizations/new/), then properties: '
                'New property (from Opera, by hand, or Load from Excel), or --properties-csv / import_properties')
        return OK, f'{orgs} organizations, {real.count()} properties ({real.filter(is_active=True).count()} active)', ''

    def step_opera(self):
        from apps.properties.core.models import Property
        from apps.settings.mappings.services.standard_org import standard_codes
        from apps.core.common.dbvendor import opera_data_available, opera_db
        schema = getattr(settings, 'OPERA_CONFIG_SCHEMA', 'config')
        if not opera_data_available():
            return SKIP, 'no hotel data database', 'set OPERA_DB_* in .env (see README, Database configuration)'
        opera = opera_db()
        if not self._relation_exists(f'{schema}.property_def', opera):
            return SKIP, f'{schema}.property_def not found', 'load Opera files with the ROI loader (process_xml.py) and grant read access (scripts/db_roles.sql)'
        if not self._can_select(f'{schema}.property_def', opera):
            return WARN, f'no read access to {schema}', 'run scripts/db_roles.sql as postgres in the hotel data database'
        with opera.cursor() as c:
            c.execute(f'select count(distinct resort) from {schema}.property_def')
            resorts = c.fetchone()[0]
        props = Property.objects.filter(is_active=True).exclude(organization__code=standard_codes()[0])
        if not props.exists():
            return OK, f'{resorts} resorts in Opera; no portal property to sync yet', ''
        if self.check:
            return OK, f'{resorts} resorts in Opera, {props.count()} active properties', 'python manage.py sync_opera_codes --commit'
        args = []
        for p in props:
            args += ['--resort', p.resort]
        self._quiet('sync_opera_codes', *args, '--commit')
        return DONE, f'codes synced for {props.count()} properties (new codes mapped like the other properties)', ''

    def step_dashboard(self):
        from apps.core.common.dbvendor import opera_data_available, opera_db
        schema = getattr(settings, 'OPERA_DASHBOARD_SCHEMA', 'dashboard')
        view = f'{schema}.property_daily'
        if not opera_data_available():
            return SKIP, 'no hotel data database', 'set OPERA_DB_* in .env'
        opera = opera_db()
        if not self._relation_exists(view, opera):
            return TODO, f'{view} missing', 'run scripts/dashboard_views.sql as postgres in the hotel data database (the Dashboard page shows empty until then)'
        if not self._can_select(view, opera):
            return WARN, f'no read access to {view}', 'run scripts/dashboard_views.sql as postgres (it re-grants access)'
        etl = self._relation_exists('etl.load_log', opera) and self._can_select('etl.load_log', opera)
        return (OK, f'{view} readable' + ('' if etl else '; etl.load_log not readable'),
                '' if etl else 'optional: scripts/grant_etl_read.sql as postgres (load detail on Data Management)')

    def step_reports(self):
        from apps.powerbi.embedded.models import PowerBIReport, ReportGroup
        groups, reports = ReportGroup.objects.count(), PowerBIReport.objects.filter(is_active=True).count()
        tenant = bool(getattr(settings, 'POWERBI_TENANT_ID', '') or os.environ.get('POWERBI_TENANT_ID'))
        if not reports:
            return TODO, f'{groups} groups, no reports', 'python manage.py add_report --help (or Django admin > Power BI reports)'
        detail = f'{groups} groups, {reports} reports' + ('' if tenant else '; POWERBI_* not set in .env, reports show a configuration notice')
        return (OK if tenant else WARN), detail, '' if tenant else 'fill POWERBI_TENANT_ID, POWERBI_CLIENT_ID, POWERBI_CLIENT_SECRET in .env'
