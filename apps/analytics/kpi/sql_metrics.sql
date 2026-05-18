CREATE SCHEMA IF NOT EXISTS data;

DROP VIEW IF EXISTS data.metrics_data;

CREATE VIEW data.metrics_data AS
WITH calendar AS (
    SELECT generate_series(
        DATE '2026-01-01',
        DATE '2026-12-31',
        INTERVAL '1 day'
    )::date AS reservation_date
),
properties AS (
    SELECT 1 AS property_id
    UNION ALL
    SELECT 1000 AS property_id
)
SELECT
    p.property_id,
    c.reservation_date,

    -- Current year
    ROUND((80 + random() * 90)::numeric, 6) AS cy_nights,
    ROUND((45000 + random() * 85000)::numeric, 6) AS cy_revenue,
    ROUND((150 + random() * 80)::numeric, 6) AS cy_capacity,

    -- Last year actual
    ROUND((75 + random() * 85)::numeric, 6) AS ly_nights,
    ROUND((40000 + random() * 80000)::numeric, 6) AS ly_revenue,
    ROUND((150 + random() * 80)::numeric, 6) AS ly_capacity,

    -- Same time last year
    ROUND((70 + random() * 80)::numeric, 6) AS st_nights,
    ROUND((39000 + random() * 76000)::numeric, 6) AS st_revenue,
    ROUND((150 + random() * 80)::numeric, 6) AS st_capacity,

    -- Budget
    ROUND((85 + random() * 95)::numeric, 6) AS bd_nights,
    ROUND((50000 + random() * 90000)::numeric, 6) AS bd_revenue,
    ROUND((150 + random() * 80)::numeric, 6) AS bd_capacity,

    -- Forecast
    ROUND((82 + random() * 90)::numeric, 6) AS fc_nights,
    ROUND((47000 + random() * 87000)::numeric, 6) AS fc_revenue,
    ROUND((150 + random() * 80)::numeric, 6) AS fc_capacity

FROM properties p
CROSS JOIN calendar c;



SELECT *
FROM data.metrics_data
WHERE property_id IN (1, 1000)
ORDER BY property_id, reservation_date
LIMIT 20;