# apps.demos: demo data at scale and load tests

This app answers one question: **how fast is the portal with 1,000 properties or more?** It generates organizations, clusters, properties, attribute values, code mappings, report subscriptions, users with roles and access, and daily figures. Then it times the main pages as different users. Afterwards it removes all of it again.

Every value is cloned from the real properties, not invented. Mappings are copied from the best-mapped real properties. Daily figures are the real properties' figures scaled to each demo property's size. Pages therefore show realistic volumes, mixes and mapping gaps.

## Safety

- The commands refuse to run unless `DEMOS_ALLOWED=True` is set in `.env`. Set it **only on a copy of the database** (see below), never on the live `opera` database.
- Everything the app creates is tagged so it can be found and removed:

  | What | Tag |
  |---|---|
  | Organizations | code `ZDEMO-…` |
  | Properties | resort `ZD0001`, `ZD0002`, … |
  | Users | e-mail `role.nnnnn@demo.invalid` (`.invalid` never delivers mail) |

  `demo_purge` deletes exactly these and everything hanging off them. Real rows are never changed.
- Demo users share one password: `DEMOS_PASSWORD` from `.env`, or a random one that `demo_seed` prints.
- Each run is recorded in the table `demo_runs` (the *Demo runs* page in the admin) with its options, counts, timings per step and results.

## Recommended workflow

**1. Make a copy of the database (as postgres).** Close every connection to `opera` first (stop the portal and the loader):

```powershell
createdb -U postgres -T opera opera_perf
```

The copy keeps the schemas, views, data and grants, so `portal_app` can use it at once. If `opera` is busy, use `pg_dump -U postgres -Fc opera > opera.dump`, then `createdb -U postgres opera_perf` and `pg_restore -U postgres -d opera_perf opera.dump`.

**2. Point the portal at the copy.** In `.env`:

```
DB_NAME=opera_perf
DEMOS_ALLOWED=True
# DEMOS_PASSWORD=...        optional, otherwise a random one is printed
```

**3. Optional: Dashboard figures (as postgres).** The Dashboard reads the views `dashboard.property_daily` and `dashboard.property_status`, which sit on the loader's tables and which the portal may not write. This script adds two tables the portal may write (`dashboard.demo_daily`, `dashboard.demo_status`) and makes the views return their rows as well:

```powershell
psql -U postgres -d opera_perf -f apps/demos/sql/demo_feed.sql
```

Without it, demo properties still get Analytics KPI rows (`analytics_property_daily_metrics`), but the Dashboard shows them empty. Re-running `scripts/dashboard_views.sql` switches the demo rows off again. `apps/demos/sql/demo_feed_remove.sql` removes the feed completely.

**4. Seed, measure, remove.**

```powershell
python manage.py demo_seed --properties 1000 --users 600      # about 20-25 minutes, see timings below
python manage.py demo_benchmark                                # time 16 pages for 4 kinds of user
python manage.py demo_status                                   # what exists, last runs
python manage.py demo_purge --yes                              # remove everything demo
```

Afterwards set `DB_NAME` back to `opera` and `DEMOS_ALLOWED=False` (or remove it). You can also simply drop the copy (`dropdb -U postgres opera_perf`).

## demo_seed

| Option | Default | Meaning |
|---|---|---|
| `--properties N` | 100 | Properties to add. Running again adds more (numbering continues). |
| `--organizations N` | one per 50 properties | Organizations to spread them over |
| `--clusters N` | 5 | Clusters per organization |
| `--users N` | half the properties, at least 10 | Users to create (mix of roles, below) |
| `--template RESORT` | the 3 best-mapped properties | Property to clone mappings from (repeatable) |
| `--data-template RESORT` | every property with data | Property whose daily figures are scaled (repeatable) |
| `--skip-domain KEY` | none | Mapping domain to leave out, e.g. `rate-codes` (repeatable). Rate codes are about three quarters of all mapping rows. |
| `--unmapped 0.05` | 5% | Extra share of source codes left unmapped, so the mapping audit and auto-mapping have work |
| `--batch N` | 25 | Properties per insert batch (memory vs. speed) |
| `--seed N` | 7 | Random seed: the same seed gives the same data |
| `--no-metrics`, `--no-feed` | | Skip the KPI rows or the Dashboard feed rows |

What it creates, in order (each step is timed):

