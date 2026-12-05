-- Remove the Dashboard demo feed (undo apps/demos/sql/demo_feed.sql). Run as the owner of the database.
--   psql -d opera_perf -f apps/demos/sql/demo_feed_remove.sql
-- Puts dashboard.property_daily and dashboard.property_status back to their real definitions, then
-- drops the demo tables and the *_base copies. (Re-running scripts/dashboard_views.sql also restores the views.)

DO $$
BEGIN
    IF to_regclass('dashboard.property_daily_base') IS NOT NULL THEN
        EXECUTE 'CREATE OR REPLACE VIEW dashboard.property_daily AS '
                || pg_get_viewdef('dashboard.property_daily_base'::regclass, true);
    END IF;
    IF to_regclass('dashboard.property_status_base') IS NOT NULL THEN
        EXECUTE 'CREATE OR REPLACE VIEW dashboard.property_status AS '
                || pg_get_viewdef('dashboard.property_status_base'::regclass, true);
    END IF;
END $$;

DROP VIEW IF EXISTS dashboard.property_daily_base;
DROP VIEW IF EXISTS dashboard.property_status_base;
DROP TABLE IF EXISTS dashboard.demo_daily;
DROP TABLE IF EXISTS dashboard.demo_status;
