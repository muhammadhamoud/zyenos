"""
Demo data at scale, for load tests: organizations, clusters, properties, attributes, full mapping
data cloned from real properties, report subscriptions, users with every role and access level,
portfolios, and daily figures scaled from real properties. Everything is bulk-inserted.

Everything made here is tagged (see names.py), so `purge.purge_demo_data` finds and removes it:
organization codes ZDEMO-nnn, resort and property codes ZDnnnn, user e-mails @demo.invalid.
Running it again adds more: numbering continues after what is there.

Refuses to run unless settings.DEMOS_ALLOWED (use a copy of the database).
"""

from __future__ import annotations

import datetime
import math
import random
import secrets
import time
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import Group
from django.db import connection, models, transaction
from django.db.models import Count
from django.utils import timezone
from django.utils.text import slugify

from apps.demos.models import DemoRun
from apps.demos.services import names as N


class DemoError(Exception):
    pass


def assert_allowed():
    if not getattr(settings, 'DEMOS_ALLOWED', False):
        raise DemoError('Demo commands are off. Set DEMOS_ALLOWED=True in .env, and only on a test copy of the database.')


def relation_ready(name: str, privilege: str = 'SELECT') -> bool:
    """The table or view exists and this login has the privilege on it."""
    with connection.cursor() as cur:
        cur.execute('select to_regclass(%s) is not null', [name])
        if not cur.fetchone()[0]:
            return False
        cur.execute('select has_table_privilege(%s, %s)', [name, privilege])
        return cur.fetchone()[0]


def dashboard(name: str) -> str:
    return f'{settings.OPERA_DASHBOARD_SCHEMA}.{name}'


@dataclass
class SeedOptions:
    properties: int = 100
    organizations: int = 0                # 0: one per 50 properties
    clusters: int = 5                     # per organization
    users: int = -1                       # -1: half the number of properties (at least 10)
    templates: list = field(default_factory=list)       # resorts whose mappings are cloned (default: best-mapped)
    data_templates: list = field(default_factory=list)  # resorts whose daily figures are scaled (default: all with data)
    skip_domains: list = field(default_factory=list)    # e.g. ['rate-codes'] for a lighter run
    unmapped: float = 0.05                # share of source codes left unmapped (for the audit pages)
    batch: int = 25                       # properties per bulk insert batch
    seed: int = 7
    metrics: bool = True                  # analytics KPI rows (portal table)
    feed: bool = True                     # dashboard demo feed, when scripts in apps/demos/sql are installed


