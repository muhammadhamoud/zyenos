-- Schema `dashboard`: the small, high-level feed behind the portal's Dashboard page.
--
-- Run as the owner of the opera database (the loader's login, e.g. postgres), in pgAdmin, DBeaver,
-- VS Code or psql:   psql -d opera -f scripts/dashboard_views.sql
-- Safe to run again: it creates or replaces the views, creates dashboard.budget if missing (its rows are kept)
-- and re-grants access.
-- dashboard.budget, dashboard.forecast, dashboard.actual_adjustment and dashboard.system_forecast are written by the
-- portal (the only tables here it may change). Nothing here reads the portal's database: it may be on another server.
--
-- Definitions match the Power BI model (powerbi/.../reservation measures.tmdl):
--   room nights   = sum(reservation_daily.room_nights)
--   room revenue  = sum(reservation_daily.room_revenue)          (Opera stats, property currency)
--   total revenue = sum(reservation_daily.total_revenue)         (room + F&B + other)
--   capacity      = total rooms from the latest extract, for every day between the property's
--                   first and last stay date (days with no stays count as 0 nights, full capacity)
-- Occupancy, ADR and RevPAR are ratios of these sums; the portal computes them per period.
--
-- The views are plain views: no copy of the data. Filtering on resort uses the reservation_daily
-- key index, so one property is read in under a second; the portal caches the result until the
-- property's next successful load (dashboard.property_status.loaded_at).

CREATE SCHEMA IF NOT EXISTS dashboard;

CREATE OR REPLACE VIEW dashboard.property_daily AS
SELECT s.resort,
       d::date                          AS stay_date,
       r.total_rooms                    AS capacity,
       coalesce(x.room_nights, 0)       AS room_nights,
       coalesce(x.room_revenue, 0)      AS room_revenue,
       coalesce(x.total_revenue, 0)     AS total_revenue
  FROM (SELECT resort, min(stay_date) AS first_day, max(stay_date) AS last_day
          FROM reservation.reservation_daily
         WHERE stay_date IS NOT NULL
         GROUP BY resort) s
  JOIN (SELECT DISTINCT ON (resort) resort, total_rooms
          FROM config.extract_runs
         WHERE total_rooms > 0
         ORDER BY resort, business_date DESC) r ON r.resort = s.resort
 CROSS JOIN LATERAL generate_series(s.first_day, s.last_day, interval '1 day') d
  LEFT JOIN (SELECT resort, stay_date,
                    sum(room_nights)   AS room_nights,
                    sum(room_revenue)  AS room_revenue,
                    sum(total_revenue) AS total_revenue
               FROM reservation.reservation_daily
              GROUP BY resort, stay_date) x
         ON x.resort = s.resort AND x.stay_date = d::date;

COMMENT ON VIEW dashboard.property_daily IS
    'One row per property and stay date: room nights, room revenue, total revenue and capacity (rooms available). Feeds the portal Dashboard.';

CREATE OR REPLACE VIEW dashboard.property_status AS
SELECT r.resort,
       r.total_rooms,
       r.business_date AS data_as_of,
       (SELECT max(l.finished_at)
          FROM etl.load_log l
         WHERE upper(l.resort) = upper(r.resort)
           AND l.status = 'SUCCESS') AS loaded_at
  FROM (SELECT DISTINCT ON (resort) resort, total_rooms, business_date
          FROM config.extract_runs
         ORDER BY resort, business_date DESC) r;

COMMENT ON VIEW dashboard.property_status IS
    'Per property: rooms, latest Opera business date loaded, and when the loader last loaded anything (the portal''s cache version).';

-- dashboard.budget: a TABLE the portal loads (Budget page). Every budget version is kept: draft, approved,
-- locked. A version budgets an organization, a cluster or one property (scope). is_active: the version is
-- active for its target; in_force: it is THE budget of that property and year (the most specific active
-- version: property, else cluster, else organization). Power BI: filter in_force. One row per property, day
-- and budget line; a month of a budget by month is spread evenly over its days. line_type: segment (room
-- nights + room revenue), capacity (rooms available, in the capacity column) or service_charge / adjustment / rebate / hedge (a signed amount in other_revenue).
-- currency: the ISO code of the revenue. A property may have its budget in several currencies (the same rows
-- once per currency, room nights and capacity equal in each): filter one currency, e.g. the property's own.
-- total_revenue = room_revenue + other_revenue. The portal rewrites a version's rows on every change;
-- `python manage.py budget_rebuild --publish` reloads all of them.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_class WHERE oid = to_regclass('dashboard.budget') AND relkind = 'v') THEN
        DROP VIEW dashboard.budget;          -- earlier version of this script made it a view
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS dashboard.budget (
    version_id        integer       NOT NULL,
    version           text          NOT NULL,
    year              integer       NOT NULL,
    status            text          NOT NULL,
    is_active         boolean       NOT NULL,
    in_force          boolean       NOT NULL DEFAULT false,
    scope             text,
    organization      text,
    property_id       integer       NOT NULL,
    resort            text,
    property_name     text,
    stay_date         date          NOT NULL,
    line_type         text          NOT NULL,
    segment_group     text,
    segment_category  text,
    segment_code      text,
    segment_name      text,
    granularity       text          NOT NULL,
    currency          text          NOT NULL DEFAULT 'AED',
    capacity          numeric       NOT NULL DEFAULT 0,
    room_nights       numeric       NOT NULL DEFAULT 0,
    room_revenue      numeric       NOT NULL DEFAULT 0,
    other_revenue     numeric       NOT NULL DEFAULT 0,
    total_revenue     numeric       NOT NULL DEFAULT 0,
    published_at      timestamptz   NOT NULL DEFAULT now()
);
-- columns added after the first release of this table
ALTER TABLE dashboard.budget ADD COLUMN IF NOT EXISTS in_force boolean NOT NULL DEFAULT false;
ALTER TABLE dashboard.budget ADD COLUMN IF NOT EXISTS scope    text;
ALTER TABLE dashboard.budget ADD COLUMN IF NOT EXISTS capacity numeric NOT NULL DEFAULT 0;
ALTER TABLE dashboard.budget ADD COLUMN IF NOT EXISTS currency text    NOT NULL DEFAULT 'AED';
DROP INDEX IF EXISTS dashboard.budget_active_resort_date_idx;

