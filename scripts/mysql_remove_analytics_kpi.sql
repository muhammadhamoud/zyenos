-- Run once on the live MySQL database (phpMyAdmin > SQL) after deploying the 2026-12-05 release that removed the
-- Analytics pages (Executive overview, Daily occupancy, Total revenue, Performance, Goals & scorecard) and the
-- Overview page. Same as migration analyticmetrics.0002_remove_analytics_kpi, which the MySQL host does not run.
-- Deletes the table and its rows; cannot be undone. Running it twice does no harm.

DROP TABLE IF EXISTS `analytics_property_daily_metrics`;

DELETE FROM `auth_group_permissions`
 WHERE `permission_id` IN (SELECT `id` FROM `auth_permission` WHERE `content_type_id` IN
       (SELECT `id` FROM `django_content_type` WHERE `app_label` IN ('analyticskpi', 'dashboardhome')));
DELETE FROM `users_user_permissions`
 WHERE `permission_id` IN (SELECT `id` FROM `auth_permission` WHERE `content_type_id` IN
       (SELECT `id` FROM `django_content_type` WHERE `app_label` IN ('analyticskpi', 'dashboardhome')));
DELETE FROM `auth_permission`
 WHERE `content_type_id` IN (SELECT `id` FROM `django_content_type` WHERE `app_label` IN ('analyticskpi', 'dashboardhome'));
DELETE FROM `django_content_type` WHERE `app_label` IN ('analyticskpi', 'dashboardhome');

DELETE FROM `django_migrations` WHERE `app` IN ('analyticskpi', 'dashboardhome');
INSERT INTO `django_migrations` (`app`, `name`, `applied`)
SELECT 'analyticmetrics', '0002_remove_analytics_kpi', NOW()
  FROM DUAL
 WHERE NOT EXISTS (SELECT 1 FROM `django_migrations` WHERE `app` = 'analyticmetrics' AND `name` = '0002_remove_analytics_kpi');