class Seeder:
    def __init__(self, options: SeedOptions, *, log=print, user=None):
        self.o = options
        self.log = log
        self.user = user
        self.rng = random.Random(options.seed)
        self.timings: dict[str, float] = {}
        self.counts: dict[str, int] = defaultdict(int)
        self.meta: dict[int, dict] = {}      # property id -> brand, city, templates
        self.password = ''

    # ------------------------------------------------------------------ driver
    @contextmanager
    def step(self, name):
        started = time.perf_counter()
        self.log(f'{name} …')
        yield
        seconds = round(time.perf_counter() - started, 2)
        self.timings[name] = seconds
        self.log(f'  {name}: {seconds} s')

    def run(self) -> DemoRun:
        assert_allowed()
        params = asdict(self.o)
        run = DemoRun.objects.create(kind=DemoRun.Kind.SEED, params=params,
                                     created_by=self.user if getattr(self.user, 'pk', None) else None)
        try:
            self.templates = self._mapping_templates()
            with self.step('organizations and clusters'), transaction.atomic():
                orgs, clusters = self.make_organizations()
            with self.step('properties'), transaction.atomic():
                props = self.make_properties(orgs, clusters)
            with self.step('attributes'), transaction.atomic():
                self.make_attributes(props)
            with self.step('mappings'):
                self.clone_mappings(props)
            with self.step('report subscriptions'), transaction.atomic():
                self.subscribe_reports(props)
            with self.step('users and access'), transaction.atomic():
                self.make_users(orgs, clusters, props)
            if self.o.metrics or self.o.feed:
                with self.step('daily figures'):
                    self.daily_figures(props)
            run.status = DemoRun.Status.DONE
            run.message = (f'{len(props)} properties in {len(orgs)} organizations, '
                           f'{self.counts["users"]} users, {self.counts["mapping rows"]} mapping rows')
        except Exception as exc:
            run.status = DemoRun.Status.FAILED
            run.message = f'{exc.__class__.__name__}: {exc}'
            raise
        finally:
            run.counts, run.timings, run.finished_at = dict(self.counts), self.timings, timezone.now()
            run.save()
        return run

    # ------------------------------------------------------------------ helpers
    def _mapping_templates(self):
        from apps.properties.core.models import Property
        from apps.settings.mappings.services.registry import DOMAINS

        if self.o.templates:
            found = list(Property.objects.filter(resort__in=[t.upper() for t in self.o.templates]))
            missing = {t.upper() for t in self.o.templates} - {p.resort for p in found}
            if missing:
                raise DemoError(f'Template resort(s) not found: {", ".join(sorted(missing))}.')
            return found
        # the three real properties with the most mapping rows
        real = Property.objects.exclude(resort__startswith=N.RESORT_PREFIX).exclude(organization__code__startswith=N.ORG_PREFIX)
        sizes = defaultdict(int)
        for d in DOMAINS:
            if d.detail_model is not None:
                for pid, n in d.detail_model.objects.filter(property__in=real).values_list('property').annotate(n=Count('id')):
                    sizes[pid] += n
        best = sorted(sizes, key=lambda pid: -sizes[pid])[:3]
        if not best:
            raise DemoError('No real property has mappings to clone: map one first, or pass --template.')
        return list(Property.objects.filter(pk__in=best))

    def _next(self, values, prefix):
        nums = [int(v[len(prefix):]) for v in values if v[len(prefix):].isdigit()]
        return (max(nums) if nums else 0) + 1

    # ------------------------------------------------------------------ organizations
    def make_organizations(self):
        from apps.properties.core.models import Cluster, Organization

        n_props = self.o.properties
        n_orgs = self.o.organizations or max(1, math.ceil(n_props / 50))
        start = self._next(Organization.objects.filter(code__startswith=N.ORG_PREFIX).values_list('code', flat=True), N.ORG_PREFIX)
        orgs, clusters = [], {}
        for i in range(start, start + n_orgs):
            label = N.ORG_NAMES[(i - 1) % len(N.ORG_NAMES)]
            city = N.CITIES[(i - 1) % len(N.CITIES)]
            # one at a time: the post_save signal gives each one the standard attributes
            org = Organization.objects.create(
                code=f'{N.ORG_PREFIX}{i:03d}', name=f'{label} Hospitality {i:03d} (demo)',
                business_type=Organization.BusinessType.HOTEL_GROUP, headquarters_city=city[0],
                headquarters_country=city[1], address='Demo data (apps/demos): removed by demo_purge.')
            orgs.append(org)
            # clusters: areas of two or three cities
            places = [(c, a) for c in self.rng.sample(N.CITIES, k=min(3, len(N.CITIES))) for a in c[6]]
            self.rng.shuffle(places)
            rows = [Cluster(organization=org, code=f'C{j:02d}', name=f'{city_[0]} {area}', is_active=True)
                    for j, (city_, area) in enumerate(places[:self.o.clusters], start=1)]
            clusters[org.pk] = list(zip(Cluster.objects.bulk_create(rows), places[:self.o.clusters]))
            self.counts['clusters'] += len(rows)
        self.counts['organizations'] += len(orgs)
        return orgs, clusters

    # ------------------------------------------------------------------ properties
    def make_properties(self, orgs, clusters):
        from apps.properties.core.models import Property

        existing = Property.objects.filter(resort__startswith=N.RESORT_PREFIX).values_list('resort', flat=True)
        start = self._next(existing, N.RESORT_PREFIX)
        width = max(4, len(str(start + self.o.properties)))
        used_names = defaultdict(set)
        rows, meta = [], []
        for n in range(self.o.properties):
            num = start + n
            org = orgs[n % len(orgs)]
            cluster, (city, area) = self.rng.choice(clusters[org.pk]) if clusters[org.pk] else (None, (self.rng.choice(N.CITIES), ''))
            group, subs = self.rng.choice(N.BRANDS)
            sub = self.rng.choice(subs)
            name = f'{sub} {city[0]} {area}'.strip()
            k = 2
            while name in used_names[org.pk]:
                name, k = f'{sub} {city[0]} {area} {k}'.strip(), k + 1
            used_names[org.pk].add(name)
            resort = f'{N.RESORT_PREFIX}{num:0{width}d}'
            rows.append(Property(
                organization=org, cluster=cluster, name=name, slug=slugify(f'{org.code}-{resort}-{name}')[:140],
                code=resort, resort=resort, city=city[0], country=city[1], currency=city[2], timezone=city[3],
                property_type=self.rng.choices(['hotel', 'resort', 'apartment'], [80, 10, 10])[0],
                total_rooms=int(self.rng.triangular(60, 650, 220)), is_active=True,
            ))
            meta.append({'brand': group, 'sub': sub, 'city': city, 'area': area, 'n': n})
        props = Property.objects.bulk_create(rows, batch_size=1000)
        for p, m in zip(props, meta):
            m['template'] = self.templates[m['n'] % len(self.templates)].pk
            self.meta[p.pk] = m
        self.counts['properties'] += len(props)
        return props

    # ------------------------------------------------------------------ attributes
    def make_attributes(self, props):
        from apps.properties.core.models import PropertyAttribute, PropertyAttributeValue

        attrs = defaultdict(dict)
        for a in PropertyAttribute.objects.filter(organization_id__in={p.organization_id for p in props}, is_active=True):
            attrs[a.organization_id][a.key] = a
        r = self.rng
        values = []
        for i, p in enumerate(props, start=1):
            m = self.meta[p.pk]
            lat, lon = m['city'][4], m['city'][5]
            v = {
                'full_name': f'{p.name}, {m["city"][0]}',
                'brand': m['brand'],
                'managed': r.choice(['true', 'true', 'false']),
                'is_open': 'true' if r.random() < 0.95 else 'false',
                'open_date': (datetime.date(1995, 1, 1) + datetime.timedelta(days=r.randint(0, 11300))).isoformat(),
                'is_comp': r.choice(['true', 'false']),
                'latitude': f'{lat + r.uniform(-0.08, 0.08):.6f}',
                'longitude': f'{lon + r.uniform(-0.08, 0.08):.6f}',
                'booking_id': str(r.randint(100000, 9999999)),
                'expedia_id': str(r.randint(1000000, 99999999)),
                'tripadvisor_id': f'd{r.randint(100000, 29999999)}',
                'str_id': str(r.randint(10000, 999999)),
                'sunsystem_id': f'FIN{r.randint(1000, 9999)}',
                'sort_order': str(i),
            }
            for key, value in v.items():
                a = attrs[p.organization_id].get(key)
                if a is not None:
                    values.append(PropertyAttributeValue(property_id=p.pk, attribute_id=a.pk, value=value))
        PropertyAttributeValue.objects.bulk_create(values, batch_size=5000)
        self.counts['attribute values'] += len(values)

    # ------------------------------------------------------------------ mappings
    def _levels(self):
        from apps.settings.mappings.services.registry import DOMAINS

        domains = [d for d in DOMAINS if d.key not in set(self.o.skip_domains)]
        domains.sort(key=lambda d: d.key == 'rate-codes')   # rate codes link to segment and origin codes: last
        out = []
        for d in domains:
            for attr in ('group_model', 'category_model', 'mapping_model', 'detail_model'):
                model = getattr(d, attr)
                if model is not None:
                    out.append((d.key, model))
        return out

    def _snapshot(self, model, template):
        """A template property's rows of one model: plain values, with links to other mapping rows as codes."""
        from apps.settings.mappings.models.base import PropertyScopedModel

        skip = {'id', 'property', 'created_at', 'updated_at', 'created_by', 'updated_by'}
        fields = [f for f in model._meta.concrete_fields if f.name not in skip]
        scoped = [(f.attname, f.related_model) for f in fields
                  if f.is_relation and isinstance(f.related_model, type) and issubclass(f.related_model, PropertyScopedModel)]
        rows = list(model.objects.filter(property=template).values(*[f.attname for f in fields]))
        for attname, rel in scoped:
            codes = dict(rel.objects.filter(property=template).values_list('id', 'code'))
            for row in rows:
                row[attname] = codes.get(row[attname])
        names = {f.attname for f in fields}
        return {'rows': rows, 'scoped': scoped, 'unmap': 'mapping_id' in names and any(a == 'mapping_id' for a, _ in scoped)
                and model.__name__.endswith('Detail'), 'review': 'is_review_required' in names}

    def clone_mappings(self, props):
        """
        Copy each template's mapping rows to its demo properties with PostgreSQL COPY (about 20 times
        faster than bulk_create). Ids are taken from the table's sequence first, so links between
        levels (category -> group, code -> standard code, rate code -> market code) are set without
        reading anything back.
        """
        from psycopg.types.json import Jsonb

        levels = self._levels()
        templates = {t.pk: t for t in self.templates}
        snaps = {(model, tid): self._snapshot(model, t) for _, model in levels for tid, t in templates.items()}
        r = self.rng
        now = timezone.now()
        q = connection.ops.quote_name
        layout = {}
        for _, model in levels:
            fields = list(model._meta.concrete_fields)
            layout[model] = (fields, ', '.join(q(f.column) for f in fields),
                             {f.attname for f in fields if isinstance(f, models.JSONField)})
        for start in range(0, len(props), self.o.batch):
            batch = props[start:start + self.o.batch]
            ids = defaultdict(dict)    # (model, property id) -> {code: id}
            with transaction.atomic(), connection.cursor() as cur:
                for key, model in levels:
                    fields, columns, json_cols = layout[model]
                    rows = []
                    for p in batch:
                        snap = snaps[(model, self.meta[p.pk]['template'])]
                        for row in snap['rows']:
                            vals = dict(row)
                            for attname, rel in snap['scoped']:
                                code = vals[attname]
                                vals[attname] = ids[(rel, p.pk)].get(code) if code is not None else None
                            if snap['unmap'] and vals.get('mapping_id') and r.random() < self.o.unmapped:
                                vals['mapping_id'] = None
                                if snap['review']:
                                    vals['is_review_required'] = True
                            vals.update(property_id=p.pk, created_at=now, updated_at=now, created_by_id=None, updated_by_id=None)
                            rows.append(vals)
                    if not rows:
                        continue
                    table = model._meta.db_table
                    cur.execute("select nextval(pg_get_serial_sequence(%s, 'id')) from generate_series(1, %s)", [table, len(rows)])
                    for vals, (new_id,) in zip(rows, cur.fetchall()):
                        vals['id'] = new_id
                        ids[(model, vals['property_id'])][vals['code']] = new_id
                    with cur.cursor.copy(f'COPY {q(table)} ({columns}) FROM STDIN') as copy:
                        for vals in rows:
                            copy.write_row([Jsonb(vals[f.attname]) if f.attname in json_cols and vals[f.attname] is not None
                                            else vals[f.attname] for f in fields])
                    self.counts['mapping rows'] += len(rows)
                    self.counts[f'mapping rows: {key}'] += len(rows)
            done = min(start + self.o.batch, len(props))
            self.log(f'    mappings: {done} of {len(props)} properties, {self.counts["mapping rows"]:,} rows')

    # ------------------------------------------------------------------ reports
    def subscribe_reports(self, props):
        from apps.powerbi.embedded.models import PropertyReportGroupSubscription, ReportGroup

        groups = list(ReportGroup.objects.filter(is_active=True).values_list('pk', flat=True))
        rows = [PropertyReportGroupSubscription(property_id=p.pk, report_group_id=g, is_active=True)
                for p in props for g in groups if self.rng.random() < 0.8]
        PropertyReportGroupSubscription.objects.bulk_create(rows, batch_size=5000, ignore_conflicts=True)
        self.counts['report subscriptions'] += len(rows)

    # ------------------------------------------------------------------ users
    def make_users(self, orgs, clusters, props):
        from apps.properties.core.models import Portfolio
        from apps.usermanagement.profiles.models import Profile
        from apps.usermanagement.roles.services import ROLE_NAMES, seed_default_groups
        from apps.usermanagement.users.models import UserClusterAccess, UserOrganizationAccess, UserPropertyAccess

        User = get_user_model()
        if Group.objects.filter(name__in=ROLE_NAMES).count() < len(ROLE_NAMES):
            seed_default_groups()
        groups = {g.name: g.pk for g in Group.objects.filter(name__in=ROLE_NAMES)}
        total = self.o.users if self.o.users >= 0 else max(10, self.o.properties // 2)
        self.password = getattr(settings, 'DEMOS_PASSWORD', '') or secrets.token_urlsafe(12)
        hashed = make_password(self.password)   # hashed once: hashing per user would take minutes

        plan = []          # (role, organization)
        for org in orgs:
            plan += [('Owner', org), ('Admin', org), ('Admin', org)]
        plan = plan[:total]
        rest = total - len(plan)
        for i in range(rest):
            role = self.rng.choices(['Manager', 'Operator', 'Viewer'], [20, 30, 50])[0]
            plan.append((role, orgs[i % len(orgs)]))

        existing = User.objects.filter(email__endswith=f'@{N.EMAIL_DOMAIN}').values_list('username', flat=True)
        start = self._next([u.rsplit('.', 1)[-1] for u in existing if '.' in u], '')
        users = []
        for k, (role, org) in enumerate(plan):
            num = start + k
            first, last = self.rng.choice(N.FIRST_NAMES), self.rng.choice(N.LAST_NAMES)
            users.append(User(
                email=f'{role.lower()}.{num:05d}@{N.EMAIL_DOMAIN}', username=f'demo.{role.lower()}.{num:05d}',
                first_name=first, last_name=last, display_name=f'{first} {last}',
                job_title=self.rng.choice(N.JOB_TITLES[role]), password=hashed, is_active=True,
            ))
        users = User.objects.bulk_create(users, batch_size=2000)
        Profile.objects.bulk_create([Profile(user_id=u.pk) for u in users], batch_size=2000, ignore_conflicts=True)
        through = User.groups.through
        through.objects.bulk_create([through(user_id=u.pk, group_id=groups[role]) for u, (role, _) in zip(users, plan)],
                                    batch_size=5000)

        by_org = defaultdict(list)
        for p in props:
            by_org[p.organization_id].append(p)
        org_acc, cl_acc, prop_acc, portfolios, members = [], [], [], [], []
        for u, (role, org) in zip(users, plan):
            mine = by_org[org.pk]
            if role in ('Owner', 'Admin'):
                org_acc.append(UserOrganizationAccess(user_id=u.pk, organization_id=org.pk, is_active=True))
            elif role == 'Manager':
                picked = self.rng.sample(clusters[org.pk], k=min(len(clusters[org.pk]), self.rng.randint(1, 2)))
                for cluster, _ in picked:
                    cl_acc.append(UserClusterAccess(user_id=u.pk, cluster_id=cluster.pk, is_active=True))
                in_clusters = [p for p in mine if p.cluster_id in {c.pk for c, _ in picked}]
                if in_clusters:
                    portfolios.append((Portfolio(organization_id=org.pk, owner_id=u.pk, name=f"{u.first_name}'s hotels",
                                                 is_shared=True), self.rng.sample(in_clusters, k=min(15, len(in_clusters)))))
            else:
                k = self.rng.randint(1, 5) if role == 'Operator' else self.rng.choice([1, 1, 1, 2, 3])
                for p in self.rng.sample(mine, k=min(k, len(mine))):
                    prop_acc.append(UserPropertyAccess(user_id=u.pk, property_id=p.pk, is_active=True))
        UserOrganizationAccess.objects.bulk_create(org_acc, batch_size=5000)
        UserClusterAccess.objects.bulk_create(cl_acc, batch_size=5000)
        UserPropertyAccess.objects.bulk_create(prop_acc, batch_size=5000, ignore_conflicts=True)
        made = Portfolio.objects.bulk_create([p for p, _ in portfolios])
        link = Portfolio.properties.through
        link.objects.bulk_create([link(portfolio_id=pf.pk, property_id=p.pk) for pf, (_, ps) in zip(made, portfolios) for p in ps],
                                 batch_size=5000)
        self.counts['users'] += len(users)
        for role in ROLE_NAMES:
            self.counts[f'users: {role}'] += sum(1 for r, _ in plan if r == role)
        self.counts['access rows'] += len(org_acc) + len(cl_acc) + len(prop_acc)
        self.counts['portfolios'] += len(made)

    # ------------------------------------------------------------------ daily figures
    def daily_figures(self, props):
        from apps.analytics.kpi.models import PropertyDailyMetric

        if not relation_ready(dashboard('property_daily')):
            self.log('  no dashboard.property_daily to copy daily figures from: skipped')
            return
        with connection.cursor() as cur:
            cur.execute(f'select upper(resort), total_rooms, data_as_of from {dashboard("property_status")} where total_rooms > 0')
            status = {r: (rooms, as_of) for r, rooms, as_of in cur.fetchall() if not r.startswith(N.RESORT_PREFIX)}
        wanted = [t.upper() for t in self.o.data_templates] or sorted(status)
        sources = [t for t in wanted if t in status]
        if not sources:
            self.log('  no real property with daily figures: skipped')
            return
        groups = defaultdict(list)          # source resort -> demo properties
        for i, p in enumerate(props):
            groups[sources[i % len(sources)]].append(p)

        kpi = PropertyDailyMetric._meta.db_table
        feed = self.o.feed and relation_ready(dashboard('demo_daily'), 'INSERT') and relation_ready(dashboard('demo_status'), 'INSERT')
        if self.o.feed and not feed:
            self.log('  dashboard demo feed not installed (apps/demos/sql/demo_feed.sql, as postgres): Dashboard figures skipped')
        for src, members in groups.items():
            rooms, as_of = status[src]
            pids = [p.pk for p in members]
            resorts = [p.resort for p in members]
            factors = [round(p.total_rooms / rooms, 4) for p in members]
            capacity = [p.total_rooms for p in members]
            source_rows = f'''
                select d.pid, d.resort, p.stay_date, d.rooms,
                       least(d.rooms, round(p.room_nights * d.factor * (0.85 + random() * 0.3)))::int as nights,
                       case when p.room_nights > 0 then p.room_revenue / p.room_nights * (0.9 + random() * 0.2)::numeric else 0 end as adr,
                       case when p.room_revenue > 0 then p.total_revenue / p.room_revenue else 1 end as extra,
                       p.room_revenue * d.factor as base_revenue
                  from {dashboard("property_daily")} p
                  join unnest(%s::bigint[], %s::text[], %s::numeric[], %s::int[]) as d(pid, resort, factor, rooms) on true
                 where upper(p.resort) = %s'''
            params = [pids, resorts, factors, capacity, src]
            with transaction.atomic(), connection.cursor() as cur:
                if self.o.metrics:
                    cur.execute(f'''
                        insert into {kpi} (created_at, updated_at, property_id, metric_date, available_rooms, rooms_sold,
                                           room_revenue, total_revenue, revenue_goal, occupancy_goal)
                        select now(), now(), x.pid, x.stay_date, x.rooms, x.nights, round(x.adr * x.nights, 2),
                               round(x.adr * x.nights * x.extra, 2), round(x.base_revenue * 1.05, 2), 80
                          from ({source_rows}) x
                        on conflict (property_id, metric_date) do nothing''', params)
                    self.counts['KPI rows'] += cur.rowcount
                if feed:
                    cur.execute(f'''
                        insert into {dashboard("demo_daily")} (resort, stay_date, capacity, room_nights, room_revenue, total_revenue)
                        select x.resort, x.stay_date, x.rooms, x.nights, round(x.adr * x.nights, 2), round(x.adr * x.nights * x.extra, 2)
                          from ({source_rows}) x
                        on conflict (resort, stay_date) do nothing''', params)
                    self.counts['dashboard rows'] += cur.rowcount
                    cur.execute(f'''
                        insert into {dashboard("demo_status")} (resort, total_rooms, data_as_of, loaded_at)
                        select r, c, %s, now() from unnest(%s::text[], %s::int[]) as t(r, c)
                        on conflict (resort) do update set total_rooms = excluded.total_rooms,
                               data_as_of = excluded.data_as_of, loaded_at = excluded.loaded_at''', [as_of, resorts, capacity])
            self.log(f'    daily figures: {len(members)} properties like {src}')
