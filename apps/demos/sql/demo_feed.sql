-- Dashboard figures for demo properties (apps/demos). OPTIONAL, for load tests on a COPY of the database.
--
-- Run as the owner of the opera database (e.g. postgres), AFTER scripts/dashboard_views.sql:
--   psql -d opera_perf -f apps/demos/sql/demo_feed.sql
--
-- The Dashboard reads dashboard.property_daily and dashboard.property_status, views over the loader's
-- tables, which the portal may not write. This script adds two tables the portal may write
-- (dashboard.demo_daily, dashboard.demo_status) and makes the two views also return their rows:
--   property_daily  = <its current definition, kept as property_daily_base>  UNION ALL  demo_daily
--   property_status = <its current definition, kept as property_status_base> UNION ALL  demo_status
-- The real rows are unchanged; demo rows only exist for demo resorts (ZD...), written by demo_seed.
--
-- Re-running scripts/dashboard_views.sql switches the demo rows off again (the views go back to
-- their plain definitions); run this script again afterwards to switch them back on.
-- Remove completely: apps/demos/sql/demo_feed_remove.sql.

DO $$
DECLARE
    def text;
BEGIN
    -- 1. Keep the current (real) definitions as *_base, unless the views already include the demo rows.
    def := pg_get_viewdef('dashboard.property_daily'::regclass, true);
    IF position('demo_daily' in def) = 0 THEN
        EXECUTE 'CREATE OR REPLACE VIEW dashboard.property_daily_base AS ' || def;
    END IF;
    def := pg_get_viewdef('dashboard.property_status'::regclass, true);
    IF position('demo_status' in def) = 0 THEN
        EXECUTE 'CREATE OR REPLACE VIEW dashboard.property_status_base AS ' || def;
    END IF;

    -- 2. Demo tables with exactly the columns and types of the views.
    IF to_regclass('dashboard.demo_daily') IS NULL THEN
        CREATE TABLE dashboard.demo_daily AS SELECT * FROM dashboard.property_daily_base WITH NO DATA;
        ALTER TABLE dashboard.demo_daily ADD PRIMARY KEY (resort, stay_date);
    END IF;
    IF to_regclass('dashboard.demo_status') IS NULL THEN
        CREATE TABLE dashboard.demo_status AS SELECT * FROM dashboard.property_status_base WITH NO DATA;
        ALTER TABLE dashboard.demo_status ADD PRIMARY KEY (resort);
    END IF;

    -- 3. The views: real rows, then demo rows.
    CREATE OR REPLACE VIEW dashboard.property_daily AS
        SELECT * FROM dashboard.property_daily_base
        UNION ALL
        SELECT * FROM dashboard.demo_daily;
    CREATE OR REPLACE VIEW dashboard.property_status AS
        SELECT * FROM dashboard.property_status_base
        UNION ALL
        SELECT * FROM dashboard.demo_status;
END $$;

COMMENT ON TABLE dashboard.demo_daily IS 'Demo figures for load tests (apps/demos, resorts ZD...). Written by demo_seed, emptied by demo_purge.';
COMMENT ON TABLE dashboard.demo_status IS 'Demo property status for load tests (apps/demos). Written by demo_seed, emptied by demo_purge.';

GRANT SELECT ON ALL TABLES IN SCHEMA dashboard TO portal_app;
GRANT INSERT, UPDATE, DELETE ON dashboard.demo_daily, dashboard.demo_status TO portal_app;