| Step | What happens |
|---|---|
| Organizations and clusters | `ZDEMO-…` organizations named after hotel groups. They get the standard attributes from the Standard organization through the normal signal. |
| Properties | Cities, brands, room counts (60–650, mostly around 220), currencies and open dates. Each property is assigned one mapping template and one data template. |
| Attributes | Values for every attribute of the organization (full name, brand, IDs, latitude/longitude, …) |
| Mappings | Every mapping domain of the template is copied with PostgreSQL `COPY`: groups, categories, standard codes and source codes, with links remapped to the property's own rows. Rate codes are copied last and point at the property's own segment and origin codes. Then `--unmapped` of the source codes are cut loose. |
| Report subscriptions | Each property subscribes to the report groups of its template |
| Users and access | 1 Owner and 2 Admins per organization (they see the whole organization); the rest are Managers (1–2 clusters plus a shared portfolio of up to 15 of their properties), Operators (1–5 properties) and Viewers (1–3 properties). Each user has a profile and a job title. |
| Daily figures | The data template's days (last year to next year) multiplied by the room factor (demo rooms ÷ template rooms), room nights with ±15% and rates with ±10% noise. Room nights never exceed capacity. |

## demo_benchmark

It signs in as these users, through the Django test client:

- the site owner;
- a demo Owner, who sees a whole organization;
- a demo Manager, who sees a cluster or portfolio;
- a demo Viewer, who sees a few properties.

Each user's scope is set to *All properties*. Then it opens 16 pages: the Dashboard (default period and this year), property profiles, portfolios, mappings overview, mapping audit, segmentation, unmapped rate and company codes, reports, budget, users, data management, the executive analytics page and two API calls. For each page and user it records:

- **cold**: the first load, with empty caches;
- **warm**: the median of `--repeat` further loads;
- the number of SQL queries;
- the page size.

Pages are flagged **SLOW** above 1 s, **QUERIES** above 100 queries, and **ERROR** for any status other than 200. It also lists the 15 biggest tables. Use `--page Dashboard` to time just one page, and `--json` for the raw results.

A warm time that grows with the number of properties, or a query count that does, points to a page that loads per property (an N+1 query) instead of in one query. Compare a run at 100 properties with one at 1,000.

## demo_purge

`demo_purge --yes` deletes the demo users, then the demo properties in batches of `--batch` (default 50), then the demo organizations.

- **Links.** It follows every foreign key: cascades, `SET NULL` links and many-to-many link tables.
- **Feed tables.** It also empties the demo feed tables and the KPI rows of demo resorts.
- **Transactions.** Each batch is its own transaction, so a stopped purge can simply be run again.
- **Without `--yes`.** It only shows what it would delete.

## Measured timings

The test ran on the development machine against a copy of the live data, rolled back at the end.

**30 properties, 40 users: seeded in 41.8 s.**

| Step | Time | Volume |
|---|---|---|
| Mappings | 18.3 s | 221,260 rows (about 12,000 rows/s with `COPY`; `bulk_create` took 34 s) |
| Daily figures | 21.9 s | 28,480 KPI rows and 28,480 Dashboard feed rows |
| Everything else | under 2 s | |

Profiling shows the mapping step spends about 60% of its time waiting on PostgreSQL, so a faster server speeds it up directly.

**Purge:** 18.5 s.

**Benchmark:** every page returned 200 for all four kinds of user.

**Projected for 1,000 properties:**

| Part | Estimate |
|---|---|
| Mapping rows | about 7.4 million, roughly 10 minutes |
| Daily figures | roughly 12 minutes |
| Purge | about 9 minutes |
| With `--skip-domain rate-codes` | about 1.7 million mapping rows, mappings in about 3 minutes |

## Files

| File | What it is |
|---|---|
| `services/seed.py` | `SeedOptions`, `Seeder` (the steps above) |
| `services/purge.py` | Inventory of demo data, generic foreign-key-following delete |
| `services/benchmark.py` | Pages, users, timings and flags; table sizes |
| `services/names.py` | Tags (`ZDEMO-`, `ZD`, `demo.invalid`) and name lists |
| `models.py` | `DemoRun` (table `demo_runs`) |
| `management/commands/` | `demo_seed`, `demo_benchmark`, `demo_purge`, `demo_status` |
| `sql/demo_feed.sql`, `sql/demo_feed_remove.sql` | Dashboard feed on, off (run as postgres) |
