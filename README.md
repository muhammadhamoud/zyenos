# Zyenos

Zyenos is a modular Django business intelligence and analytics platform for hotels, restaurants, and hospitality groups. It includes authentication, role-based and property-based access control, dashboard analytics, data/file operations, Power BI embedded reporting scaffolding, notifications, announcements, and settings mappings for hospitality code normalization.

## What is included

- Custom user model with property assignments and role-aware navigation
- Dashboard landing page with KPI cards, analytics charts, quick links, and recent activity
- Tailwind-based templates with dark/light mode support
- Analytics dashboards for executive overview, occupancy, revenue, property performance, and goals
- Power BI embed scaffold using app-owned embedding and backend token generation
- DataOps module for missing, received, loaded, and downloaded file monitoring
- Notifications and announcements center
- Settings > Mappings module with segmentation hierarchy and property-scoped mapping CRUD
- ROI ingestion services for SFTP discovery, XML parsing, staging, and missing-file detection
- Demo seed commands for major modules

## Project structure

```text
manage.py
requirements.txt
pyproject.toml
.env.example
README.md
package.json
tailwind.config.js
config/
apps/
templates/
static/
sql/
```

## Installation

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python manage.py makemigrations
python manage.py migrate
python manage.py createsuperuser
python manage.py seed_all_demo
python manage.py runserver
```

Open `http://127.0.0.1:8000/accounts/login/`.

## Tailwind workflow

For the quickest local demo, templates can use the Tailwind browser build when `TAILWIND_USE_CDN=True` in `.env`. This is a development convenience only.

To compile Tailwind locally for production-style usage:

```bash
npm install
npm run build:css
```

Then set `TAILWIND_USE_CDN=False` in `.env`, or use `config.settings.prod`, which already forces the CDN off.

## Demo users

After `seed_all_demo`, the following demo users are created with password `DemoPass123!`:

- `admin@zyenos.local`
- `manager@zyenos.local`
- `operator@zyenos.local`
- `merchant@zyenos.local`
- `viewer@zyenos.local`

## Demo seed commands

```bash
python manage.py seed_roles
python manage.py seed_properties
python manage.py seed_demo_users
python manage.py seed_analytics_demo
python manage.py seed_notifications_demo
python manage.py seed_powerbi_demo
python manage.py seed_dataops_demo
python manage.py seed_mapping_defaults
python manage.py seed_all_demo
```

## Power BI configuration

Populate the following values in `.env` to enable embedding:

- `POWERBI_TENANT_ID`
- `POWERBI_CLIENT_ID`
- `POWERBI_CLIENT_SECRET`
- `POWERBI_SCOPE`
- `POWERBI_API_BASE_URL`
- `POWERBI_AUTHORITY_URL`

Without these values, embedded report pages render a safe configuration warning instead of exposing secrets.

## Database configuration

The current settings use PostgreSQL-compatible Django database settings from environment variables:

- `DB_ENGINE`
- `DB_NAME`
- `DB_USER`
- `DB_PASSWORD`
- `DB_HOST`
- `DB_PORT`
- `DB_SCHEMA`

The default schema is `core`; ROI staging uses the `data` schema through the `staging` database alias.

## Key access-control principles

- Django authentication is required for protected pages.
- Roles are seeded into Django Groups.
- Property assignments restrict access to dashboard data, users, reports, files, and mappings.
- Views, querysets, forms, and navigation all enforce property-scoped access.
- Power BI report access is validated server-side before token generation.
- File downloads are permission-gated and recorded in audit history.

## Mapping domains

The Settings > Mappings area includes:

- Market segmentation
- Room type
- Package
- Rate code
- Travel agent
- Guest country
- Company
- Day of week
- Booking source
- Origin
- Competitor
- Loyalty

## Deployment notes

- WhiteNoise is enabled for static file serving.
- `config/settings/` provides split settings for development and production.
- Use compiled Tailwind CSS for production-style deployments.
- Review secure cookie, host, CSRF, SSL, SFTP, database, and Power BI settings before deployment.
