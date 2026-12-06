-- Schemas of their own for four portal apps, next to `portal` (Django's own tables).
--
--   settings  mapping hierarchies and codes      (app settingsmappings, tables settings_*)
--   powerbi   reports, groups, subscriptions     (app powerbiembedded, tables powerbi_*)
--   dataops   files, uploads, loads, reloads     (app dataopsfiles, tables dataops_*)
--   planning  currencies and exchange rates      (app planningexchange, tables exchange_*)
--
-- Run once, as postgres (the portal login may not create schemas), connected to database opera:
--   psql -U postgres -d opera -f scripts/app_schemas.sql
-- Then, as the portal:  python manage.py migrate   (or: python manage.py app_schemas --move)
-- which moves the existing tables into these schemas. Safe to run again.
--
-- Names must match DB_APP_SCHEMAS in config/settings/base.py (DB_SETTINGS_SCHEMA, DB_POWERBI_SCHEMA,
-- DB_DATAOPS_SCHEMA, DB_PLANNING_SCHEMA in .env). `reporting` is not used for Power BI: that schema already holds the
-- loader's reporting views.

CREATE SCHEMA IF NOT EXISTS settings AUTHORIZATION portal_app;
CREATE SCHEMA IF NOT EXISTS powerbi  AUTHORIZATION portal_app;
CREATE SCHEMA IF NOT EXISTS dataops  AUTHORIZATION portal_app;
CREATE SCHEMA IF NOT EXISTS planning AUTHORIZATION portal_app;
ALTER SCHEMA settings OWNER TO portal_app;
ALTER SCHEMA powerbi  OWNER TO portal_app;
ALTER SCHEMA dataops  OWNER TO portal_app;
ALTER SCHEMA planning OWNER TO portal_app;

COMMENT ON SCHEMA settings IS 'Portal: mapping hierarchies and code mappings (Django app settingsmappings).';
COMMENT ON SCHEMA powerbi  IS 'Portal: Power BI reports, groups, subscriptions and view audit (Django app powerbiembedded).';
COMMENT ON SCHEMA planning IS 'Portal: currencies, exchange rate tables and monthly rates (Django app planningexchange).';
COMMENT ON SCHEMA dataops  IS 'Portal: data files, uploads, loads and reload requests (Django app dataopsfiles).';

-- The portal's default search path (Django sets the same one on its connections).
ALTER ROLE portal_app SET search_path = portal, settings, powerbi, dataops, planning;
