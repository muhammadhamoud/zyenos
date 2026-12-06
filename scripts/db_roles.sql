-- Database role for the portal inside the `opera` database.
--
-- The portal owns schema `portal` and can only READ the loader's schemas.
-- Plain SQL: runs in pgAdmin, DBeaver, VS Code or psql. Connect to database `opera` as a
-- superuser (e.g. postgres), edit the two values below, and run the whole script.
-- Then put DB_USER=portal_app and the password in dajngo/bi/.env instead of postgres.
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

    -- The portal's own schema: full control, including the tables Django already created.
    CREATE SCHEMA IF NOT EXISTS portal;
    ALTER SCHEMA portal OWNER TO portal_app;
    FOR r IN SELECT format('%I.%I', schemaname, tablename) AS t FROM pg_tables WHERE schemaname = 'portal' LOOP
        EXECUTE 'ALTER TABLE ' || r.t || ' OWNER TO portal_app';
    END LOOP;
    FOR r IN SELECT format('%I.%I', schemaname, viewname) AS v FROM pg_views WHERE schemaname = 'portal' LOOP
        EXECUTE 'ALTER VIEW ' || r.v || ' OWNER TO portal_app';
    END LOOP;
    FOR r IN SELECT format('%I.%I', sequence_schema, sequence_name) AS s
               FROM information_schema.sequences WHERE sequence_schema = 'portal' LOOP
        EXECUTE 'ALTER SEQUENCE ' || r.s || ' OWNER TO portal_app';
    END LOOP;

    -- Schemas of their own for the mappings, Power BI and data-ops apps (see scripts/app_schemas.sql).
    CREATE SCHEMA IF NOT EXISTS settings;
    CREATE SCHEMA IF NOT EXISTS powerbi;
    CREATE SCHEMA IF NOT EXISTS dataops;
    CREATE SCHEMA IF NOT EXISTS planning;
    ALTER SCHEMA settings OWNER TO portal_app;
    ALTER SCHEMA powerbi OWNER TO portal_app;
    ALTER SCHEMA dataops OWNER TO portal_app;
    ALTER SCHEMA planning OWNER TO portal_app;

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

    RAISE NOTICE 'portal_app ready: owns schemas portal, settings, powerbi, dataops, planning, reads config/reservation/reporting.';
END $$;
