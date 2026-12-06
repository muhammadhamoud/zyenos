-- Database role for the portal (portal_app) and its rights on the HOTEL DATA database (`opera`).
--
-- The portal has its own database (`portal`, see scripts/portal_database.sql), which portal_app owns. In `opera`
-- it may only READ the loader's schemas, plus write the tables it publishes to (scripts/dashboard_views.sql).
-- Plain SQL: runs in pgAdmin, DBeaver, VS Code or psql. Connect to database `opera` as a
-- superuser (e.g. postgres), edit the two values below, and run the whole script.
-- Then put DB_USER=portal_app and the password in dajngo/bi/.env (OPERA_DB_USER / OPERA_DB_PASSWORD default
-- to the same login). If the hotel data is on another server, create the role there too.
-- Safe to run again (e.g. to change the password or after new loader schemas appear).

DO $$
DECLARE
    -- >>> edit these two values <<<
    portal_password text := 'CHANGE-ME';   -- password for the new portal_app login
    loader_role     text := 'postgres';    -- role the ROI loader connects as (owns its tables)
    -- <<<
    r record;
BEGIN
    IF portal_password = 'CHANGE-ME' OR length(portal_password) < 12 THEN
        RAISE EXCEPTION 'Set portal_password at the top of the script (12+ characters).';
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'portal_app') THEN
        CREATE ROLE portal_app LOGIN;
    END IF;
    EXECUTE format('ALTER ROLE portal_app WITH LOGIN PASSWORD %L', portal_password);
    ALTER ROLE portal_app SET search_path = portal, settings, powerbi, dataops, planning;
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO portal_app', current_database());

    -- Loader schemas the portal reads: config (mapping sources), reservation (companies and
    -- travel agents on reservations), reporting (the metrics view, once it exists).
    CREATE SCHEMA IF NOT EXISTS reporting;
    GRANT USAGE ON SCHEMA config, reservation, reporting TO portal_app;
    GRANT SELECT ON ALL TABLES IN SCHEMA config, reservation, reporting TO portal_app;
    -- Tables the loader creates later are readable too.
    EXECUTE format(
        'ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA config, reservation, reporting GRANT SELECT ON TABLES TO portal_app',
        loader_role
    );

    -- Nothing else: no access to etl, no write access to loader data.
    REVOKE CREATE ON SCHEMA public FROM portal_app;

    RAISE NOTICE 'portal_app ready in %: reads config/reservation/reporting. Now run scripts/dashboard_views.sql here, and scripts/portal_database.sql for the portal database.', current_database();
END $$;
