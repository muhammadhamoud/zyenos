-- Lets the portal show per-part load detail and failure reasons on Data Management.
-- Run once, as the owner of the opera database (the loader's login), for example:
--   psql -d opera -f scripts/grant_etl_read.sql
-- Read-only: the portal never writes to etl.
GRANT USAGE ON SCHEMA etl TO portal_app;
GRANT SELECT ON etl.load_log, etl.scope_state TO portal_app;