CREATE INDEX IF NOT EXISTS budget_version_property_idx ON dashboard.budget (version_id, property_id);
CREATE INDEX IF NOT EXISTS budget_in_force_resort_date_idx ON dashboard.budget (resort, stay_date) WHERE in_force;
CREATE INDEX IF NOT EXISTS budget_in_force_currency_idx ON dashboard.budget (resort, currency, stay_date) WHERE in_force;

COMMENT ON TABLE dashboard.budget IS
    'Budget versions loaded by the portal (Budget page): per version, property, day and line (segments, service charges, adjustment, rebate, hedge). in_force = the budget of that property (most specific active version). currency = ISO code of the revenue; a budget may be in several currencies, so filter one. Monthly budgets spread evenly over their days.';

GRANT USAGE ON SCHEMA dashboard TO portal_app;
GRANT SELECT ON ALL TABLES IN SCHEMA dashboard TO portal_app;
GRANT INSERT, UPDATE, DELETE ON dashboard.budget TO portal_app;

-- dashboard.forecast: the USER forecast (Forecast page, versions of kind forecast), loaded by the portal
-- exactly like dashboard.budget (same columns and meaning; in_force = the forecast in force of that property).
CREATE TABLE IF NOT EXISTS dashboard.forecast (LIKE dashboard.budget INCLUDING DEFAULTS);
CREATE INDEX IF NOT EXISTS forecast_version_property_idx ON dashboard.forecast (version_id, property_id);
CREATE INDEX IF NOT EXISTS forecast_in_force_resort_date_idx ON dashboard.forecast (resort, stay_date) WHERE in_force;
CREATE INDEX IF NOT EXISTS forecast_in_force_currency_idx ON dashboard.forecast (resort, currency, stay_date) WHERE in_force;
COMMENT ON TABLE dashboard.forecast IS
    'User forecast versions loaded by the portal (Forecast page): same columns as dashboard.budget. in_force = the forecast of that property (most specific active version). Filter one currency.';
