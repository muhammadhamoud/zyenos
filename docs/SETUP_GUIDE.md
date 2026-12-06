# Setup guide: the Zyenos portal from scratch

This guide takes you from an empty machine to a working portal with properties, standard mappings, data on the Dashboard and Power BI reports. Then it shows how to add new reports and analysis pages. Follow the steps in order. Every command is safe to run again; nothing here deletes data.

The [README](../README.md) is the full reference: access rules, mapping domains, budget, changelog. This guide is the path through it.

**Contents**

1. [How the pieces fit](#1-how-the-pieces-fit)
2. [Before you start](#2-before-you-start)
3. [Install the code](#3-install-the-code)
4. [Prepare the database (as postgres)](#4-prepare-the-database-as-postgres)
5. [Settings: the .env file](#5-settings-the-env-file)
6. [Run the setup command](#6-run-the-setup-command)
7. [The Standard organization: your library of standards](#7-the-standard-organization-your-library-of-standards)
8. [Organizations and properties](#8-organizations-and-properties)
9. [The data feed](#9-the-data-feed)
10. [Users and roles](#10-users-and-roles)
11. [Power BI reports](#11-power-bi-reports)
12. [Adding a new analysis page](#12-adding-a-new-analysis-page)
13. [Daily and weekly routine](#13-daily-and-weekly-routine)
14. [Command reference](#14-command-reference)
15. [Troubleshooting](#15-troubleshooting)
16. [Load testing with demo data](#16-load-testing-with-demo-data)

---

## 1. How the pieces fit

```
Opera PMS ──XML──> SFTP ──> ROI loader (process_xml.py) ──> PostgreSQL "opera"   (the portal's own tables: database "portal")
                                                              ├─ config, reservation, … (loader schemas, read-only for the portal)
                                                              ├─ dashboard   (views from scripts/dashboard_views.sql)
                                                              └─ portal      (Django: users, properties, mappings, budgets, reports)
                                                                    │
                                     Django portal (this project) ──┘──> Dashboard, Mappings, Budget, Power BI embeds
```

| Piece | What it does | Where |
|---|---|---|
| ROI loader | Loads the daily Opera extracts into the `opera` database | `roi_project/process_xml.py` (its own README) |
| Portal | Properties, users, mappings, budgets, dashboards, report access | this folder, `dajngo/bi` |
| Schema `portal` | Everything the portal owns | created by `scripts/db_roles.sql`, filled by `migrate` |
| Schema `dashboard` | Small views the Dashboard page reads, the budget and forecast tables, and the system forecast view | `scripts/dashboard_views.sql` |
| Standard organization | One master property holding the standard mappings every new property copies | `python manage.py setup_standard` |

**Words used below**

- **Resort code**: the code Opera uses for a property (for example `DXBJV`). It links a portal property to its Opera data.
- **Source code**: a code as Opera sends it: market code, room category, package, channel, country, membership level, profile id.
- **Standard code**: your own code a source code is mapped to. It sits in a hierarchy of *group > category > standard code*, one hierarchy per **domain** (Segmentation, Room Type, Package, Origin, Booking Source, Guest Country, Loyalty, Travel Agent, Source, Company, Competitor, Day of Week). Event, Revenue Type and Transaction Code have two levels only: *category > standard code*.
- **Site owner**: a Django superuser. Sees and manages everything.

## 2. Before you start

| You need | Version | Check |
|---|---|---|
| Python | 3.12 (3.10+ works) | `python --version` |
| PostgreSQL | 15 or newer, with database `opera` | `psql --version` |
| Node.js | 18+, only to rebuild the Tailwind CSS | `node --version` |
| A postgres superuser login | to run the SQL scripts once | |
| Opera data (optional at first) | the ROI loader has loaded at least one property | `select resort from config.property_def` |

You can set up the portal before any Opera data exists: properties can be created by hand, and the Dashboard stays empty until data arrives.

## 3. Install the code

From `dajngo/bi`:

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
npm install                 # only if you will change the CSS (see README, Tailwind workflow)
```

On Linux or macOS, activate with `source .venv/bin/activate`.

## 4. Prepare the database (as postgres)

The portal has its own database (`portal`) and reads the hotel data from the loader's (`opera`); see README,
*Database configuration*. These scripts need the postgres login, so run them yourself, in pgAdmin, DBeaver, VS Code
or psql, connected to the database named in the table. The portal never runs them, and it never needs the postgres password.

| Order | Script | Database | What it does | When |
|---|---|---|---|---|
| 1 | `scripts/db_roles.sql` | `opera` | Creates the login role `portal_app` and read-only access to the loader schemas. Edit the values at the top first. | Once, before the first `migrate` |
| 2 | `scripts/dashboard_views.sql` | `opera` | Creates schema `dashboard` with the views the Dashboard reads, and the tables the portal loads (budget, forecast, system forecast) | Once, and again after an update to the script |
| 3 | `scripts/grant_etl_read.sql` | `opera` | Lets the portal read the loader's load log (shown on Data Management) | Once, optional |
| 4 | `scripts/portal_database.sql` | any (e.g. `postgres`) | Creates database `portal`, owned by `portal_app` | Once |
| 5 | `scripts/app_schemas.sql` | `portal` | Creates schemas `portal`, `settings`, `powerbi`, `dataops` and `planning` for the portal's tables. `migrate` puts each app's tables in its schema (check with `python manage.py app_schemas`). | Once |
| 6 | `scripts/performance.sql` | `portal` | Search and unmapped indexes, fresh statistics; recommended memory settings in its comments | Once the portal holds many properties (hundreds), and again after big loads |

Set the `portal_app` password yourself in psql (`\password portal_app`) and put it in `.env`. Never paste it into a chat or a ticket.

## 5. Settings: the .env file

```powershell
copy .env.example .env
```

Fill in at least these:

| Setting | Value |
|---|---|
| `DJANGO_SECRET_KEY` | A long random string. Generate one: `python -c "import secrets; print(secrets.token_urlsafe(50))"` |
| `DJANGO_DEBUG` | `True` on your machine, `False` on a server |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | The portal database: `portal`, `portal_app`, its password, `localhost`, `5432` |
| `OPERA_DB_NAME` | The hotel data database: `opera`. `OPERA_DB_HOST`, `OPERA_DB_USER`, `OPERA_DB_PASSWORD` only when it is on another server or login |
| `DB_SCHEMA` | `portal` |
| `OPERA_CONFIG_SCHEMA`, `OPERA_DASHBOARD_SCHEMA` | `config`, `dashboard` (the defaults) |
| `POWERBI_*` | Later, for embedded reports (section 11) |
| `EMAIL_*` | Later, for real e-mail. The default prints e-mails to the console. |

Optional: `SETUP_WORKBOOK_PASSWORD` protects the sheets of the Excel setup template. `STANDARD_ORGANIZATION_CODE` and `STANDARD_PROPERTY_CODE` rename the Standard organization (both default to `STANDARD`).

## 6. Run the setup command

One command does everything that can run unattended. It reports what it did and what is left:

```powershell
python manage.py setup_portal --check        # what is done, what is left; changes nothing
python manage.py setup_portal                # do it
```

The steps, in order:

| # | Step | What happens | If it says *todo* |
|---|---|---|---|
| 1 | `database` | Connects, shows the login, database and schema | Run `scripts/db_roles.sql` (section 4) |
| 2 | `migrate` | Creates or updates the Django tables in `portal` | |
| 3 | `cache` | Creates the cache table (login lock-out counters) | |
| 4 | `roles` | Creates the role groups (Admin, Owner, …) and the default job titles | |
| 5 | `admin` | Checks there is a site owner | `python manage.py createsuperuser` |
| 6 | `standard` | Creates the **Standard organization** with every built-in standard (section 7) | |
| 7 | `properties` | Counts organizations and properties | Section 8 |
| 8 | `opera` | Syncs the source codes of every property from the Opera data, and maps new codes like the other properties | Load Opera files with the ROI loader first |
| 9 | `dashboard` | Checks the `dashboard` views are readable | Run `scripts/dashboard_views.sql` |
| 10 | `reports` | Checks the Power BI catalog and settings | Section 11 |

Useful options:

```powershell
python manage.py setup_portal --list                                 # the steps
python manage.py setup_portal --only standard,opera                  # some steps only
python manage.py setup_portal --standard-from DXBJV                  # Standard built from a real, well-mapped property
python manage.py setup_portal --properties-csv ..\..\data\properties.csv --organization HAMOUD
$env:DJANGO_SUPERUSER_PASSWORD = "…"; python manage.py setup_portal --admin-email you@example.com
```

The password for `--admin-email` is read only from the `DJANGO_SUPERUSER_PASSWORD` environment variable, so it never appears in the command history. Or skip it and run `python manage.py createsuperuser`, which asks for it.

Then start the server and sign in:

```powershell
python manage.py runserver
```

Open `http://127.0.0.1:8000/accounts/login/`. You land on the Dashboard.

## 7. The Standard organization: your library of standards

Every property has its own mapping hierarchy, so a new property would start with nothing. The **Standard organization** (code `STANDARD`) solves that. It has one master property, also `STANDARD`, that holds the hierarchy of every domain. For the domains whose codes mean the same at every hotel (market, room, package, origin, channel, country and loyalty codes), it also holds the usual source code → standard code mappings. It has no users and no Opera data. Only the site owner sees it.

**Build it**

```powershell
python manage.py setup_standard                          # dry run: shows what it would add
python manage.py setup_standard --commit                 # built-in defaults (the data files in apps/settings/mappings/data/)
python manage.py setup_standard --from DXBJV --commit    # the hierarchy and code mappings of your best-mapped property
python manage.py setup_standard --from DXBJV --from DXBMA --commit   # first wins; mappings from both
```

The result, per domain:

```
Segmentation: +7 groups, +15 categories, +77 standard codes, +56 source codes (from DXBJV)
…
Source: +6 groups, +12 categories, +26 standard codes (from built-in defaults)
```

Travel Agent and Source share one built-in hierarchy (`apps/settings/mappings/data/source.py`: tour operators, DMCs, wholesalers, bed banks, OTAs, TMCs, MICE, specialized, internal). Running it again only adds what is missing. A domain that already has standard codes keeps them, and nothing is overwritten or deleted. Company, travel agent and source profile ids and competitor hotels are specific to each property, so they are never copied into the Standard, only their groups and categories.

**Edit it**

Choose **Standard** in the property switcher in the header, then open *Settings > Mappings*. You edit the Standard like any other property: add groups, categories and standard codes, map codes, use bulk mapping. You can also generate a *Load from Excel* template for the `STANDARD` property, edit it in Excel and load it back (section 8).

**How properties use it**

| When | What the property gets |
|---|---|
| New property, *Standard organization* chosen | The Standard's hierarchy (built-in defaults for a domain the Standard lacks); codes mapped like the organization's other properties and the Standard map them |
| New property, *Organization standard* (the default) | The organization's own standard property, or its best-mapped property. **When the organization has none** (a new client), the Standard's hierarchy |
| Any property, unmapped codes | Mapped by majority vote of the organization's properties; the Standard votes last, so a new organization's codes are mapped like the Standard |
| *Copy from a property* | That property only (it can be `STANDARD`) |

So the order to set up a new client is: build the Standard once, create the client's organization, then create its properties. They arrive mapped.

## 8. Organizations and properties

**Organization.** `/properties/organizations/new/`: the code, name and business details. An organization owns its properties, attributes (extra property fields) and users.

**Properties.** Choose one of four ways:

| Way | Best for | Where |
|---|---|---|
| From Opera | A resort the loader already loads: name, rooms, country and currency come from Opera | *Properties > New property*, pick the resort |
| By hand (site owner) | A property before its Opera data arrives | *New property > Create by hand* |
| Load from Excel (site owner) | Many properties at once, with their attributes and all their mappings | *New property > Load from Excel* (`/properties/properties/setup/`) |
| CSV import | A first bulk load from an existing property list | `python manage.py import_properties file.csv --dry-run`, then without `--dry-run` |

Each way ends the same: the property's source codes are read from Opera when its resort is there, and the mappings are applied from the source you chose (section 7).

**The Excel template in short.** Generate it for existing properties and/or a number of new rows, fill in the amber cells, then press *Check* (shows what would change, saves nothing) and *Load*. The first sheet, *Read me*, explains every sheet and column. After a load, generate a fresh template for the next change.

**Attributes.** The extra fields of a property, defined per organization at `/properties/attributes/`. Every organization starts with the **standard set**, copied from the Standard organization:

| Attribute | Key | Type |
|---|---|---|
| Full name | `full_name` | text |
| Brand | `brand` | text |
| Managed | `managed` | Yes / No |
| Open | `is_open` | Yes / No |
| Open date | `open_date` | date |
| Comparable | `is_comp` | Yes / No |
| Latitude, Longitude | `latitude`, `longitude` | number |
| Booking.com ID, Expedia ID, Tripadvisor ID, STR ID | `booking_id`, `expedia_id`, `tripadvisor_id`, `str_id` | text |
| Finance system ID | `sunsystem_id` | text |
| Sort order | `sort_order` | number |

A new organization gets them when it is saved; an existing one gets the missing ones when its next property is created (or all at once: `python manage.py setup_standard --attributes-to-all --commit`). Attributes an organization already has are never changed. To change the standard set, edit or add attributes of the **Standard** organization (*Properties > Attributes*): new organizations copy those. After creating a property, fill them on its page (the step after saving), in the *Property profiles* table (click a cell; the pen at the start of the row opens the property), or in the Excel template's *Attributes* sheet.

## 9. The data feed

```
1  ROI loader    python process_xml.py --sftp         (in roi_project: today-7 … today, every property)
2  Codes         python manage.py sync_opera_codes --changed --commit --notify   (run_load.bat does 1 and 2)
3  Dashboard     nothing to run: the dashboard views read the loaded tables directly
4  Check         Settings > Mappings > Mapping audit: unmapped codes per property and domain
```

- **Step 1** runs in the parent `roi_project` folder (see its README). It is not scheduled yet: run it by hand, or set up a Windows scheduled task.
- **Step 2:** run it after a load that brings new properties or new codes. *Sync codes from Database* on the Mappings page does the same for the working scope.
- **Step 4:** map what is left by hand, with bulk mapping on the domain list. Better still, map it on the Standard, so the next property gets it too.

## 10. Users and roles

`/users/create/` adds a user. Give them a role and the organizations, clusters or properties they may see:

| Role | Can |
|---|---|
| Site owner (superuser) | Everything, every organization |
| Owner / Admin | Manage their organization's users, properties, mappings, budgets (unlock and delete included) |
| Manager, Operator, Viewer | Less, down to read-only (see README, *Roles and who manages users*) |

A user sees only the properties they have access to. Portfolios never add access.

## 11. Power BI reports

**1. Settings.** Fill `POWERBI_TENANT_ID`, `POWERBI_CLIENT_ID`, `POWERBI_CLIENT_SECRET` (and the other `POWERBI_*` values) in `.env` from your Azure app registration. Until then, report pages show a configuration notice.

**2. Add a report.** Add it to the catalog from the command line (or in Django admin, *Power BI reports*):

```powershell
python manage.py add_report --list                     # the groups and reports there are
python manage.py add_report --group distribution --name "Channel mix" `
    --report-id 1a2b… --workspace-id 9f8e… `
    --description "Room nights and revenue by channel" --subscribe-all          # dry run
python manage.py add_report … --commit                                           # save
```

- A new group needs `--group-name "Distribution"` (and optionally `--group-icon fa-network-wired --group-color blue`).
- `--roles "Admin,Owner"` limits who may open it.
- Running it again with the same name updates the report.

**3. Who sees it.** Reports belong to **properties**, through their report groups. A user sees a report when a property in their working scope subscribes to its group. Manage subscriptions with `--subscribe DXBJV` / `--subscribe-all`, or in the *Reports* card of the property page (site team).

**4. Data security.** Set `POWERBI_RLS_ROLE` to the role name in your dataset, and every embed token carries the user's resort codes.

**5. A new Power BI report from the loader data.** The Power BI project is in `roi_project/powerbi` (`Zyenos.pbip`, connected to `opera` on localhost). Add the visual or page there, publish it to the workspace, then add it to the catalog as above.

## 12. Adding a new analysis page

An analysis page is a Django view that reads the `dashboard` views (or the loader schemas) for the user's **working scope** and renders a template. Here is the full pattern, using *Monthly room revenue* as the example.

**1. The query: a service function.** Read only from `dashboard` or the loader schemas, and always filter on the scope's resort codes.

`apps/analytics/metrics/services/monthly.py`:

```python
from django.conf import settings
from django.db import connection


def monthly_revenue(resorts: list[str], year: int) -> list[dict]:
    """Room nights and room revenue per property and month, from dashboard.property_daily."""
    if not resorts:
        return []
    sql = f"""
        select upper(resort) as resort, date_trunc('month', stay_date)::date as month,
               sum(room_nights) as room_nights, sum(room_revenue) as room_revenue
          from {settings.OPERA_DASHBOARD_SCHEMA}.property_daily
         where upper(resort) = any(%s) and extract(year from stay_date) = %s
         group by 1, 2 order by 1, 2"""
    with connection.cursor() as cur:
        cur.execute(sql, [resorts, year])
        cols = [c.name for c in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]
```

**2. The view.** It checks access, takes the working scope, and calls the service.

`apps/analytics/metrics/views.py` (or a new module):

```python
from django.contrib.auth.mixins import LoginRequiredMixin
from django.utils import timezone
from django.views.generic import TemplateView

from apps.analytics.metrics.services.monthly import monthly_revenue
from apps.core.common.access import can_view_dashboard, deny_access
from apps.properties.core.scope import get_scope


class MonthlyRevenueView(LoginRequiredMixin, TemplateView):
    template_name = 'analytics/monthly_revenue.html'

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not can_view_dashboard(request.user):
            return deny_access(request, 'You do not have access to analytics.')
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        scope = get_scope(self.request)                       # the property / portfolio chosen in the header
        props = scope.properties if scope else []
        year = int(self.request.GET.get('year') or timezone.localdate().year)
        ctx.update(year=year, scope_label=scope.label if scope else '',
                   rows=monthly_revenue([p.resort.upper() for p in props if p.resort], year),
                   breadcrumbs=[('Dashboard', '/'), ('Monthly revenue', '')])
        return ctx
```

**3. The URL.** In `apps/analytics/metrics/urls.py` (namespace `analytics`), add `path('monthly-revenue/', MonthlyRevenueView.as_view(), name='monthly-revenue')`. The page is then at `/analytics/monthly-revenue/`.

**4. The template.** `templates/analytics/monthly_revenue.html`:

```django
{% extends 'layouts/dashboard.html' %}
{% load humanize %}
{% block title %}Monthly revenue · {{ APP_NAME }}{% endblock %}
{% block content %}
<div class="card"><div class="card-body">
  <h2 class="font-semibold">Monthly room revenue {{ year }} · {{ scope_label }}</h2>
  <table class="mt-3 w-full text-sm">
    <thead><tr><th class="text-left">Property</th><th class="text-left">Month</th><th class="text-right">Room nights</th><th class="text-right">Room revenue</th></tr></thead>
    <tbody>{% for r in rows %}
      <tr><td>{{ r.resort }}</td><td>{{ r.month|date:"M Y" }}</td>
          <td class="text-right">{{ r.room_nights|intcomma }}</td><td class="text-right">{{ r.room_revenue|floatformat:0|intcomma }}</td></tr>
    {% empty %}<tr><td colspan="4" class="py-4 text-slate-500">No data for this scope and year.</td></tr>{% endfor %}</tbody>
  </table>
</div></div>
{% endblock %}
```

For charts, follow the existing pages in `templates/analytics/` (Chart.js partials).

**5. The menu.** Add a link in `templates/partials/sidebar.html`, next to the other *Analytics* links (`{% url 'analytics:monthly-revenue' %}`).

**6. Check it.**

```powershell
python manage.py check
python scripts/smoke.py              # add '/analytics/monthly-revenue/' to PAGES in scripts/smoke.py first
```

Open the page and switch the header between one property, a portfolio and *All properties*: the numbers must follow.

**Rules for any new page**

- Read the loader data only. The portal writes nowhere outside `portal`, apart from `dashboard.budget`.
- Always filter by the working scope, or by `get_accessible_properties(user)`. Never show a property the user cannot access.
- Totals that are ratios (occupancy, ADR, RevPAR) are computed from sums, not averaged per day. Use the same definitions as `scripts/dashboard_views.sql` and the Power BI model.
- A new metric needed by several pages belongs in a view in `scripts/dashboard_views.sql`, run again as postgres, not in Python.

### After each daily load: sync the codes again

**Automatic:** `run_load.bat` in `roi_project` (README section 10) runs the load and then `sync_opera_codes --changed --commit --notify`. That syncs only the properties just loaded and sends you a bell notification when new codes need mapping. Once it is scheduled, the steps below are only needed to check or to sync by hand.

The ROI loader refreshes the Opera code lists (`config.*`) and reservations (`reservation.reservation_daily`). A code Opera started using (a new rate code, market code, travel agent, company...) is not in the portal until you sync. A sync never deletes anything and never overwrites names or mappings someone changed in the portal.

**1. Load the day** (in `roi_project`):

```powershell
python process_xml.py --sftp
```

Check that it ended with exit code 0, or look at `etl.load_log`.

**2. See what is new (optional, read-only).** Run [scripts/new_opera_codes.sql](../scripts/new_opera_codes.sql) in pgAdmin, DBeaver or psql, connected to `opera`. It lists, per property and mapping type, the codes Opera has that the portal does not, with examples:

| property | domain | new_codes | examples |
|---|---|---|---|
| DXBJV | rate-codes | 2 | NA_RATE_CODE Not applicable \| NORATE No rate |

- **No rows** means nothing to sync.
- **One property.** Add `and upper(resort) = 'DXBJV'` to the first `where` (in `props`).
- **Speed.** It takes about 15 s because it reads every reservation for the travel agents, sources and companies.
- **Demo properties** have no Opera data and never appear.

**3. Sync**, either way:

| Where | How | Notes |
|---|---|---|
| Portal | *Settings > Mappings > Sync codes from Database* (all types) or a type's sync icon | For the properties in your working scope (choose them in the header first). Runs in the background: progress on the Mappings page, a bell notification with the result, *Stop* if needed. |
| Terminal | `python manage.py sync_opera_codes --resort DXBJV --resort DXBMA --commit` | Without `--commit` it only shows what it would do. `--domain rate-codes` (repeatable) limits it to one type. Without `--resort` it goes through every active property, including the 1,000 demo ones, so name the real properties. |

Both do the same thing for each property:
- add the new codes, unmapped and flagged *to review*;
- refresh the Opera details of existing codes;
- link rate codes to their market segment and origin;
- map the new codes the way the property's other properties (or the Standard organization) map the same code.

**4. Check.**
- Run `scripts/new_opera_codes.sql` again: it should return no rows.
- Then open *Settings > Mappings > Mapping audit* for codes still unmapped (codes no other property has mapped yet). Map them on the domain list, ideally on the Standard first, so other properties pick them up.

**Where each type's codes come from:**

| Type (`--domain`) | Opera source | Code |
|---|---|---|
| `segmentations` | `config.market_codes` | `market_code` |
| `room-types` | `config.room_category` | `label`, else `room_category` |
| `packages` | `config.resort_products` | `product` |
| `rate-codes` | `config.rate_header` | `rate_code` (plus its `market_code` and `source_code` links) |
| `origins` | `config.origins_of_booking` | `source_code` |
| `booking-sources` | `config.channel_codes` | `channel_code` |
| `guest-countries` | `config.country` | `country_code` |
| `loyalties` | `config.membership_levels` | `membership_type-membership_level` |
| `travel-agents` | `reservation.reservation_daily` | `travel_agent_code`, else `NAME:<name>` |
| `sources` | `reservation.reservation_daily` | `source_code`, else `NAME:<name>` |
| `companies` | `reservation.reservation_daily` | `company_id` |
| `events` | `config.event_types` | `event_type` |
| `revenue-types` | `config.revenue_types` | `rev_type` |
| `transaction-codes` | `config.trx_codes` | `trx_code` |
| `competitors`, `day-of-week` | none | maintained by hand |

Rate codes are synced after segmentations and origins, which they link to. Codes are compared in capitals with spaces trimmed.

- Add a dated row to the README changelog.

## 13. Daily and weekly routine

| When | What | How |
|---|---|---|
| Daily | Load yesterday's Opera files | `python process_xml.py --sftp` in `roi_project` |
| Daily | Glance at the Dashboard *data as of* line per property | Dashboard |
| Daily, after the load | See what is new, sync, check (section 9, *After each daily load*) | `scripts/new_opera_codes.sql`, then *Sync codes from Database* or `sync_opera_codes --resort … --commit`, then *Mapping audit* |
| New property | Create it (section 8); it arrives mapped from the Standard or its organization | *New property* |
| New standard code | Add it on the Standard first, then to the properties that need it | Header scope *Standard*, *Settings > Mappings* |
| Weekly | Health check | `python manage.py setup_portal --check` |
| After a code update | Apply migrations, refresh SQL views | `python manage.py migrate`, `scripts/dashboard_views.sql` as postgres |

## 14. Command reference

| Command | What it does | Saves without a flag? |
|---|---|---|
| `setup_portal [--check] [--only …]` | First-time setup and health check (section 6) | Yes (`--check` changes nothing) |
| `app_schemas [--move]` | Where the mapping, Power BI and data-ops tables are; move them to their schemas | No without `--move` (`migrate` also moves them) |
| `run_jobs [--once]` | Run background jobs (syncs, standard mappings) in their own process when `JOBS_MODE=worker`; with the default `thread` the web server runs them | Yes |
| `setup_standard [--from RESORT] --commit` | Create or complete the Standard organization | No, dry run |
| `import_properties FILE [--organization CODE] [--dry-run]` | Create or update properties from a CSV | Yes |
| `sync_opera_codes [--resort X] [--domain D] --commit` | Read new source codes from Opera, then map them | No, dry run |
| `fill_source_systems [--commit]` | Set the source system (Opera, else PMS) on mapping codes that have none | No, dry run |
| `apply_standard_mappings --resort X [--from Y] --commit` | Give a property the standard hierarchy and map its unmapped codes | No, dry run |
| `seed_mapping_defaults --property-code X --all-domains` | Seed the built-in defaults straight into one property | Yes |
| `add_report --group G --name N --report-id … --workspace-id … --commit` | Add or update a Power BI report | No, dry run |
| `budget_rebuild [--publish]` | Check the active budgets; `--publish` reloads `dashboard.budget` and `dashboard.forecast` | Yes |
| `forecast_system [--resort X] [--changed] [--no-backtest]` | System forecast (machine learning + pickup) for the properties with reservations; `run_load.bat` runs it with `--changed` | Yes |
| `seed_roles`, `seed_job_titles` | Role groups, job titles (adds what is missing) | Yes |
| `createsuperuser` | A site owner | Yes |
| `seed_all_demo` | Demo organizations, users and data. Only on a test database. | Yes |
| `demo_seed --properties N`, `demo_benchmark`, `demo_purge --yes`, `demo_status` | Demo data at scale and page timings (section 16). Only with `DEMOS_ALLOWED=True` on a copy. | Yes (`demo_purge` needs `--yes`) |
| `check`, `test`, `python scripts/smoke.py` | Configuration check, unit tests, every main page | No |

`python manage.py <command> --help` shows every option.

## 15. Troubleshooting

| Problem | Cause and fix |
|---|---|
| `setup_portal` stops at step 1 | Wrong `DB_*` in `.env`, PostgreSQL not running, or `portal_app` has no password yet |
| `permission denied for schema config` | Run `scripts/db_roles.sql` as postgres again (it re-grants read access) |
| Dashboard empty | No Opera data for the scope, or `scripts/dashboard_views.sql` not run. `setup_portal --check` says which. |
| New property has no mappings | Its organization has no standards and the Standard is not set up: `setup_standard --commit`, then *Standard mappings* on the Mappings page |
| Codes stay unmapped | Nobody maps that code yet. Map it once on the Standard (or one property), then *Standard mappings* for the others. |
| Report page shows a configuration notice | `POWERBI_*` missing in `.env` |
| A user sees no reports | No property in their working scope subscribes to the report's group, or `--roles` excludes them |
| Page looks unstyled | Tailwind CSS not built: `npm run build:css` (see README, *Tailwind workflow*) |
| Loader under the navbar keeps running | Fixed: downloads now stop it. Refresh the page once after updating. |

**Starting completely over.** Use a separate test database or schema, never the live `opera` database. Point `DB_NAME` (or `DB_SCHEMA`) at it, run the SQL scripts there, then `setup_portal`.

## 16. Load testing with demo data

To see how the portal behaves with 1,000 properties or more, use the `demos` app on a **copy** of the database. The full description is in [apps/demos/README.md](../apps/demos/README.md).

1. As postgres, with the portal and loader stopped: `createdb -U postgres -T opera opera_perf`.
2. In `.env`: `DB_NAME=opera_perf` and `DEMOS_ALLOWED=True`.
3. Optional, for figures on the Dashboard (as postgres): `psql -U postgres -d opera_perf -f apps/demos/sql/demo_feed.sql`.
4. `python manage.py demo_seed --properties 1000 --users 600`. This creates organizations `ZDEMO-…`, properties `ZD0001…`, mappings cloned from the best-mapped real properties, users `role.nnnnn@demo.invalid` with roles and access, and daily figures scaled from real ones. The demo users' password is printed at the end.
5. `python manage.py demo_benchmark` times 16 pages for the site owner, a demo Owner, a Manager and a Viewer, and flags slow pages and pages with many queries. You can also sign in as a demo user and click around.
6. `python manage.py demo_purge --yes` removes all demo data. Then set `DB_NAME` back to `opera` and remove `DEMOS_ALLOWED`.

A test run took 42 s to seed 30 properties. Seeding 1,000 properties takes about 20–25 minutes; `--skip-domain rate-codes` cuts the mapping part from about 10 minutes to about 3.
