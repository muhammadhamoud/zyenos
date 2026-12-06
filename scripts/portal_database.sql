-- The PORTAL database: Django's own tables (users, properties, mappings, budgets, ...), apart from the hotel data
-- (`opera`, the ROI loader's database), so either can move to another server or engine on its own.
--
-- Run once, as postgres, connected to any database on the server that will hold the portal:
--   psql -U postgres -d postgres -f scripts/portal_database.sql
-- portal_app must exist (scripts/db_roles.sql, run in opera, creates it). Then:
--   psql -U postgres -d portal -f scripts/app_schemas.sql      the portal's schemas
--   set DB_NAME=portal in dajngo/bi/.env (OPERA_DB_NAME=opera)
--   python manage.py migrate                                   creates every portal table
-- To bring over an existing portal that lived inside `opera`, see README, Database configuration.
--
-- Another engine (MySQL, SQL Server, Azure SQL): create an empty database and a login that owns it there instead,
-- set DB_ENGINE and DB_* in .env, and run migrate.

CREATE DATABASE portal OWNER portal_app ENCODING 'UTF8' TEMPLATE template0;
COMMENT ON DATABASE portal IS 'Zyenos portal (Django). The hotel data is in database opera.';