GRANT SELECT, INSERT, UPDATE, DELETE ON dashboard.forecast TO portal_app;

-- dashboard.actual_adjustment: ACTUAL UPDATES (Budget & Forecast > Actual update, versions of kind actual): adjustments
-- the team makes to past actuals, loaded by the portal exactly like dashboard.budget (same columns). Only the four
-- extra lines (line_type service_charge / adjustment / rebate / hedge, a signed amount in other_revenue and
-- total_revenue), by month (spread evenly over the days), for months that have started. in_force = the actual update
-- of that property (most specific active version): Power BI adds its rows to the actual total revenue.
CREATE TABLE IF NOT EXISTS dashboard.actual_adjustment (LIKE dashboard.budget INCLUDING DEFAULTS);
CREATE INDEX IF NOT EXISTS actual_adjustment_version_property_idx ON dashboard.actual_adjustment (version_id, property_id);
CREATE INDEX IF NOT EXISTS actual_adjustment_in_force_resort_date_idx ON dashboard.actual_adjustment (resort, stay_date) WHERE in_force;
CREATE INDEX IF NOT EXISTS actual_adjustment_in_force_currency_idx ON dashboard.actual_adjustment (resort, currency, stay_date) WHERE in_force;
COMMENT ON TABLE dashboard.actual_adjustment IS
    'Actual updates loaded by the portal (Budget & Forecast > Actual update): adjustments to past actuals (service charges, adjustment, rebate, hedge), same columns as dashboard.budget. in_force = the actual update of that property. Add total_revenue to the actual total revenue; filter one currency.';
GRANT SELECT, INSERT, UPDATE, DELETE ON dashboard.actual_adjustment TO portal_app;

-- dashboard.system_forecast: a TABLE the portal loads with the latest SYSTEM forecast (machine learning + pickup) of
-- every property, per stay date and market code, with its standard segment. Days after the as-of date only; room
-- revenue in `currency`. It was a view over the portal's tables; the portal now has its own database (maybe on
-- another server), so after every forecast run it replaces that property's rows here, and
-- `python manage.py budget_rebuild --publish` reloads all of them.
DROP VIEW IF EXISTS dashboard.system_forecast;
CREATE TABLE IF NOT EXISTS dashboard.system_forecast (
    run_id         bigint            NOT NULL,
    property_id    bigint            NOT NULL,
    resort         text,
    property_name  text,
    as_of          date              NOT NULL,
    calculated_at  timestamptz       NOT NULL,
    currency       text,
    stay_date      date              NOT NULL,
    market_code    text              NOT NULL,
    segment_code   text,
    segment_name   text,
    method         text,
    otb_nights     double precision  NOT NULL DEFAULT 0,
    otb_revenue    double precision  NOT NULL DEFAULT 0,
    nights         double precision  NOT NULL DEFAULT 0,
    revenue        double precision  NOT NULL DEFAULT 0,
    nights_low     double precision  NOT NULL DEFAULT 0,
    nights_high    double precision  NOT NULL DEFAULT 0,
    nights_ml      double precision  NOT NULL DEFAULT 0,
    nights_pickup  double precision  NOT NULL DEFAULT 0,
    ly_nights      double precision
);
CREATE INDEX IF NOT EXISTS system_forecast_property_idx ON dashboard.system_forecast (property_id);
CREATE INDEX IF NOT EXISTS system_forecast_resort_date_idx ON dashboard.system_forecast (resort, stay_date);
COMMENT ON TABLE dashboard.system_forecast IS
    'Latest system forecast per property, loaded by the portal (Forecast page): stay date x market code, with standard segment; nights = chosen method, nights_low/high = 10%/90% range.';
GRANT SELECT, INSERT, UPDATE, DELETE ON dashboard.system_forecast TO portal_app;
