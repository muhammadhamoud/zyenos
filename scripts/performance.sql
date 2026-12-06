-- Indexes and statistics for large portals (1,000+ properties, millions of mapping codes).
-- Run as postgres, connected to the PORTAL database (DB_NAME, e.g. portal), AFTER scripts/app_schemas.sql:
--   psql -U postgres -d portal -f scripts/performance.sql
-- Safe to run again (IF NOT EXISTS). Run it again after a big load such as demo_seed.
-- Takes a few minutes on 5 million rate codes. The tables stay readable meanwhile; writes to a table
-- wait while its index is built.
--
-- 1. pg_trgm: makes "contains" searches (Django icontains, UPPER(col) LIKE '%x%') use an index.
--    The portal login may not install extensions, hence this script.
-- 2. Per code table in schema settings (*_details: rate codes, companies, packages, ...):
--      trigram indexes on UPPER(code), UPPER(name), UPPER(description) -> the search box
--      partial index (property_id, code) WHERE mapping_id IS NULL      -> "unmapped" filters and counts
--    The indexes belong to the table's owner (portal_app). Django does not know them and leaves them alone.
-- 3. VACUUM ANALYZE: fresh row estimates and visibility maps after bulk loads, so PostgreSQL picks
--    index-only scans for the counts on the Mappings overview and audit.

CREATE EXTENSION IF NOT EXISTS pg_trgm;

DO $$
DECLARE
    t record;
    col text;
BEGIN
    FOR t IN
        SELECT c.relname
          FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE n.nspname = 'settings' AND c.relkind = 'r' AND c.relname LIKE 'settings\_%\_details'
         ORDER BY 1
    LOOP
        FOREACH col IN ARRAY ARRAY['code', 'name', 'description'] LOOP
            IF EXISTS (SELECT 1 FROM information_schema.columns
                        WHERE table_schema = 'settings' AND table_name = t.relname AND column_name = col) THEN
                EXECUTE format('CREATE INDEX IF NOT EXISTS %I ON settings.%I USING gin (upper(%I::text) gin_trgm_ops)',
                               left(t.relname, 45) || '_' || col || '_trgm', t.relname, col);
            END IF;
        END LOOP;
        IF EXISTS (SELECT 1 FROM information_schema.columns
                    WHERE table_schema = 'settings' AND table_name = t.relname AND column_name = 'mapping_id') THEN
            EXECUTE format('CREATE INDEX IF NOT EXISTS %I ON settings.%I (property_id, code) WHERE mapping_id IS NULL',
                           left(t.relname, 48) || '_unmapped', t.relname);
        END IF;
        RAISE NOTICE 'indexed settings.%', t.relname;
    END LOOP;
END $$;

-- Statistics and visibility maps (VACUUM cannot run inside a DO block).
VACUUM (ANALYZE) settings.settings_rate_code_details;
VACUUM (ANALYZE) settings.settings_company_details;
VACUUM (ANALYZE) settings.settings_package_details;
VACUUM (ANALYZE) settings.settings_guest_country_details;
VACUUM (ANALYZE) settings.settings_travel_agent_details;
VACUUM (ANALYZE) settings.settings_booking_source_details;
VACUUM (ANALYZE) settings.settings_origin_details;
VACUUM (ANALYZE) settings.settings_segment_details;
VACUUM (ANALYZE) settings.settings_room_type_details;
VACUUM (ANALYZE) settings.settings_source_details;
ANALYZE;

-- 4. Server memory (optional, needs a PostgreSQL restart; adjust to the machine's RAM).
--    The defaults (shared_buffers 128MB, work_mem 4MB) are far too small for a database of several GB:
--    every big query then reads from disk. For a machine with 16 GB RAM and an SSD, for example:
-- ALTER SYSTEM SET shared_buffers = '4GB';
-- ALTER SYSTEM SET effective_cache_size = '10GB';
-- ALTER SYSTEM SET work_mem = '32MB';
-- ALTER SYSTEM SET maintenance_work_mem = '512MB';
-- ALTER SYSTEM SET random_page_cost = '1.1';
-- ALTER SYSTEM SET max_parallel_workers_per_gather = '4';
-- then restart the PostgreSQL service (services.msc, "postgresql-x64-17").
