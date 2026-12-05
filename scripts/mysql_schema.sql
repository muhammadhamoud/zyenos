-- =====================================================================================
-- Zyenos portal: every table for MySQL 8.0.11+ or MariaDB 10.5+, character set utf8mb4.
-- Generated 2026-12-05 15:09:33 UTC from the final state of the 86 Django migrations of the portal.
-- After a new migration, run `python manage.py migrate` on the site instead of this file.
--
-- HOW TO RUN (once, on an EMPTY database):
--   phpMyAdmin: select the database on the left, then Import this file (or paste it in the SQL tab).
--   Command line: mysql -u <user> -p <database> < mysql_schema.sql
-- It creates the tables, records the migrations as applied (django_migrations) and creates the
-- cache table, so `python manage.py migrate` afterwards has nothing to do.
--
-- AFTERWARDS (from the site's Python terminal), to fill the starting data that SQL cannot:
--   python manage.py setup_portal          roles, job titles, the Standard organization, checks
--   python manage.py createsuperuser       the site owner
-- Data steps of these migrations were skipped because they run Python, not SQL (setup_portal
-- does the same work on an empty database):
--   contenttypes.0002_remove_content_type_name, auth.0011_update_proxy_permissions, propertycore.0004_property_profile_view, propertycore.0005_property_country_codes, propertycore.0007_plain_number_values, propertycore.0009_clusters_from_attribute, propertycore.0010_status_attribute_off, propertycore.0011_organization_details_cluster_code, notificationsannouncements.0003_audience, planningbudget.0004_line_currency, settingsmappings.0006_source_systems, profilecore.0004_seed_job_titles, token_blacklist.0003_auto_20171017_2007, usercore.0002_owner_role_single_superuser
--
-- No database name, user or password is in this file.
-- =====================================================================================

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;

CREATE TABLE IF NOT EXISTS `django_migrations` (
  `id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY,
  `app` varchar(255) NOT NULL,
  `name` varchar(255) NOT NULL,
  `applied` datetime(6) NOT NULL
);

-- analyticskpi.PropertyDailyMetric
CREATE TABLE `analytics_property_daily_metrics` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `metric_date` date NOT NULL, `available_rooms` integer UNSIGNED NOT NULL CHECK (`available_rooms` >= 0), `rooms_sold` integer UNSIGNED NOT NULL CHECK (`rooms_sold` >= 0), `room_revenue` numeric(14, 2) NOT NULL, `total_revenue` numeric(14, 2) NOT NULL, `revenue_goal` numeric(14, 2) NOT NULL, `occupancy_goal` numeric(7, 2) NOT NULL, `property_id` bigint NOT NULL, CONSTRAINT `property_daily_metric_uniq` UNIQUE (`property_id`, `metric_date`));

-- notificationsannouncements.AnnouncementAcknowledgement
CREATE TABLE `announcement_acknowledgements` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `read_at` datetime(6) NULL, `dismissed_at` datetime(6) NULL, `announcement_id` bigint NOT NULL, `user_id` bigint NOT NULL, CONSTRAINT `announcement_ack_uniq` UNIQUE (`announcement_id`, `user_id`));

-- notificationsannouncements.Announcement
CREATE TABLE `announcements` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `title` varchar(160) NOT NULL, `body` longtext NOT NULL, `level` varchar(20) NOT NULL, `is_published` bool NOT NULL, `starts_at` datetime(6) NULL, `ends_at` datetime(6) NULL, `target_roles` varchar(255) NOT NULL, `created_by_id` bigint NULL, `updated_by_id` bigint NULL, `audience` varchar(20) NOT NULL);
CREATE TABLE `announcements_properties` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `announcement_id` bigint NOT NULL, `property_id` bigint NOT NULL);
CREATE TABLE `announcements_clusters` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `announcement_id` bigint NOT NULL, `cluster_id` bigint NOT NULL);
CREATE TABLE `announcements_organizations` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `announcement_id` bigint NOT NULL, `organization_id` bigint NOT NULL);

-- auth.Group
CREATE TABLE `auth_group` (`id` integer AUTO_INCREMENT NOT NULL PRIMARY KEY, `name` varchar(150) NOT NULL UNIQUE);
CREATE TABLE `auth_group_permissions` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `group_id` integer NOT NULL, `permission_id` integer NOT NULL);

-- auth.Permission
CREATE TABLE `auth_permission` (`id` integer AUTO_INCREMENT NOT NULL PRIMARY KEY, `name` varchar(255) NOT NULL, `content_type_id` integer NOT NULL, `codename` varchar(100) NOT NULL);

-- jobs.BackgroundJob
CREATE TABLE `background_jobs` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `kind` varchar(60) NOT NULL, `title` varchar(200) NOT NULL, `dedupe_key` varchar(200) NOT NULL, `params` json NOT NULL, `status` varchar(12) NOT NULL, `progress_done` integer UNSIGNED NOT NULL CHECK (`progress_done` >= 0), `progress_total` integer UNSIGNED NOT NULL CHECK (`progress_total` >= 0), `message` longtext NOT NULL, `result` json NOT NULL, `link_url` varchar(255) NOT NULL, `cancel_requested` bool NOT NULL, `created_at` datetime(6) NOT NULL, `started_at` datetime(6) NULL, `finished_at` datetime(6) NULL, `heartbeat_at` datetime(6) NULL, `created_by_id` bigint NULL);

-- planningbudget.BudgetLine
CREATE TABLE `budget_lines` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `line_type` varchar(20) NOT NULL, `granularity` varchar(5) NOT NULL, `period` date NOT NULL, `room_nights` numeric(14, 2) NULL, `revenue` numeric(18, 2) NOT NULL, `updated_at` datetime(6) NOT NULL, `property_id` bigint NOT NULL, `segment_id` bigint NULL, `updated_by_id` bigint NULL, `upload_id` bigint NULL, `version_id` bigint NOT NULL, `currency` varchar(3) NOT NULL, CONSTRAINT `budget_line_segment_only_on_segment_lines` CHECK (((`line_type` = 'segment' AND `segment_id` IS NOT NULL) OR (NOT (`line_type` = 'segment') AND `segment_id` IS NULL))));

-- planningbudget.BudgetPhasing
CREATE TABLE `budget_phasing` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `method` varchar(12) NOT NULL, `weights` json NOT NULL, `edited_days` bool NOT NULL, `updated_at` datetime(6) NOT NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, `version_id` bigint NOT NULL, CONSTRAINT `budget_phasing_one_per_property` UNIQUE (`version_id`, `property_id`));

-- planningbudget.BudgetUpload
CREATE TABLE `budget_uploads` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `file_name` varchar(255) NOT NULL, `rows` integer UNSIGNED NOT NULL CHECK (`rows` >= 0), `properties` varchar(500) NOT NULL, `granularity` varchar(5) NOT NULL, `uploaded_by_id` bigint NULL, `version_id` bigint NOT NULL);

-- planningbudget.BudgetVersion
CREATE TABLE `budget_versions` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `year` smallint UNSIGNED NOT NULL CHECK (`year` >= 0), `name` varchar(120) NOT NULL, `description` longtext NOT NULL, `status` varchar(10) NOT NULL, `is_active` bool NOT NULL, `approved_at` datetime(6) NULL, `approved_by_id` bigint NULL, `based_on_id` bigint NULL, `created_by_id` bigint NULL, `organization_id` bigint NOT NULL, `updated_by_id` bigint NULL, `cluster_id` bigint NULL, `scope` varchar(12) NOT NULL, `single_property_id` bigint NULL, `review_note` varchar(500) NOT NULL, `reviewed_by_id` bigint NULL, `submit_note` varchar(500) NOT NULL, `submitted_at` datetime(6) NULL, `submitted_by_id` bigint NULL, `kind` varchar(10) NOT NULL, CONSTRAINT `budget_version_scope_target` CHECK (((`cluster_id` IS NULL AND `scope` = 'organization' AND `single_property_id` IS NULL) OR (`cluster_id` IS NOT NULL AND `scope` = 'cluster' AND `single_property_id` IS NULL) OR (`cluster_id` IS NULL AND `scope` = 'property' AND `single_property_id` IS NOT NULL))), CONSTRAINT `budget_version_kind_name_uniq` UNIQUE (`kind`, `organization_id`, `year`, `name`));

-- propertycore.Cluster
CREATE TABLE `clusters` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `name` varchar(120) NOT NULL, `description` varchar(255) NOT NULL, `organization_id` bigint NOT NULL, `code` varchar(40) NOT NULL, CONSTRAINT `cluster_org_name_uniq` UNIQUE (`organization_id`, `name`), CONSTRAINT `cluster_org_code_uniq` UNIQUE (`organization_id`, `code`));

-- dataopsfiles.ExpectedFileDefinition
CREATE TABLE `dataops_expected_file_definitions` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `code` varchar(60) NOT NULL, `name` varchar(140) NOT NULL, `file_type` varchar(60) NOT NULL, `expected_pattern` varchar(140) NOT NULL, `frequency` varchar(20) NOT NULL, `destination_table` varchar(120) NOT NULL, `expected_by_hour` smallint UNSIGNED NOT NULL CHECK (`expected_by_hour` >= 0), `is_critical` bool NOT NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, `source_system_id` bigint NOT NULL, CONSTRAINT `expected_file_definition_uniq` UNIQUE (`property_id`, `source_system_id`, `code`));

-- dataopsfiles.FileDownloadHistory
CREATE TABLE `dataops_file_download_history` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `reason` varchar(255) NOT NULL, `source_workflow` varchar(120) NOT NULL, `ip_address` char(39) NULL, `property_id` bigint NULL, `user_id` bigint NULL, `file_record_id` bigint NOT NULL);

-- dataopsfiles.FileEventLog
CREATE TABLE `dataops_file_event_logs` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `event_type` varchar(80) NOT NULL, `status_from` varchar(30) NOT NULL, `status_to` varchar(30) NOT NULL, `message` longtext NOT NULL, `actor_type` varchar(20) NOT NULL, `payload` json NOT NULL, `actor_user_id` bigint NULL, `file_record_id` bigint NOT NULL);

-- dataopsfiles.FileRecord
CREATE TABLE `dataops_file_records` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `file_name` varchar(255) NOT NULL, `file_type` varchar(60) NOT NULL, `status` varchar(30) NOT NULL, `expected_for_date` date NULL, `source_reference` varchar(120) NOT NULL, `checksum` varchar(140) NOT NULL, `size_bytes` bigint UNSIGNED NOT NULL CHECK (`size_bytes` >= 0), `storage_path` varchar(255) NOT NULL, `received_at` datetime(6) NULL, `validated_at` datetime(6) NULL, `processing_started_at` datetime(6) NULL, `loaded_at` datetime(6) NULL, `failed_at` datetime(6) NULL, `archived_at` datetime(6) NULL, `notes` longtext NOT NULL, `metadata` json NOT NULL, `created_by_id` bigint NULL, `expected_definition_id` bigint NULL, `property_id` bigint NOT NULL, `retrieved_by_id` bigint NULL, `updated_by_id` bigint NULL, `uploaded_by_id` bigint NULL, `source_system_id` bigint NOT NULL, CONSTRAINT `file_record_source_property_name_uniq` UNIQUE (`source_system_id`, `property_id`, `file_name`));

-- dataopsfiles.FileUpload
CREATE TABLE `dataops_file_uploads` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `business_date` date NOT NULL, `file_name` varchar(255) NOT NULL, `size_bytes` bigint UNSIGNED NOT NULL CHECK (`size_bytes` >= 0), `md5` varchar(32) NOT NULL, `stored_path` varchar(500) NOT NULL, `note` varchar(255) NOT NULL, `property_id` bigint NOT NULL, `uploaded_by_id` bigint NULL, `loaded_at` datetime(6) NULL);

-- dataopsfiles.IngestionJob
CREATE TABLE `dataops_ingestion_jobs` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `job_reference` varchar(80) NOT NULL, `status` varchar(20) NOT NULL, `started_at` datetime(6) NULL, `finished_at` datetime(6) NULL, `destination_table` varchar(120) NOT NULL, `processing_duration_seconds` integer UNSIGNED NOT NULL CHECK (`processing_duration_seconds` >= 0), `transformation_summary` longtext NOT NULL, `error_message` longtext NOT NULL, `file_record_id` bigint NOT NULL);

-- dataopsfiles.LoadResult
CREATE TABLE `dataops_load_results` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `status` varchar(20) NOT NULL, `destination_table` varchar(120) NOT NULL, `row_count` integer UNSIGNED NOT NULL CHECK (`row_count` >= 0), `inserted_records` integer UNSIGNED NOT NULL CHECK (`inserted_records` >= 0), `updated_records` integer UNSIGNED NOT NULL CHECK (`updated_records` >= 0), `rejected_records` integer UNSIGNED NOT NULL CHECK (`rejected_records` >= 0), `duplicate_records` integer UNSIGNED NOT NULL CHECK (`duplicate_records` >= 0), `summary` longtext NOT NULL, `file_record_id` bigint NOT NULL UNIQUE);

-- dataopsfiles.ReloadRequest
CREATE TABLE `dataops_reload_requests` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `business_date` date NOT NULL, `message` longtext NOT NULL, `status` varchar(20) NOT NULL, `resolved_at` datetime(6) NULL, `resolution_note` varchar(255) NOT NULL, `property_id` bigint NOT NULL, `requested_by_id` bigint NULL, `resolved_by_id` bigint NULL);

-- dataopsfiles.SourceSystem
CREATE TABLE `dataops_source_systems` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `name` varchar(120) NOT NULL, `slug` varchar(140) NOT NULL UNIQUE, `description` longtext NOT NULL, `connection_type` varchar(60) NOT NULL);

-- dataopsfiles.ValidationResult
CREATE TABLE `dataops_validation_results` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_valid` bool NOT NULL, `warning_count` integer UNSIGNED NOT NULL CHECK (`warning_count` >= 0), `error_count` integer UNSIGNED NOT NULL CHECK (`error_count` >= 0), `summary` longtext NOT NULL, `details` json NOT NULL, `file_record_id` bigint NOT NULL UNIQUE);

-- demos.DemoRun
CREATE TABLE `demo_runs` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `kind` varchar(20) NOT NULL, `status` varchar(20) NOT NULL, `started_at` datetime(6) NOT NULL, `finished_at` datetime(6) NULL, `params` json NOT NULL, `counts` json NOT NULL, `timings` json NOT NULL, `results` json NOT NULL, `message` longtext NOT NULL, `created_by_id` bigint NULL);

-- admin.LogEntry
CREATE TABLE `django_admin_log` (`id` integer AUTO_INCREMENT NOT NULL PRIMARY KEY, `action_time` datetime(6) NOT NULL, `object_id` longtext NULL, `object_repr` varchar(200) NOT NULL, `action_flag` smallint UNSIGNED NOT NULL CHECK (`action_flag` >= 0), `change_message` longtext NOT NULL, `content_type_id` integer NULL, `user_id` bigint NOT NULL);

-- contenttypes.ContentType
CREATE TABLE `django_content_type` (`id` integer AUTO_INCREMENT NOT NULL PRIMARY KEY, `app_label` varchar(100) NOT NULL, `model` varchar(100) NOT NULL);

-- sessions.Session
CREATE TABLE `django_session` (`session_key` varchar(40) NOT NULL PRIMARY KEY, `session_data` longtext NOT NULL, `expire_date` datetime(6) NOT NULL);

-- planningforecast.SystemForecastLine
CREATE TABLE `forecast_system_lines` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `stay_date` date NOT NULL, `market_code` varchar(40) NOT NULL, `segment_code` varchar(60) NOT NULL, `otb_nights` double precision NOT NULL, `otb_revenue` double precision NOT NULL, `nights` double precision NOT NULL, `revenue` double precision NOT NULL, `nights_low` double precision NOT NULL, `nights_high` double precision NOT NULL, `nights_ml` double precision NOT NULL, `nights_pickup` double precision NOT NULL, `ly_nights` double precision NULL, `method` varchar(20) NOT NULL, `segment_id` bigint NULL, `run_id` bigint NOT NULL);

-- planningforecast.SystemForecastRun
CREATE TABLE `forecast_system_runs` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `as_of` date NOT NULL, `horizon_days` smallint UNSIGNED NOT NULL CHECK (`horizon_days` >= 0), `status` varchar(10) NOT NULL, `is_latest` bool NOT NULL, `currency` varchar(3) NOT NULL, `methods` json NOT NULL, `metrics` json NOT NULL, `importance` json NOT NULL, `info` json NOT NULL, `message` longtext NOT NULL, `created_at` datetime(6) NOT NULL, `finished_at` datetime(6) NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL);

-- profilecore.JobTitle
CREATE TABLE `job_titles` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `name` varchar(120) NOT NULL UNIQUE, `department` varchar(80) NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `is_active` bool NOT NULL);

-- notificationsinbox.Notification
CREATE TABLE `notifications` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `title` varchar(140) NOT NULL, `message` longtext NOT NULL, `level` varchar(20) NOT NULL, `link_url` varchar(255) NOT NULL, `read_at` datetime(6) NULL, `recipient_id` bigint NOT NULL);

-- propertycore.Organization
CREATE TABLE `organizations` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `name` varchar(120) NOT NULL, `slug` varchar(140) NOT NULL UNIQUE, `description` longtext NOT NULL, `code` varchar(40) NOT NULL UNIQUE, `business_type` varchar(40) NOT NULL, `headquarters_city` varchar(80) NOT NULL, `headquarters_country` varchar(80) NOT NULL, `mapping_template_id` bigint NULL, `legal_name` varchar(200) NOT NULL, `registration_number` varchar(80) NOT NULL, `tax_number` varchar(80) NOT NULL, `owner_name` varchar(160) NOT NULL, `signatory_name` varchar(160) NOT NULL, `signatory_title` varchar(120) NOT NULL, `signatory_email` varchar(254) NOT NULL, `signatory_phone` varchar(40) NOT NULL, `contact_email` varchar(254) NOT NULL, `contact_phone` varchar(40) NOT NULL, `address` longtext NOT NULL);

-- propertycore.Portfolio
CREATE TABLE `portfolios` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `name` varchar(120) NOT NULL, `description` varchar(255) NOT NULL, `is_shared` bool NOT NULL, `organization_id` bigint NOT NULL, `owner_id` bigint NOT NULL, CONSTRAINT `portfolio_owner_name_uniq` UNIQUE (`owner_id`, `name`));
CREATE TABLE `portfolios_properties` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `portfolio_id` bigint NOT NULL, `property_id` bigint NOT NULL);

-- powerbiembedded.PropertyReportGroupSubscription
CREATE TABLE `powerbi_property_report_group_subscriptions` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `starts_on` date NULL, `ends_on` date NULL, `notes` varchar(255) NOT NULL, `property_id` bigint NOT NULL, `report_group_id` bigint NOT NULL, CONSTRAINT `property_report_group_uniq` UNIQUE (`property_id`, `report_group_id`));

-- powerbiembedded.ReportGroup
CREATE TABLE `powerbi_report_groups` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `name` varchar(120) NOT NULL, `slug` varchar(140) NOT NULL UNIQUE, `description` longtext NOT NULL, `icon` varchar(40) NOT NULL, `color` varchar(100) NULL, `category` varchar(80) NOT NULL, `visibility_flags` varchar(255) NOT NULL);

-- powerbiembedded.ReportViewAuditLog
CREATE TABLE `powerbi_report_view_audit_logs` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `success` bool NOT NULL, `detail` varchar(255) NOT NULL, `ip_address` char(39) NULL, `user_agent` varchar(255) NOT NULL, `property_id` bigint NULL, `report_id` bigint NOT NULL, `user_id` bigint NULL);

-- powerbiembedded.PowerBIReport
CREATE TABLE `powerbi_reports` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `name` varchar(140) NOT NULL, `slug` varchar(160) NOT NULL UNIQUE, `description` longtext NOT NULL, `powerbi_report_id` varchar(120) NOT NULL, `workspace_id` varchar(120) NOT NULL, `dataset_id` varchar(120) NOT NULL, `embed_url` varchar(200) NOT NULL, `thumbnail_url` varchar(200) NOT NULL, `allowed_roles` varchar(255) NOT NULL, `feature_flag` varchar(80) NOT NULL, `last_synced_at` datetime(6) NULL, `created_by_id` bigint NULL, `updated_by_id` bigint NULL, `report_group_id` bigint NOT NULL);

-- profilecore.Profile
CREATE TABLE `profiles` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `avatar` varchar(100) NULL, `timezone` varchar(80) NOT NULL, `theme_preference` varchar(20) NOT NULL, `locale` varchar(20) NOT NULL, `bio` longtext NOT NULL, `receive_email_notifications` bool NOT NULL, `receive_product_announcements` bool NOT NULL, `user_id` bigint NOT NULL UNIQUE);

-- propertycore.Property
CREATE TABLE `properties` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `name` varchar(120) NOT NULL, `slug` varchar(140) NOT NULL UNIQUE, `code` varchar(40) NOT NULL UNIQUE, `resort` varchar(40) NOT NULL UNIQUE, `property_type` varchar(40) NOT NULL, `city` varchar(80) NOT NULL, `country` varchar(80) NOT NULL, `currency` varchar(10) NOT NULL, `timezone` varchar(80) NOT NULL, `total_rooms` integer UNSIGNED NOT NULL CHECK (`total_rooms` >= 0), `organization_id` bigint NOT NULL, `cluster_id` bigint NULL);

-- propertycore.PropertyAttributeValue
CREATE TABLE `property_attribute_values` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `value` varchar(255) NOT NULL, `attribute_id` bigint NOT NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, CONSTRAINT `property_attribute_value_uniq` UNIQUE (`property_id`, `attribute_id`));

-- propertycore.PropertyAttribute
CREATE TABLE `property_attributes` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `key` varchar(60) NOT NULL, `label` varchar(120) NOT NULL, `description` varchar(255) NOT NULL, `data_type` varchar(20) NOT NULL, `choices` json NOT NULL, `opera_column` varchar(40) NOT NULL, `is_filterable` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `organization_id` bigint NOT NULL, CONSTRAINT `property_attribute_org_key_uniq` UNIQUE (`organization_id`, `key`));

-- coresecurity.SecurityEvent
CREATE TABLE `security_events` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `category` varchar(80) NOT NULL, `event_type` varchar(120) NOT NULL, `severity` varchar(20) NOT NULL, `object_repr` varchar(255) NOT NULL, `ip_address` char(39) NULL, `details` json NOT NULL, `property_id` bigint NULL, `user_id` bigint NULL);

-- settingsmappings.BookingSourceDetail
CREATE TABLE `settings_booking_source_details` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(160) NULL, `description` varchar(160) NULL, `notes` longtext NULL, `effective_from` date NULL, `effective_to` date NULL, `is_review_required` bool NOT NULL, `metadata` json NOT NULL, `synced_at` datetime(6) NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `source_system_id` bigint NULL, `updated_by_id` bigint NULL, `mapping_id` bigint NULL, CONSTRAINT `bookingsourcedetail_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.BookingSourceCategory
CREATE TABLE `settings_booking_sources_categories` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `description` longtext NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, `group_id` bigint NOT NULL, CONSTRAINT `bookingsourcecategory_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.BookingSourceGroup
CREATE TABLE `settings_booking_sources_groups` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `color` varchar(140) NULL, `icon` varchar(140) NULL, `image` varchar(100) NULL, `description` longtext NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, CONSTRAINT `bookingsourcegroup_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.BookingSourceMapping
CREATE TABLE `settings_booking_sources_mappings` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `color` varchar(140) NULL, `icon` varchar(140) NULL, `image` varchar(100) NULL, `description` longtext NULL, `category_id` bigint NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, CONSTRAINT `bookingsourcemapping_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.CompanyCategory
CREATE TABLE `settings_companies_categories` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `description` longtext NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, `group_id` bigint NOT NULL, CONSTRAINT `companycategory_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.CompanyGroup
CREATE TABLE `settings_companies_groups` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `color` varchar(140) NULL, `icon` varchar(140) NULL, `image` varchar(100) NULL, `description` longtext NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, CONSTRAINT `companygroup_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.CompanyMapping
CREATE TABLE `settings_companies_mappings` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `color` varchar(140) NULL, `icon` varchar(140) NULL, `image` varchar(100) NULL, `description` longtext NULL, `category_id` bigint NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, CONSTRAINT `companymapping_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.CompanyDetail
CREATE TABLE `settings_company_details` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(160) NULL, `description` varchar(160) NULL, `notes` longtext NULL, `effective_from` date NULL, `effective_to` date NULL, `is_review_required` bool NOT NULL, `metadata` json NOT NULL, `synced_at` datetime(6) NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `source_system_id` bigint NULL, `updated_by_id` bigint NULL, `mapping_id` bigint NULL, CONSTRAINT `companydetail_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.CompetitorDetail
CREATE TABLE `settings_competitor_details` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(160) NULL, `description` varchar(160) NULL, `notes` longtext NULL, `effective_from` date NULL, `effective_to` date NULL, `is_review_required` bool NOT NULL, `metadata` json NOT NULL, `synced_at` datetime(6) NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `source_system_id` bigint NULL, `updated_by_id` bigint NULL, `mapping_id` bigint NULL, CONSTRAINT `competitordetail_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.CompetitorCategory
CREATE TABLE `settings_competitors_categories` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `description` longtext NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, `group_id` bigint NOT NULL, CONSTRAINT `competitorcategory_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.CompetitorGroup
CREATE TABLE `settings_competitors_groups` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `color` varchar(140) NULL, `icon` varchar(140) NULL, `image` varchar(100) NULL, `description` longtext NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, CONSTRAINT `competitorgroup_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.CompetitorMapping
CREATE TABLE `settings_competitors_mappings` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `color` varchar(140) NULL, `icon` varchar(140) NULL, `image` varchar(100) NULL, `description` longtext NULL, `category_id` bigint NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, CONSTRAINT `competitormapping_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.DayOfWeekGroup
CREATE TABLE `settings_day_of_week_groups` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `color` varchar(140) NULL, `icon` varchar(140) NULL, `image` varchar(100) NULL, `description` longtext NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, CONSTRAINT `dayofweekgroup_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.DayOfWeekMapping
CREATE TABLE `settings_day_of_week_mappings` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(160) NULL, `description` varchar(160) NULL, `notes` longtext NULL, `effective_from` date NULL, `effective_to` date NULL, `is_review_required` bool NOT NULL, `metadata` json NOT NULL, `synced_at` datetime(6) NULL, `created_by_id` bigint NULL, `group_id` bigint NULL, `property_id` bigint NOT NULL, `source_system_id` bigint NULL, `updated_by_id` bigint NULL, CONSTRAINT `dayofweekmapping_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.EventDetail
CREATE TABLE `settings_event_details` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(160) NULL, `description` varchar(160) NULL, `notes` longtext NULL, `effective_from` date NULL, `effective_to` date NULL, `is_review_required` bool NOT NULL, `metadata` json NOT NULL, `synced_at` datetime(6) NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `source_system_id` bigint NULL, `updated_by_id` bigint NULL, `mapping_id` bigint NULL, CONSTRAINT `eventdetail_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.EventCategory
CREATE TABLE `settings_events_categories` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `color` varchar(140) NULL, `icon` varchar(140) NULL, `image` varchar(100) NULL, `description` longtext NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, CONSTRAINT `eventcategory_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.EventMapping
CREATE TABLE `settings_events_mappings` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `color` varchar(140) NULL, `icon` varchar(140) NULL, `image` varchar(100) NULL, `description` longtext NULL, `created_by_id` bigint NULL, `group_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, CONSTRAINT `eventmapping_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.GuestCountryCategory
CREATE TABLE `settings_guest_countries_categories` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `description` longtext NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, `group_id` bigint NOT NULL, CONSTRAINT `guestcountrycategory_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.GuestCountryGroup
CREATE TABLE `settings_guest_countries_groups` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `color` varchar(140) NULL, `icon` varchar(140) NULL, `image` varchar(100) NULL, `description` longtext NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, CONSTRAINT `guestcountrygroup_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.GuestCountryMapping
CREATE TABLE `settings_guest_countries_mappings` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `color` varchar(140) NULL, `icon` varchar(140) NULL, `image` varchar(100) NULL, `description` longtext NULL, `category_id` bigint NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, CONSTRAINT `guestcountrymapping_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.GuestCountryDetail
CREATE TABLE `settings_guest_country_details` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(160) NULL, `description` varchar(160) NULL, `notes` longtext NULL, `effective_from` date NULL, `effective_to` date NULL, `is_review_required` bool NOT NULL, `metadata` json NOT NULL, `synced_at` datetime(6) NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `source_system_id` bigint NULL, `updated_by_id` bigint NULL, `mapping_id` bigint NULL, CONSTRAINT `guestcountrydetail_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.LoyaltyCategory
CREATE TABLE `settings_loyalties_categories` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `description` longtext NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, `group_id` bigint NOT NULL, CONSTRAINT `loyaltycategory_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.LoyaltyGroup
CREATE TABLE `settings_loyalties_groups` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `color` varchar(140) NULL, `icon` varchar(140) NULL, `image` varchar(100) NULL, `description` longtext NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, CONSTRAINT `loyaltygroup_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.LoyaltyMapping
CREATE TABLE `settings_loyalties_mappings` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `color` varchar(140) NULL, `icon` varchar(140) NULL, `image` varchar(100) NULL, `description` longtext NULL, `category_id` bigint NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, CONSTRAINT `loyaltymapping_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.LoyaltyDetail
CREATE TABLE `settings_loyalty_details` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(160) NULL, `description` varchar(160) NULL, `notes` longtext NULL, `effective_from` date NULL, `effective_to` date NULL, `is_review_required` bool NOT NULL, `metadata` json NOT NULL, `synced_at` datetime(6) NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `source_system_id` bigint NULL, `updated_by_id` bigint NULL, `mapping_id` bigint NULL, CONSTRAINT `loyaltydetail_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.OperaSyncState
CREATE TABLE `settings_opera_sync_state` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `synced_at` datetime(6) NOT NULL, `loaded_at` datetime(6) NULL, `new_codes` integer UNSIGNED NOT NULL CHECK (`new_codes` >= 0), `property_id` bigint NOT NULL UNIQUE);

-- settingsmappings.OriginDetail
CREATE TABLE `settings_origin_details` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(160) NULL, `description` varchar(160) NULL, `notes` longtext NULL, `effective_from` date NULL, `effective_to` date NULL, `is_review_required` bool NOT NULL, `metadata` json NOT NULL, `synced_at` datetime(6) NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `source_system_id` bigint NULL, `updated_by_id` bigint NULL, `mapping_id` bigint NULL, CONSTRAINT `origindetail_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.OriginCategory
CREATE TABLE `settings_origins_categories` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `description` longtext NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, `group_id` bigint NOT NULL, CONSTRAINT `origincategory_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.OriginGroup
CREATE TABLE `settings_origins_groups` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `color` varchar(140) NULL, `icon` varchar(140) NULL, `image` varchar(100) NULL, `description` longtext NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, CONSTRAINT `origingroup_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.OriginMapping
CREATE TABLE `settings_origins_mappings` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `color` varchar(140) NULL, `icon` varchar(140) NULL, `image` varchar(100) NULL, `description` longtext NULL, `category_id` bigint NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, CONSTRAINT `originmapping_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.PackageDetail
CREATE TABLE `settings_package_details` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(160) NULL, `description` varchar(160) NULL, `notes` longtext NULL, `effective_from` date NULL, `effective_to` date NULL, `is_review_required` bool NOT NULL, `metadata` json NOT NULL, `synced_at` datetime(6) NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `source_system_id` bigint NULL, `updated_by_id` bigint NULL, `mapping_id` bigint NULL, CONSTRAINT `packagedetail_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.PackageCategory
CREATE TABLE `settings_packages_categories` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `description` longtext NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, `group_id` bigint NOT NULL, CONSTRAINT `packagecategory_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.PackageGroup
CREATE TABLE `settings_packages_groups` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `color` varchar(140) NULL, `icon` varchar(140) NULL, `image` varchar(100) NULL, `description` longtext NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, CONSTRAINT `packagegroup_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.PackageMapping
CREATE TABLE `settings_packages_mappings` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `color` varchar(140) NULL, `icon` varchar(140) NULL, `image` varchar(100) NULL, `description` longtext NULL, `category_id` bigint NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, CONSTRAINT `packagemapping_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.RateCodeDetail
CREATE TABLE `settings_rate_code_details` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(160) NULL, `description` varchar(160) NULL, `notes` longtext NULL, `effective_from` date NULL, `effective_to` date NULL, `is_review_required` bool NOT NULL, `metadata` json NOT NULL, `synced_at` datetime(6) NULL, `created_by_id` bigint NULL, `origin_id` bigint NULL, `property_id` bigint NOT NULL, `source_system_id` bigint NULL, `updated_by_id` bigint NULL, `mapping_id` bigint NULL, CONSTRAINT `ratecodedetail_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.RevenueTypeDetail
CREATE TABLE `settings_revenue_type_details` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(160) NULL, `description` varchar(160) NULL, `notes` longtext NULL, `effective_from` date NULL, `effective_to` date NULL, `is_review_required` bool NOT NULL, `metadata` json NOT NULL, `synced_at` datetime(6) NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `source_system_id` bigint NULL, `updated_by_id` bigint NULL, `mapping_id` bigint NULL, CONSTRAINT `revenuetypedetail_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.RevenueTypeCategory
CREATE TABLE `settings_revenue_types_categories` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `color` varchar(140) NULL, `icon` varchar(140) NULL, `image` varchar(100) NULL, `description` longtext NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, CONSTRAINT `revenuetypecategory_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.RevenueTypeMapping
CREATE TABLE `settings_revenue_types_mappings` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `color` varchar(140) NULL, `icon` varchar(140) NULL, `image` varchar(100) NULL, `description` longtext NULL, `created_by_id` bigint NULL, `group_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, CONSTRAINT `revenuetypemapping_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.RoomTypeDetail
CREATE TABLE `settings_room_type_details` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(160) NULL, `description` varchar(160) NULL, `notes` longtext NULL, `effective_from` date NULL, `effective_to` date NULL, `is_review_required` bool NOT NULL, `metadata` json NOT NULL, `synced_at` datetime(6) NULL, `room_category` integer UNSIGNED NULL CHECK (`room_category` >= 0), `room_class` varchar(120) NULL, `number_of_rooms` integer UNSIGNED NULL CHECK (`number_of_rooms` >= 0), `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `source_system_id` bigint NULL, `updated_by_id` bigint NULL, `mapping_id` bigint NULL, CONSTRAINT `roomtypedetail_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.RoomTypeCategory
CREATE TABLE `settings_room_types_categories` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `description` longtext NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, `group_id` bigint NOT NULL, CONSTRAINT `roomtypecategory_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.RoomTypeGroup
CREATE TABLE `settings_room_types_groups` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `color` varchar(140) NULL, `icon` varchar(140) NULL, `image` varchar(100) NULL, `description` longtext NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, CONSTRAINT `roomtypegroup_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.RoomTypeMapping
CREATE TABLE `settings_room_types_mappings` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `color` varchar(140) NULL, `icon` varchar(140) NULL, `image` varchar(100) NULL, `description` longtext NULL, `category_id` bigint NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, CONSTRAINT `roomtypemapping_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.SegmentCategory
CREATE TABLE `settings_segment_categories` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `color` varchar(140) NULL, `icon` varchar(140) NULL, `image` varchar(100) NULL, `description` longtext NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, `group_id` bigint NOT NULL, CONSTRAINT `segmentcategory_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.SegmentDetail
CREATE TABLE `settings_segment_details` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(160) NULL, `description` varchar(160) NULL, `notes` longtext NULL, `effective_from` date NULL, `effective_to` date NULL, `is_review_required` bool NOT NULL, `metadata` json NOT NULL, `synced_at` datetime(6) NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `source_system_id` bigint NULL, `updated_by_id` bigint NULL, `mapping_id` bigint NULL, CONSTRAINT `segmentdetail_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.SegmentGroup
CREATE TABLE `settings_segment_groups` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `color` varchar(140) NULL, `icon` varchar(140) NULL, `image` varchar(100) NULL, `description` longtext NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, CONSTRAINT `segmentgroup_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.SegmentMapping
CREATE TABLE `settings_segments` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `color` varchar(140) NULL, `icon` varchar(140) NULL, `image` varchar(100) NULL, `description` longtext NULL, `category_id` bigint NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, CONSTRAINT `segmentmapping_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.SourceDetail
CREATE TABLE `settings_source_details` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(160) NULL, `description` varchar(160) NULL, `notes` longtext NULL, `effective_from` date NULL, `effective_to` date NULL, `is_review_required` bool NOT NULL, `metadata` json NOT NULL, `synced_at` datetime(6) NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `source_system_id` bigint NULL, `updated_by_id` bigint NULL, `mapping_id` bigint NULL, CONSTRAINT `sourcedetail_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.SourceCategory
CREATE TABLE `settings_sources_categories` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `description` longtext NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, `group_id` bigint NOT NULL, CONSTRAINT `sourcecategory_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.SourceGroup
CREATE TABLE `settings_sources_groups` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `color` varchar(140) NULL, `icon` varchar(140) NULL, `image` varchar(100) NULL, `description` longtext NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, CONSTRAINT `sourcegroup_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.SourceMapping
CREATE TABLE `settings_sources_mappings` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `color` varchar(140) NULL, `icon` varchar(140) NULL, `image` varchar(100) NULL, `description` longtext NULL, `category_id` bigint NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, CONSTRAINT `sourcemapping_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.SpecialDayDetail
CREATE TABLE `settings_special_day_details` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(160) NULL, `description` varchar(160) NULL, `notes` longtext NULL, `effective_from` date NULL, `effective_to` date NULL, `is_review_required` bool NOT NULL, `metadata` json NOT NULL, `synced_at` datetime(6) NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `source_system_id` bigint NULL, `updated_by_id` bigint NULL, `mapping_id` bigint NULL, CONSTRAINT `specialdaydetail_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.SpecialDayCategory
CREATE TABLE `settings_special_days_categories` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `color` varchar(140) NULL, `icon` varchar(140) NULL, `image` varchar(100) NULL, `description` longtext NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, CONSTRAINT `specialdaycategory_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.SpecialDayMapping
CREATE TABLE `settings_special_days_mappings` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `color` varchar(140) NULL, `icon` varchar(140) NULL, `image` varchar(100) NULL, `description` longtext NULL, `created_by_id` bigint NULL, `group_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, CONSTRAINT `specialdaymapping_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.SpecialEventDetail
CREATE TABLE `settings_special_event_details` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(160) NULL, `description` varchar(160) NULL, `notes` longtext NULL, `effective_from` date NULL, `effective_to` date NULL, `is_review_required` bool NOT NULL, `metadata` json NOT NULL, `synced_at` datetime(6) NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `source_system_id` bigint NULL, `updated_by_id` bigint NULL, `mapping_id` bigint NULL, CONSTRAINT `specialeventdetail_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.SpecialEventCategory
CREATE TABLE `settings_special_events_categories` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `color` varchar(140) NULL, `icon` varchar(140) NULL, `image` varchar(100) NULL, `description` longtext NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, CONSTRAINT `specialeventcategory_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.SpecialEventMapping
CREATE TABLE `settings_special_events_mappings` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `color` varchar(140) NULL, `icon` varchar(140) NULL, `image` varchar(100) NULL, `description` longtext NULL, `created_by_id` bigint NULL, `group_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, CONSTRAINT `specialeventmapping_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.TransactionCodeDetail
CREATE TABLE `settings_transaction_code_details` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(160) NULL, `description` varchar(160) NULL, `notes` longtext NULL, `effective_from` date NULL, `effective_to` date NULL, `is_review_required` bool NOT NULL, `metadata` json NOT NULL, `synced_at` datetime(6) NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `source_system_id` bigint NULL, `updated_by_id` bigint NULL, `mapping_id` bigint NULL, CONSTRAINT `transactioncodedetail_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.TransactionCodeCategory
CREATE TABLE `settings_transaction_codes_categories` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `color` varchar(140) NULL, `icon` varchar(140) NULL, `image` varchar(100) NULL, `description` longtext NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, CONSTRAINT `transactioncodecategory_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.TransactionCodeMapping
CREATE TABLE `settings_transaction_codes_mappings` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `color` varchar(140) NULL, `icon` varchar(140) NULL, `image` varchar(100) NULL, `description` longtext NULL, `created_by_id` bigint NULL, `group_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, CONSTRAINT `transactioncodemapping_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.TravelAgentDetail
CREATE TABLE `settings_travel_agent_details` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(160) NULL, `description` varchar(160) NULL, `notes` longtext NULL, `effective_from` date NULL, `effective_to` date NULL, `is_review_required` bool NOT NULL, `metadata` json NOT NULL, `synced_at` datetime(6) NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `source_system_id` bigint NULL, `updated_by_id` bigint NULL, `mapping_id` bigint NULL, CONSTRAINT `travelagentdetail_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.TravelAgentCategory
CREATE TABLE `settings_travel_agents_categories` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `description` longtext NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, `group_id` bigint NOT NULL, CONSTRAINT `travelagentcategory_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.TravelAgentGroup
CREATE TABLE `settings_travel_agents_groups` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `color` varchar(140) NULL, `icon` varchar(140) NULL, `image` varchar(100) NULL, `description` longtext NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, CONSTRAINT `travelagentgroup_property_code_uniq` UNIQUE (`property_id`, `code`));

-- settingsmappings.TravelAgentMapping
CREATE TABLE `settings_travel_agents_mappings` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `sort_order` integer UNSIGNED NOT NULL CHECK (`sort_order` >= 0), `code` varchar(80) NOT NULL, `name` varchar(140) NOT NULL, `color` varchar(140) NULL, `icon` varchar(140) NULL, `image` varchar(100) NULL, `description` longtext NULL, `category_id` bigint NULL, `created_by_id` bigint NULL, `property_id` bigint NOT NULL, `updated_by_id` bigint NULL, CONSTRAINT `travelagentmapping_property_code_uniq` UNIQUE (`property_id`, `code`));

-- siteinfo.SiteInformation
CREATE TABLE `site_information` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `site_name` varchar(80) NOT NULL, `slogan` varchar(120) NOT NULL, `company_name` varchar(160) NOT NULL, `logo` varchar(100) NOT NULL, `logo_dark` varchar(100) NOT NULL, `favicon` varchar(100) NOT NULL, `login_headline` varchar(200) NOT NULL, `login_intro` longtext NOT NULL, `sign_in_title` varchar(80) NOT NULL, `sign_in_text` varchar(255) NOT NULL, `support_email` varchar(254) NOT NULL, `security_notice` longtext NOT NULL, `legal_notice` longtext NOT NULL, `monitoring_notice` longtext NOT NULL, `copyright_start_year` smallint UNSIGNED NULL CHECK (`copyright_start_year` >= 0), `copyright_text` varchar(160) NOT NULL, `privacy_url` varchar(200) NOT NULL, `terms_url` varchar(200) NOT NULL, `updated_at` datetime(6) NOT NULL, `privacy_text` longtext NOT NULL, `terms_text` longtext NOT NULL);

-- token_blacklist.BlacklistedToken
CREATE TABLE `token_blacklist_blacklistedtoken` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `blacklisted_at` datetime(6) NOT NULL, `token_id` bigint NOT NULL UNIQUE);

-- token_blacklist.OutstandingToken
CREATE TABLE `token_blacklist_outstandingtoken` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `token` longtext NOT NULL, `created_at` datetime(6) NULL, `expires_at` datetime(6) NOT NULL, `user_id` bigint NULL, `jti` varchar(255) NOT NULL UNIQUE);

-- usercore.UserClusterAccess
CREATE TABLE `user_cluster_access` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `assigned_by_id` bigint NULL, `cluster_id` bigint NOT NULL, `user_id` bigint NOT NULL, CONSTRAINT `user_cluster_access_uniq` UNIQUE (`user_id`, `cluster_id`));

-- usercore.UserOrganizationAccess
CREATE TABLE `user_organization_access` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `assigned_by_id` bigint NULL, `organization_id` bigint NOT NULL, `user_id` bigint NOT NULL, CONSTRAINT `user_organization_access_uniq` UNIQUE (`user_id`, `organization_id`));

-- usercore.UserPropertyAccess
CREATE TABLE `user_property_access` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `created_at` datetime(6) NOT NULL, `updated_at` datetime(6) NOT NULL, `is_active` bool NOT NULL, `is_primary` bool NOT NULL, `notes` varchar(255) NOT NULL, `assigned_by_id` bigint NULL, `property_id` bigint NOT NULL, `user_id` bigint NOT NULL, CONSTRAINT `user_property_access_uniq` UNIQUE (`user_id`, `property_id`));

-- usercore.User
CREATE TABLE `users` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `password` varchar(128) NOT NULL, `last_login` datetime(6) NULL, `is_superuser` bool NOT NULL, `username` varchar(150) NOT NULL UNIQUE, `first_name` varchar(150) NOT NULL, `last_name` varchar(150) NOT NULL, `is_staff` bool NOT NULL, `is_active` bool NOT NULL, `date_joined` datetime(6) NOT NULL, `email` varchar(254) NOT NULL UNIQUE, `phone_number` varchar(40) NOT NULL, `job_title` varchar(120) NOT NULL, `display_name` varchar(150) NOT NULL, `preferences` json NOT NULL);
CREATE TABLE `users_groups` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `user_id` bigint NOT NULL, `group_id` integer NOT NULL);
CREATE TABLE `users_user_permissions` (`id` bigint AUTO_INCREMENT NOT NULL PRIMARY KEY, `user_id` bigint NOT NULL, `permission_id` integer NOT NULL);

-- foreign keys and remaining indexes
ALTER TABLE `analytics_property_daily_metrics` ADD CONSTRAINT `analytics_property_d_property_id_afe0bd95_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
CREATE INDEX `analytics_property_daily_metrics_metric_date_885f27d9` ON `analytics_property_daily_metrics` (`metric_date`);
ALTER TABLE `announcement_acknowledgements` ADD CONSTRAINT `announcement_acknowl_announcement_id_eae429bf_fk_announcem` FOREIGN KEY (`announcement_id`) REFERENCES `announcements` (`id`);
ALTER TABLE `announcement_acknowledgements` ADD CONSTRAINT `announcement_acknowledgements_user_id_1a1ef4e1_fk_users_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`);
ALTER TABLE `announcements` ADD CONSTRAINT `announcements_created_by_id_191f571f_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `announcements` ADD CONSTRAINT `announcements_updated_by_id_db1348f7_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `announcements_is_active_2aa54d51` ON `announcements` (`is_active`);
ALTER TABLE `announcements_properties` ADD CONSTRAINT `announcements_properties_announcement_id_property_ce81a3e5_uniq` UNIQUE (`announcement_id`, `property_id`);
ALTER TABLE `announcements_properties` ADD CONSTRAINT `announcements_proper_announcement_id_27937617_fk_announcem` FOREIGN KEY (`announcement_id`) REFERENCES `announcements` (`id`);
ALTER TABLE `announcements_properties` ADD CONSTRAINT `announcements_properties_property_id_ce9061dd_fk_properties_id` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `announcements_clusters` ADD CONSTRAINT `announcements_clusters_announcement_id_cluster_id_e18f2e2d_uniq` UNIQUE (`announcement_id`, `cluster_id`);
ALTER TABLE `announcements_clusters` ADD CONSTRAINT `announcements_cluste_announcement_id_4804c4b4_fk_announcem` FOREIGN KEY (`announcement_id`) REFERENCES `announcements` (`id`);
ALTER TABLE `announcements_clusters` ADD CONSTRAINT `announcements_clusters_cluster_id_c5c26f4b_fk_clusters_id` FOREIGN KEY (`cluster_id`) REFERENCES `clusters` (`id`);
ALTER TABLE `announcements_organizations` ADD CONSTRAINT `announcements_organizati_announcement_id_organiza_ecba1d74_uniq` UNIQUE (`announcement_id`, `organization_id`);
ALTER TABLE `announcements_organizations` ADD CONSTRAINT `announcements_organi_announcement_id_e9539ddc_fk_announcem` FOREIGN KEY (`announcement_id`) REFERENCES `announcements` (`id`);
ALTER TABLE `announcements_organizations` ADD CONSTRAINT `announcements_organi_organization_id_0004c66d_fk_organizat` FOREIGN KEY (`organization_id`) REFERENCES `organizations` (`id`);
ALTER TABLE `auth_group_permissions` ADD CONSTRAINT `auth_group_permissions_group_id_permission_id_0cd325b0_uniq` UNIQUE (`group_id`, `permission_id`);
ALTER TABLE `auth_group_permissions` ADD CONSTRAINT `auth_group_permissions_group_id_b120cbf9_fk_auth_group_id` FOREIGN KEY (`group_id`) REFERENCES `auth_group` (`id`);
ALTER TABLE `auth_group_permissions` ADD CONSTRAINT `auth_group_permissio_permission_id_84c5c92e_fk_auth_perm` FOREIGN KEY (`permission_id`) REFERENCES `auth_permission` (`id`);
ALTER TABLE `auth_permission` ADD CONSTRAINT `auth_permission_content_type_id_codename_01ab375a_uniq` UNIQUE (`content_type_id`, `codename`);
ALTER TABLE `auth_permission` ADD CONSTRAINT `auth_permission_content_type_id_2f476e4b_fk_django_co` FOREIGN KEY (`content_type_id`) REFERENCES `django_content_type` (`id`);
ALTER TABLE `background_jobs` ADD CONSTRAINT `background_jobs_created_by_id_4a0e1a42_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `background_jobs_status_idx` ON `background_jobs` (`status`, `created_at`);
ALTER TABLE `budget_lines` ADD CONSTRAINT `budget_lines_property_id_e393d72f_fk_properties_id` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `budget_lines` ADD CONSTRAINT `budget_lines_segment_id_51481bba_fk_settings_segments_id` FOREIGN KEY (`segment_id`) REFERENCES `settings_segments` (`id`);
ALTER TABLE `budget_lines` ADD CONSTRAINT `budget_lines_updated_by_id_163e4c4f_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `budget_lines` ADD CONSTRAINT `budget_lines_upload_id_86a262af_fk_budget_uploads_id` FOREIGN KEY (`upload_id`) REFERENCES `budget_uploads` (`id`);
ALTER TABLE `budget_lines` ADD CONSTRAINT `budget_lines_version_id_55dcef05_fk_budget_versions_id` FOREIGN KEY (`version_id`) REFERENCES `budget_versions` (`id`);
CREATE INDEX `budget_line_version_4ab31f_idx` ON `budget_lines` (`version_id`, `property_id`, `period`);
ALTER TABLE `budget_phasing` ADD CONSTRAINT `budget_phasing_property_id_4715b175_fk_properties_id` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `budget_phasing` ADD CONSTRAINT `budget_phasing_updated_by_id_4b87934e_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `budget_phasing` ADD CONSTRAINT `budget_phasing_version_id_ccde3d07_fk_budget_versions_id` FOREIGN KEY (`version_id`) REFERENCES `budget_versions` (`id`);
ALTER TABLE `budget_uploads` ADD CONSTRAINT `budget_uploads_uploaded_by_id_344f46e3_fk_users_id` FOREIGN KEY (`uploaded_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `budget_uploads` ADD CONSTRAINT `budget_uploads_version_id_3257c738_fk_budget_versions_id` FOREIGN KEY (`version_id`) REFERENCES `budget_versions` (`id`);
ALTER TABLE `budget_versions` ADD CONSTRAINT `budget_versions_approved_by_id_86521fd9_fk_users_id` FOREIGN KEY (`approved_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `budget_versions` ADD CONSTRAINT `budget_versions_based_on_id_78682ba3_fk_budget_versions_id` FOREIGN KEY (`based_on_id`) REFERENCES `budget_versions` (`id`);
ALTER TABLE `budget_versions` ADD CONSTRAINT `budget_versions_created_by_id_be650708_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `budget_versions` ADD CONSTRAINT `budget_versions_organization_id_d192dee5_fk_organizations_id` FOREIGN KEY (`organization_id`) REFERENCES `organizations` (`id`);
ALTER TABLE `budget_versions` ADD CONSTRAINT `budget_versions_updated_by_id_19b4ac34_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `budget_versions` ADD CONSTRAINT `budget_versions_cluster_id_0fb532da_fk_clusters_id` FOREIGN KEY (`cluster_id`) REFERENCES `clusters` (`id`);
ALTER TABLE `budget_versions` ADD CONSTRAINT `budget_versions_single_property_id_40e7c0c4_fk_properties_id` FOREIGN KEY (`single_property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `budget_versions` ADD CONSTRAINT `budget_versions_reviewed_by_id_17d63df2_fk_users_id` FOREIGN KEY (`reviewed_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `budget_versions` ADD CONSTRAINT `budget_versions_submitted_by_id_62613dda_fk_users_id` FOREIGN KEY (`submitted_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `budget_versions_kind_d1aa40bc` ON `budget_versions` (`kind`);
ALTER TABLE `clusters` ADD CONSTRAINT `clusters_organization_id_324d2c8a_fk_organizations_id` FOREIGN KEY (`organization_id`) REFERENCES `organizations` (`id`);
CREATE INDEX `clusters_is_active_22818b6b` ON `clusters` (`is_active`);
ALTER TABLE `dataops_expected_file_definitions` ADD CONSTRAINT `dataops_expected_file_created_by_id_d0083dc5_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `dataops_expected_file_definitions` ADD CONSTRAINT `dataops_expected_fil_property_id_e1e16e47_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `dataops_expected_file_definitions` ADD CONSTRAINT `dataops_expected_file_updated_by_id_1fa0d6b0_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `dataops_expected_file_definitions` ADD CONSTRAINT `dataops_expected_fil_source_system_id_af136877_fk_dataops_s` FOREIGN KEY (`source_system_id`) REFERENCES `dataops_source_systems` (`id`);
CREATE INDEX `dataops_expected_file_definitions_is_active_3de71dba` ON `dataops_expected_file_definitions` (`is_active`);
ALTER TABLE `dataops_file_download_history` ADD CONSTRAINT `dataops_file_downloa_property_id_6c2b6b60_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `dataops_file_download_history` ADD CONSTRAINT `dataops_file_download_history_user_id_afee3654_fk_users_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`);
ALTER TABLE `dataops_file_download_history` ADD CONSTRAINT `dataops_file_downloa_file_record_id_4e9c852d_fk_dataops_f` FOREIGN KEY (`file_record_id`) REFERENCES `dataops_file_records` (`id`);
ALTER TABLE `dataops_file_event_logs` ADD CONSTRAINT `dataops_file_event_logs_actor_user_id_da6d17ea_fk_users_id` FOREIGN KEY (`actor_user_id`) REFERENCES `users` (`id`);
ALTER TABLE `dataops_file_event_logs` ADD CONSTRAINT `dataops_file_event_l_file_record_id_62f978e5_fk_dataops_f` FOREIGN KEY (`file_record_id`) REFERENCES `dataops_file_records` (`id`);
ALTER TABLE `dataops_file_records` ADD CONSTRAINT `dataops_file_records_created_by_id_b38e200b_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `dataops_file_records` ADD CONSTRAINT `dataops_file_records_expected_definition__593d52db_fk_dataops_e` FOREIGN KEY (`expected_definition_id`) REFERENCES `dataops_expected_file_definitions` (`id`);
ALTER TABLE `dataops_file_records` ADD CONSTRAINT `dataops_file_records_property_id_4b579bc9_fk_properties_id` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `dataops_file_records` ADD CONSTRAINT `dataops_file_records_retrieved_by_id_44d9ca5e_fk_users_id` FOREIGN KEY (`retrieved_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `dataops_file_records` ADD CONSTRAINT `dataops_file_records_updated_by_id_8518ccb9_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `dataops_file_records` ADD CONSTRAINT `dataops_file_records_uploaded_by_id_2a771d76_fk_users_id` FOREIGN KEY (`uploaded_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `dataops_file_records` ADD CONSTRAINT `dataops_file_records_source_system_id_efe618ee_fk_dataops_s` FOREIGN KEY (`source_system_id`) REFERENCES `dataops_source_systems` (`id`);
CREATE INDEX `dataops_file_records_is_active_00b2c3f8` ON `dataops_file_records` (`is_active`);
CREATE INDEX `dataops_file_records_status_5e9d5d79` ON `dataops_file_records` (`status`);
ALTER TABLE `dataops_file_uploads` ADD CONSTRAINT `dataops_file_uploads_property_id_6b7b2333_fk_properties_id` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `dataops_file_uploads` ADD CONSTRAINT `dataops_file_uploads_uploaded_by_id_77743086_fk_users_id` FOREIGN KEY (`uploaded_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `dataops_ingestion_jobs` ADD CONSTRAINT `dataops_ingestion_jo_file_record_id_2acebcd0_fk_dataops_f` FOREIGN KEY (`file_record_id`) REFERENCES `dataops_file_records` (`id`);
ALTER TABLE `dataops_load_results` ADD CONSTRAINT `dataops_load_results_file_record_id_6762decd_fk_dataops_f` FOREIGN KEY (`file_record_id`) REFERENCES `dataops_file_records` (`id`);
ALTER TABLE `dataops_reload_requests` ADD CONSTRAINT `dataops_reload_requests_property_id_e357332c_fk_properties_id` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `dataops_reload_requests` ADD CONSTRAINT `dataops_reload_requests_requested_by_id_af8f3c60_fk_users_id` FOREIGN KEY (`requested_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `dataops_reload_requests` ADD CONSTRAINT `dataops_reload_requests_resolved_by_id_9a60d1af_fk_users_id` FOREIGN KEY (`resolved_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `dataops_reload_requests_status_cf0a1ec0` ON `dataops_reload_requests` (`status`);
CREATE INDEX `dataops_source_systems_is_active_929a294c` ON `dataops_source_systems` (`is_active`);
ALTER TABLE `dataops_validation_results` ADD CONSTRAINT `dataops_validation_r_file_record_id_ca9dd7c5_fk_dataops_f` FOREIGN KEY (`file_record_id`) REFERENCES `dataops_file_records` (`id`);
ALTER TABLE `demo_runs` ADD CONSTRAINT `demo_runs_created_by_id_13c10b06_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `django_admin_log` ADD CONSTRAINT `django_admin_log_content_type_id_c4bce8eb_fk_django_co` FOREIGN KEY (`content_type_id`) REFERENCES `django_content_type` (`id`);
ALTER TABLE `django_admin_log` ADD CONSTRAINT `django_admin_log_user_id_c564eba6_fk_users_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`);
ALTER TABLE `django_content_type` ADD CONSTRAINT `django_content_type_app_label_model_76bd3d3b_uniq` UNIQUE (`app_label`, `model`);
CREATE INDEX `django_session_expire_date_a5c62663` ON `django_session` (`expire_date`);
ALTER TABLE `forecast_system_lines` ADD CONSTRAINT `forecast_system_line_segment_id_981ee584_fk_settings_` FOREIGN KEY (`segment_id`) REFERENCES `settings_segments` (`id`);
ALTER TABLE `forecast_system_lines` ADD CONSTRAINT `forecast_system_lines_run_id_a2399c17_fk_forecast_system_runs_id` FOREIGN KEY (`run_id`) REFERENCES `forecast_system_runs` (`id`);
CREATE INDEX `forecast_line_run_date_idx` ON `forecast_system_lines` (`run_id`, `stay_date`);
ALTER TABLE `forecast_system_runs` ADD CONSTRAINT `forecast_system_runs_created_by_id_f7b46e5d_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `forecast_system_runs` ADD CONSTRAINT `forecast_system_runs_property_id_5f6782b6_fk_properties_id` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
CREATE INDEX `forecast_run_latest_idx` ON `forecast_system_runs` (`property_id`, `is_latest`);
ALTER TABLE `notifications` ADD CONSTRAINT `notifications_recipient_id_e1133bac_fk_users_id` FOREIGN KEY (`recipient_id`) REFERENCES `users` (`id`);
ALTER TABLE `organizations` ADD CONSTRAINT `organizations_mapping_template_id_ef9d69a4_fk_properties_id` FOREIGN KEY (`mapping_template_id`) REFERENCES `properties` (`id`);
CREATE INDEX `organizations_is_active_81512a9c` ON `organizations` (`is_active`);
ALTER TABLE `portfolios` ADD CONSTRAINT `portfolios_organization_id_b9afb9a1_fk_organizations_id` FOREIGN KEY (`organization_id`) REFERENCES `organizations` (`id`);
ALTER TABLE `portfolios` ADD CONSTRAINT `portfolios_owner_id_48350b79_fk_users_id` FOREIGN KEY (`owner_id`) REFERENCES `users` (`id`);
ALTER TABLE `portfolios_properties` ADD CONSTRAINT `portfolios_properties_portfolio_id_property_id_7e2278cd_uniq` UNIQUE (`portfolio_id`, `property_id`);
ALTER TABLE `portfolios_properties` ADD CONSTRAINT `portfolios_properties_portfolio_id_b490db60_fk_portfolios_id` FOREIGN KEY (`portfolio_id`) REFERENCES `portfolios` (`id`);
ALTER TABLE `portfolios_properties` ADD CONSTRAINT `portfolios_properties_property_id_f1424c06_fk_properties_id` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `powerbi_property_report_group_subscriptions` ADD CONSTRAINT `powerbi_property_rep_property_id_138c1555_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `powerbi_property_report_group_subscriptions` ADD CONSTRAINT `powerbi_property_rep_report_group_id_b9e9ed5e_fk_powerbi_r` FOREIGN KEY (`report_group_id`) REFERENCES `powerbi_report_groups` (`id`);
CREATE INDEX `powerbi_property_report_group_subscriptions_is_active_aa319ea2` ON `powerbi_property_report_group_subscriptions` (`is_active`);
CREATE INDEX `powerbi_report_groups_is_active_eca8819f` ON `powerbi_report_groups` (`is_active`);
CREATE INDEX `powerbi_report_groups_sort_order_53b9049e` ON `powerbi_report_groups` (`sort_order`);
ALTER TABLE `powerbi_report_view_audit_logs` ADD CONSTRAINT `powerbi_report_view__property_id_12e70924_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `powerbi_report_view_audit_logs` ADD CONSTRAINT `powerbi_report_view__report_id_50cb544f_fk_powerbi_r` FOREIGN KEY (`report_id`) REFERENCES `powerbi_reports` (`id`);
ALTER TABLE `powerbi_report_view_audit_logs` ADD CONSTRAINT `powerbi_report_view_audit_logs_user_id_dc9e4b16_fk_users_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`);
ALTER TABLE `powerbi_reports` ADD CONSTRAINT `powerbi_reports_created_by_id_e339de74_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `powerbi_reports` ADD CONSTRAINT `powerbi_reports_updated_by_id_359cb92f_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `powerbi_reports` ADD CONSTRAINT `powerbi_reports_report_group_id_1ec17012_fk_powerbi_r` FOREIGN KEY (`report_group_id`) REFERENCES `powerbi_report_groups` (`id`);
CREATE INDEX `powerbi_reports_is_active_3f179e1d` ON `powerbi_reports` (`is_active`);
CREATE INDEX `powerbi_reports_sort_order_bd294aa7` ON `powerbi_reports` (`sort_order`);
ALTER TABLE `profiles` ADD CONSTRAINT `profiles_user_id_36580373_fk_users_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`);
ALTER TABLE `properties` ADD CONSTRAINT `properties_organization_id_f616ed1e_fk_organizations_id` FOREIGN KEY (`organization_id`) REFERENCES `organizations` (`id`);
ALTER TABLE `properties` ADD CONSTRAINT `properties_cluster_id_d8f05627_fk_clusters_id` FOREIGN KEY (`cluster_id`) REFERENCES `clusters` (`id`);
CREATE INDEX `properties_is_active_cc18664c` ON `properties` (`is_active`);
ALTER TABLE `property_attribute_values` ADD CONSTRAINT `property_attribute_v_attribute_id_5c426aae_fk_property_` FOREIGN KEY (`attribute_id`) REFERENCES `property_attributes` (`id`);
ALTER TABLE `property_attribute_values` ADD CONSTRAINT `property_attribute_values_property_id_7193cc0e_fk_properties_id` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `property_attribute_values` ADD CONSTRAINT `property_attribute_values_updated_by_id_21b510e3_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `property_attributes` ADD CONSTRAINT `property_attributes_organization_id_51592da8_fk_organizations_id` FOREIGN KEY (`organization_id`) REFERENCES `organizations` (`id`);
CREATE INDEX `property_attributes_is_active_b3974df6` ON `property_attributes` (`is_active`);
CREATE INDEX `property_attributes_key_fc6aa085` ON `property_attributes` (`key`);
ALTER TABLE `security_events` ADD CONSTRAINT `security_events_property_id_51157aeb_fk_properties_id` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `security_events` ADD CONSTRAINT `security_events_user_id_a7089086_fk_users_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_booking_source_details` ADD CONSTRAINT `settings_booking_sour_created_by_id_4d81f328_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_booking_source_details` ADD CONSTRAINT `settings_booking_sou_property_id_b15ec78e_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_booking_source_details` ADD CONSTRAINT `settings_booking_sou_source_system_id_9ae6e2ef_fk_dataops_s` FOREIGN KEY (`source_system_id`) REFERENCES `dataops_source_systems` (`id`);
ALTER TABLE `settings_booking_source_details` ADD CONSTRAINT `settings_booking_sour_updated_by_id_c5c3f661_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_booking_source_details` ADD CONSTRAINT `settings_booking_sou_mapping_id_575e206d_fk_settings_` FOREIGN KEY (`mapping_id`) REFERENCES `settings_booking_sources_mappings` (`id`);
CREATE INDEX `settings_booking_source_details_is_active_886bfc8b` ON `settings_booking_source_details` (`is_active`);
CREATE INDEX `settings_booking_source_details_sort_order_46cd5b6d` ON `settings_booking_source_details` (`sort_order`);
ALTER TABLE `settings_booking_sources_categories` ADD CONSTRAINT `settings_booking_sour_created_by_id_3335e182_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_booking_sources_categories` ADD CONSTRAINT `settings_booking_sou_property_id_37503d3b_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_booking_sources_categories` ADD CONSTRAINT `settings_booking_sour_updated_by_id_c679a10c_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_booking_sources_categories` ADD CONSTRAINT `settings_booking_sou_group_id_ef388064_fk_settings_` FOREIGN KEY (`group_id`) REFERENCES `settings_booking_sources_groups` (`id`);
CREATE INDEX `settings_booking_sources_categories_is_active_7ce7844e` ON `settings_booking_sources_categories` (`is_active`);
CREATE INDEX `settings_booking_sources_categories_sort_order_df820383` ON `settings_booking_sources_categories` (`sort_order`);
ALTER TABLE `settings_booking_sources_groups` ADD CONSTRAINT `settings_booking_sour_created_by_id_c03c990f_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_booking_sources_groups` ADD CONSTRAINT `settings_booking_sou_property_id_8bc09cf0_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_booking_sources_groups` ADD CONSTRAINT `settings_booking_sour_updated_by_id_8d848b59_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `settings_booking_sources_groups_is_active_2173687b` ON `settings_booking_sources_groups` (`is_active`);
CREATE INDEX `settings_booking_sources_groups_sort_order_79c8b77b` ON `settings_booking_sources_groups` (`sort_order`);
ALTER TABLE `settings_booking_sources_mappings` ADD CONSTRAINT `settings_booking_sou_category_id_5e8c76f3_fk_settings_` FOREIGN KEY (`category_id`) REFERENCES `settings_booking_sources_categories` (`id`);
ALTER TABLE `settings_booking_sources_mappings` ADD CONSTRAINT `settings_booking_sour_created_by_id_a0e63034_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_booking_sources_mappings` ADD CONSTRAINT `settings_booking_sou_property_id_ee7df18a_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_booking_sources_mappings` ADD CONSTRAINT `settings_booking_sour_updated_by_id_41c3e834_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `settings_booking_sources_mappings_is_active_871c13b1` ON `settings_booking_sources_mappings` (`is_active`);
CREATE INDEX `settings_booking_sources_mappings_sort_order_3875de84` ON `settings_booking_sources_mappings` (`sort_order`);
ALTER TABLE `settings_companies_categories` ADD CONSTRAINT `settings_companies_categories_created_by_id_f2f8712c_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_companies_categories` ADD CONSTRAINT `settings_companies_c_property_id_2a7abbaf_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_companies_categories` ADD CONSTRAINT `settings_companies_categories_updated_by_id_9c53a041_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_companies_categories` ADD CONSTRAINT `settings_companies_c_group_id_e7ba3356_fk_settings_` FOREIGN KEY (`group_id`) REFERENCES `settings_companies_groups` (`id`);
CREATE INDEX `settings_companies_categories_is_active_03fb9795` ON `settings_companies_categories` (`is_active`);
CREATE INDEX `settings_companies_categories_sort_order_ef1dd0ba` ON `settings_companies_categories` (`sort_order`);
ALTER TABLE `settings_companies_groups` ADD CONSTRAINT `settings_companies_groups_created_by_id_58c115ef_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_companies_groups` ADD CONSTRAINT `settings_companies_groups_property_id_d16c8a0c_fk_properties_id` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_companies_groups` ADD CONSTRAINT `settings_companies_groups_updated_by_id_3793230f_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `settings_companies_groups_is_active_b55f3f39` ON `settings_companies_groups` (`is_active`);
CREATE INDEX `settings_companies_groups_sort_order_c492901e` ON `settings_companies_groups` (`sort_order`);
ALTER TABLE `settings_companies_mappings` ADD CONSTRAINT `settings_companies_m_category_id_7417a5cc_fk_settings_` FOREIGN KEY (`category_id`) REFERENCES `settings_companies_categories` (`id`);
ALTER TABLE `settings_companies_mappings` ADD CONSTRAINT `settings_companies_mappings_created_by_id_84524166_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_companies_mappings` ADD CONSTRAINT `settings_companies_m_property_id_7c80ba8d_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_companies_mappings` ADD CONSTRAINT `settings_companies_mappings_updated_by_id_6c3aeaeb_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `settings_companies_mappings_is_active_03fea86c` ON `settings_companies_mappings` (`is_active`);
CREATE INDEX `settings_companies_mappings_sort_order_11c63fcb` ON `settings_companies_mappings` (`sort_order`);
ALTER TABLE `settings_company_details` ADD CONSTRAINT `settings_company_details_created_by_id_305d0d15_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_company_details` ADD CONSTRAINT `settings_company_details_property_id_53d8a80a_fk_properties_id` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_company_details` ADD CONSTRAINT `settings_company_det_source_system_id_2791458c_fk_dataops_s` FOREIGN KEY (`source_system_id`) REFERENCES `dataops_source_systems` (`id`);
ALTER TABLE `settings_company_details` ADD CONSTRAINT `settings_company_details_updated_by_id_c1d0a6ca_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_company_details` ADD CONSTRAINT `settings_company_det_mapping_id_3e3bc03c_fk_settings_` FOREIGN KEY (`mapping_id`) REFERENCES `settings_companies_mappings` (`id`);
CREATE INDEX `settings_company_details_is_active_9743298e` ON `settings_company_details` (`is_active`);
CREATE INDEX `settings_company_details_sort_order_6800ad12` ON `settings_company_details` (`sort_order`);
ALTER TABLE `settings_competitor_details` ADD CONSTRAINT `settings_competitor_details_created_by_id_d573224a_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_competitor_details` ADD CONSTRAINT `settings_competitor__property_id_020efa36_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_competitor_details` ADD CONSTRAINT `settings_competitor__source_system_id_79f35dc3_fk_dataops_s` FOREIGN KEY (`source_system_id`) REFERENCES `dataops_source_systems` (`id`);
ALTER TABLE `settings_competitor_details` ADD CONSTRAINT `settings_competitor_details_updated_by_id_b31a6b34_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_competitor_details` ADD CONSTRAINT `settings_competitor__mapping_id_5f1c24b5_fk_settings_` FOREIGN KEY (`mapping_id`) REFERENCES `settings_competitors_mappings` (`id`);
CREATE INDEX `settings_competitor_details_is_active_ae8bf9c2` ON `settings_competitor_details` (`is_active`);
CREATE INDEX `settings_competitor_details_sort_order_34e96728` ON `settings_competitor_details` (`sort_order`);
ALTER TABLE `settings_competitors_categories` ADD CONSTRAINT `settings_competitors__created_by_id_a294d50c_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_competitors_categories` ADD CONSTRAINT `settings_competitors_property_id_c189f4ee_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_competitors_categories` ADD CONSTRAINT `settings_competitors__updated_by_id_3bf277ed_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_competitors_categories` ADD CONSTRAINT `settings_competitors_group_id_304f1eef_fk_settings_` FOREIGN KEY (`group_id`) REFERENCES `settings_competitors_groups` (`id`);
CREATE INDEX `settings_competitors_categories_is_active_739a858c` ON `settings_competitors_categories` (`is_active`);
CREATE INDEX `settings_competitors_categories_sort_order_e45def76` ON `settings_competitors_categories` (`sort_order`);
ALTER TABLE `settings_competitors_groups` ADD CONSTRAINT `settings_competitors_groups_created_by_id_e224dfee_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_competitors_groups` ADD CONSTRAINT `settings_competitors_property_id_75663aac_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_competitors_groups` ADD CONSTRAINT `settings_competitors_groups_updated_by_id_06c987e2_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `settings_competitors_groups_is_active_7327bb66` ON `settings_competitors_groups` (`is_active`);
CREATE INDEX `settings_competitors_groups_sort_order_89ee1035` ON `settings_competitors_groups` (`sort_order`);
ALTER TABLE `settings_competitors_mappings` ADD CONSTRAINT `settings_competitors_category_id_17b35b07_fk_settings_` FOREIGN KEY (`category_id`) REFERENCES `settings_competitors_categories` (`id`);
ALTER TABLE `settings_competitors_mappings` ADD CONSTRAINT `settings_competitors_mappings_created_by_id_a867be01_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_competitors_mappings` ADD CONSTRAINT `settings_competitors_property_id_98454fba_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_competitors_mappings` ADD CONSTRAINT `settings_competitors_mappings_updated_by_id_f9207081_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `settings_competitors_mappings_is_active_9055681a` ON `settings_competitors_mappings` (`is_active`);
CREATE INDEX `settings_competitors_mappings_sort_order_84029686` ON `settings_competitors_mappings` (`sort_order`);
ALTER TABLE `settings_day_of_week_groups` ADD CONSTRAINT `settings_day_of_week_groups_created_by_id_95389be4_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_day_of_week_groups` ADD CONSTRAINT `settings_day_of_week_property_id_f05e14b7_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_day_of_week_groups` ADD CONSTRAINT `settings_day_of_week_groups_updated_by_id_c151a5fe_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `settings_day_of_week_groups_is_active_22f73d62` ON `settings_day_of_week_groups` (`is_active`);
CREATE INDEX `settings_day_of_week_groups_sort_order_b3dcef50` ON `settings_day_of_week_groups` (`sort_order`);
ALTER TABLE `settings_day_of_week_mappings` ADD CONSTRAINT `settings_day_of_week_mappings_created_by_id_a9a02317_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_day_of_week_mappings` ADD CONSTRAINT `settings_day_of_week_group_id_e20dd141_fk_settings_` FOREIGN KEY (`group_id`) REFERENCES `settings_day_of_week_groups` (`id`);
ALTER TABLE `settings_day_of_week_mappings` ADD CONSTRAINT `settings_day_of_week_property_id_72970b59_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_day_of_week_mappings` ADD CONSTRAINT `settings_day_of_week_source_system_id_b8bb357f_fk_dataops_s` FOREIGN KEY (`source_system_id`) REFERENCES `dataops_source_systems` (`id`);
ALTER TABLE `settings_day_of_week_mappings` ADD CONSTRAINT `settings_day_of_week_mappings_updated_by_id_29cc3e84_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `settings_day_of_week_mappings_is_active_11e4b437` ON `settings_day_of_week_mappings` (`is_active`);
CREATE INDEX `settings_day_of_week_mappings_sort_order_d5221a1d` ON `settings_day_of_week_mappings` (`sort_order`);
ALTER TABLE `settings_event_details` ADD CONSTRAINT `settings_event_details_created_by_id_33f13401_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_event_details` ADD CONSTRAINT `settings_event_details_property_id_62090314_fk_properties_id` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_event_details` ADD CONSTRAINT `settings_event_detai_source_system_id_e49810f3_fk_dataops_s` FOREIGN KEY (`source_system_id`) REFERENCES `dataops_source_systems` (`id`);
ALTER TABLE `settings_event_details` ADD CONSTRAINT `settings_event_details_updated_by_id_ee1535e5_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_event_details` ADD CONSTRAINT `settings_event_detai_mapping_id_0afc976b_fk_settings_` FOREIGN KEY (`mapping_id`) REFERENCES `settings_events_mappings` (`id`);
CREATE INDEX `settings_event_details_is_active_8e8c53dd` ON `settings_event_details` (`is_active`);
CREATE INDEX `settings_event_details_sort_order_ec474729` ON `settings_event_details` (`sort_order`);
ALTER TABLE `settings_events_categories` ADD CONSTRAINT `settings_events_categories_created_by_id_ae902f50_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_events_categories` ADD CONSTRAINT `settings_events_categories_property_id_60629348_fk_properties_id` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_events_categories` ADD CONSTRAINT `settings_events_categories_updated_by_id_0d8d8df8_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `settings_events_categories_is_active_68195d34` ON `settings_events_categories` (`is_active`);
CREATE INDEX `settings_events_categories_sort_order_792816a6` ON `settings_events_categories` (`sort_order`);
ALTER TABLE `settings_events_mappings` ADD CONSTRAINT `settings_events_mappings_created_by_id_d6a94af4_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_events_mappings` ADD CONSTRAINT `settings_events_mapp_group_id_ff0a1a82_fk_settings_` FOREIGN KEY (`group_id`) REFERENCES `settings_events_categories` (`id`);
ALTER TABLE `settings_events_mappings` ADD CONSTRAINT `settings_events_mappings_property_id_b24897a5_fk_properties_id` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_events_mappings` ADD CONSTRAINT `settings_events_mappings_updated_by_id_0e801970_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `settings_events_mappings_is_active_62b60e5d` ON `settings_events_mappings` (`is_active`);
CREATE INDEX `settings_events_mappings_sort_order_4b086791` ON `settings_events_mappings` (`sort_order`);
ALTER TABLE `settings_guest_countries_categories` ADD CONSTRAINT `settings_guest_countr_created_by_id_f04f947c_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_guest_countries_categories` ADD CONSTRAINT `settings_guest_count_property_id_ded92adf_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_guest_countries_categories` ADD CONSTRAINT `settings_guest_countr_updated_by_id_6d778733_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_guest_countries_categories` ADD CONSTRAINT `settings_guest_count_group_id_aba402d9_fk_settings_` FOREIGN KEY (`group_id`) REFERENCES `settings_guest_countries_groups` (`id`);
CREATE INDEX `settings_guest_countries_categories_is_active_f1fcd68d` ON `settings_guest_countries_categories` (`is_active`);
CREATE INDEX `settings_guest_countries_categories_sort_order_be7a56b0` ON `settings_guest_countries_categories` (`sort_order`);
ALTER TABLE `settings_guest_countries_groups` ADD CONSTRAINT `settings_guest_countr_created_by_id_f33c0c21_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_guest_countries_groups` ADD CONSTRAINT `settings_guest_count_property_id_99d6aaaf_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_guest_countries_groups` ADD CONSTRAINT `settings_guest_countr_updated_by_id_21930367_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `settings_guest_countries_groups_is_active_738d974c` ON `settings_guest_countries_groups` (`is_active`);
CREATE INDEX `settings_guest_countries_groups_sort_order_b1815fb5` ON `settings_guest_countries_groups` (`sort_order`);
ALTER TABLE `settings_guest_countries_mappings` ADD CONSTRAINT `settings_guest_count_category_id_77835e32_fk_settings_` FOREIGN KEY (`category_id`) REFERENCES `settings_guest_countries_categories` (`id`);
ALTER TABLE `settings_guest_countries_mappings` ADD CONSTRAINT `settings_guest_countr_created_by_id_e187fb21_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_guest_countries_mappings` ADD CONSTRAINT `settings_guest_count_property_id_2178fa13_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_guest_countries_mappings` ADD CONSTRAINT `settings_guest_countr_updated_by_id_eb561fcb_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `settings_guest_countries_mappings_is_active_8291c633` ON `settings_guest_countries_mappings` (`is_active`);
CREATE INDEX `settings_guest_countries_mappings_sort_order_6cb01964` ON `settings_guest_countries_mappings` (`sort_order`);
ALTER TABLE `settings_guest_country_details` ADD CONSTRAINT `settings_guest_countr_created_by_id_f91d5b66_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_guest_country_details` ADD CONSTRAINT `settings_guest_count_property_id_2f6d926f_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_guest_country_details` ADD CONSTRAINT `settings_guest_count_source_system_id_efbf0f4e_fk_dataops_s` FOREIGN KEY (`source_system_id`) REFERENCES `dataops_source_systems` (`id`);
ALTER TABLE `settings_guest_country_details` ADD CONSTRAINT `settings_guest_countr_updated_by_id_7b5c6a9b_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_guest_country_details` ADD CONSTRAINT `settings_guest_count_mapping_id_61f4985f_fk_settings_` FOREIGN KEY (`mapping_id`) REFERENCES `settings_guest_countries_mappings` (`id`);
CREATE INDEX `settings_guest_country_details_is_active_75cc1407` ON `settings_guest_country_details` (`is_active`);
CREATE INDEX `settings_guest_country_details_sort_order_bd1177e2` ON `settings_guest_country_details` (`sort_order`);
ALTER TABLE `settings_loyalties_categories` ADD CONSTRAINT `settings_loyalties_categories_created_by_id_500ed840_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_loyalties_categories` ADD CONSTRAINT `settings_loyalties_c_property_id_5a3caf55_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_loyalties_categories` ADD CONSTRAINT `settings_loyalties_categories_updated_by_id_277e9783_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_loyalties_categories` ADD CONSTRAINT `settings_loyalties_c_group_id_2de38322_fk_settings_` FOREIGN KEY (`group_id`) REFERENCES `settings_loyalties_groups` (`id`);
CREATE INDEX `settings_loyalties_categories_is_active_e97a7727` ON `settings_loyalties_categories` (`is_active`);
CREATE INDEX `settings_loyalties_categories_sort_order_a69aa501` ON `settings_loyalties_categories` (`sort_order`);
ALTER TABLE `settings_loyalties_groups` ADD CONSTRAINT `settings_loyalties_groups_created_by_id_0c1afb17_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_loyalties_groups` ADD CONSTRAINT `settings_loyalties_groups_property_id_c0c1843b_fk_properties_id` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_loyalties_groups` ADD CONSTRAINT `settings_loyalties_groups_updated_by_id_cfa2cd14_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `settings_loyalties_groups_is_active_766c80ce` ON `settings_loyalties_groups` (`is_active`);
CREATE INDEX `settings_loyalties_groups_sort_order_f298f55e` ON `settings_loyalties_groups` (`sort_order`);
ALTER TABLE `settings_loyalties_mappings` ADD CONSTRAINT `settings_loyalties_m_category_id_f3b9f2d6_fk_settings_` FOREIGN KEY (`category_id`) REFERENCES `settings_loyalties_categories` (`id`);
ALTER TABLE `settings_loyalties_mappings` ADD CONSTRAINT `settings_loyalties_mappings_created_by_id_c8284b71_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_loyalties_mappings` ADD CONSTRAINT `settings_loyalties_m_property_id_c811149f_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_loyalties_mappings` ADD CONSTRAINT `settings_loyalties_mappings_updated_by_id_df886edc_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `settings_loyalties_mappings_is_active_8f2bf681` ON `settings_loyalties_mappings` (`is_active`);
CREATE INDEX `settings_loyalties_mappings_sort_order_489ffeb4` ON `settings_loyalties_mappings` (`sort_order`);
ALTER TABLE `settings_loyalty_details` ADD CONSTRAINT `settings_loyalty_details_created_by_id_82c3ab14_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_loyalty_details` ADD CONSTRAINT `settings_loyalty_details_property_id_4f18ae24_fk_properties_id` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_loyalty_details` ADD CONSTRAINT `settings_loyalty_det_source_system_id_82a76101_fk_dataops_s` FOREIGN KEY (`source_system_id`) REFERENCES `dataops_source_systems` (`id`);
ALTER TABLE `settings_loyalty_details` ADD CONSTRAINT `settings_loyalty_details_updated_by_id_cd627bc2_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_loyalty_details` ADD CONSTRAINT `settings_loyalty_det_mapping_id_8fbe7749_fk_settings_` FOREIGN KEY (`mapping_id`) REFERENCES `settings_loyalties_mappings` (`id`);
CREATE INDEX `settings_loyalty_details_is_active_d271e6eb` ON `settings_loyalty_details` (`is_active`);
CREATE INDEX `settings_loyalty_details_sort_order_84c2353e` ON `settings_loyalty_details` (`sort_order`);
ALTER TABLE `settings_opera_sync_state` ADD CONSTRAINT `settings_opera_sync_state_property_id_892ef6af_fk_properties_id` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_origin_details` ADD CONSTRAINT `settings_origin_details_created_by_id_e7e0467e_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_origin_details` ADD CONSTRAINT `settings_origin_details_property_id_30596011_fk_properties_id` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_origin_details` ADD CONSTRAINT `settings_origin_deta_source_system_id_7ad907de_fk_dataops_s` FOREIGN KEY (`source_system_id`) REFERENCES `dataops_source_systems` (`id`);
ALTER TABLE `settings_origin_details` ADD CONSTRAINT `settings_origin_details_updated_by_id_27e435f9_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_origin_details` ADD CONSTRAINT `settings_origin_deta_mapping_id_35ca43b2_fk_settings_` FOREIGN KEY (`mapping_id`) REFERENCES `settings_origins_mappings` (`id`);
CREATE INDEX `settings_origin_details_is_active_ba348df1` ON `settings_origin_details` (`is_active`);
CREATE INDEX `settings_origin_details_sort_order_f13e61a2` ON `settings_origin_details` (`sort_order`);
ALTER TABLE `settings_origins_categories` ADD CONSTRAINT `settings_origins_categories_created_by_id_8a9b1abd_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_origins_categories` ADD CONSTRAINT `settings_origins_cat_property_id_a76e6842_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_origins_categories` ADD CONSTRAINT `settings_origins_categories_updated_by_id_18f7df03_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_origins_categories` ADD CONSTRAINT `settings_origins_cat_group_id_570a2860_fk_settings_` FOREIGN KEY (`group_id`) REFERENCES `settings_origins_groups` (`id`);
CREATE INDEX `settings_origins_categories_is_active_f819cb0e` ON `settings_origins_categories` (`is_active`);
CREATE INDEX `settings_origins_categories_sort_order_306eeda9` ON `settings_origins_categories` (`sort_order`);
ALTER TABLE `settings_origins_groups` ADD CONSTRAINT `settings_origins_groups_created_by_id_7965b43b_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_origins_groups` ADD CONSTRAINT `settings_origins_groups_property_id_753e110b_fk_properties_id` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_origins_groups` ADD CONSTRAINT `settings_origins_groups_updated_by_id_0a3fc280_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `settings_origins_groups_is_active_197423a8` ON `settings_origins_groups` (`is_active`);
CREATE INDEX `settings_origins_groups_sort_order_3571b118` ON `settings_origins_groups` (`sort_order`);
ALTER TABLE `settings_origins_mappings` ADD CONSTRAINT `settings_origins_map_category_id_58088717_fk_settings_` FOREIGN KEY (`category_id`) REFERENCES `settings_origins_categories` (`id`);
ALTER TABLE `settings_origins_mappings` ADD CONSTRAINT `settings_origins_mappings_created_by_id_49731efe_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_origins_mappings` ADD CONSTRAINT `settings_origins_mappings_property_id_ae16f09d_fk_properties_id` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_origins_mappings` ADD CONSTRAINT `settings_origins_mappings_updated_by_id_bc3e0812_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `settings_origins_mappings_is_active_dcb3a1da` ON `settings_origins_mappings` (`is_active`);
CREATE INDEX `settings_origins_mappings_sort_order_90a50b3a` ON `settings_origins_mappings` (`sort_order`);
ALTER TABLE `settings_package_details` ADD CONSTRAINT `settings_package_details_created_by_id_7f5bb3b1_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_package_details` ADD CONSTRAINT `settings_package_details_property_id_9c81b0da_fk_properties_id` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_package_details` ADD CONSTRAINT `settings_package_det_source_system_id_8816a796_fk_dataops_s` FOREIGN KEY (`source_system_id`) REFERENCES `dataops_source_systems` (`id`);
ALTER TABLE `settings_package_details` ADD CONSTRAINT `settings_package_details_updated_by_id_4df11680_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_package_details` ADD CONSTRAINT `settings_package_det_mapping_id_cda65a0e_fk_settings_` FOREIGN KEY (`mapping_id`) REFERENCES `settings_packages_mappings` (`id`);
CREATE INDEX `settings_package_details_is_active_a4d4bebb` ON `settings_package_details` (`is_active`);
CREATE INDEX `settings_package_details_sort_order_cd111e1c` ON `settings_package_details` (`sort_order`);
ALTER TABLE `settings_packages_categories` ADD CONSTRAINT `settings_packages_categories_created_by_id_6200fe2e_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_packages_categories` ADD CONSTRAINT `settings_packages_ca_property_id_8e19e704_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_packages_categories` ADD CONSTRAINT `settings_packages_categories_updated_by_id_82e94ca7_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_packages_categories` ADD CONSTRAINT `settings_packages_ca_group_id_cfe14f68_fk_settings_` FOREIGN KEY (`group_id`) REFERENCES `settings_packages_groups` (`id`);
CREATE INDEX `settings_packages_categories_is_active_fde0c091` ON `settings_packages_categories` (`is_active`);
CREATE INDEX `settings_packages_categories_sort_order_d706f598` ON `settings_packages_categories` (`sort_order`);
ALTER TABLE `settings_packages_groups` ADD CONSTRAINT `settings_packages_groups_created_by_id_c25ecd3f_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_packages_groups` ADD CONSTRAINT `settings_packages_groups_property_id_56c60aa7_fk_properties_id` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_packages_groups` ADD CONSTRAINT `settings_packages_groups_updated_by_id_3532351b_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `settings_packages_groups_is_active_d44d196b` ON `settings_packages_groups` (`is_active`);
CREATE INDEX `settings_packages_groups_sort_order_aa879e99` ON `settings_packages_groups` (`sort_order`);
ALTER TABLE `settings_packages_mappings` ADD CONSTRAINT `settings_packages_ma_category_id_893359e4_fk_settings_` FOREIGN KEY (`category_id`) REFERENCES `settings_packages_categories` (`id`);
ALTER TABLE `settings_packages_mappings` ADD CONSTRAINT `settings_packages_mappings_created_by_id_4188798d_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_packages_mappings` ADD CONSTRAINT `settings_packages_mappings_property_id_69139d52_fk_properties_id` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_packages_mappings` ADD CONSTRAINT `settings_packages_mappings_updated_by_id_dd48699e_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `settings_packages_mappings_is_active_ba828bd4` ON `settings_packages_mappings` (`is_active`);
CREATE INDEX `settings_packages_mappings_sort_order_cf7ee1f9` ON `settings_packages_mappings` (`sort_order`);
ALTER TABLE `settings_rate_code_details` ADD CONSTRAINT `settings_rate_code_details_created_by_id_a5c89739_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_rate_code_details` ADD CONSTRAINT `settings_rate_code_d_origin_id_2df6fe5e_fk_settings_` FOREIGN KEY (`origin_id`) REFERENCES `settings_origin_details` (`id`);
ALTER TABLE `settings_rate_code_details` ADD CONSTRAINT `settings_rate_code_details_property_id_1f639e10_fk_properties_id` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_rate_code_details` ADD CONSTRAINT `settings_rate_code_d_source_system_id_f1885bd0_fk_dataops_s` FOREIGN KEY (`source_system_id`) REFERENCES `dataops_source_systems` (`id`);
ALTER TABLE `settings_rate_code_details` ADD CONSTRAINT `settings_rate_code_details_updated_by_id_63c78f67_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_rate_code_details` ADD CONSTRAINT `settings_rate_code_d_mapping_id_ee6255da_fk_settings_` FOREIGN KEY (`mapping_id`) REFERENCES `settings_segment_details` (`id`);
CREATE INDEX `settings_rate_code_details_is_active_f2e3b461` ON `settings_rate_code_details` (`is_active`);
CREATE INDEX `settings_rate_code_details_sort_order_179d4d48` ON `settings_rate_code_details` (`sort_order`);
ALTER TABLE `settings_revenue_type_details` ADD CONSTRAINT `settings_revenue_type_details_created_by_id_d01fcf67_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_revenue_type_details` ADD CONSTRAINT `settings_revenue_typ_property_id_1eaf6478_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_revenue_type_details` ADD CONSTRAINT `settings_revenue_typ_source_system_id_4706b93e_fk_dataops_s` FOREIGN KEY (`source_system_id`) REFERENCES `dataops_source_systems` (`id`);
ALTER TABLE `settings_revenue_type_details` ADD CONSTRAINT `settings_revenue_type_details_updated_by_id_ff69ec5f_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_revenue_type_details` ADD CONSTRAINT `settings_revenue_typ_mapping_id_c4b3279e_fk_settings_` FOREIGN KEY (`mapping_id`) REFERENCES `settings_revenue_types_mappings` (`id`);
CREATE INDEX `settings_revenue_type_details_is_active_821d08b1` ON `settings_revenue_type_details` (`is_active`);
CREATE INDEX `settings_revenue_type_details_sort_order_478df9ce` ON `settings_revenue_type_details` (`sort_order`);
ALTER TABLE `settings_revenue_types_categories` ADD CONSTRAINT `settings_revenue_type_created_by_id_75dfa6b0_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_revenue_types_categories` ADD CONSTRAINT `settings_revenue_typ_property_id_cea2f9ac_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_revenue_types_categories` ADD CONSTRAINT `settings_revenue_type_updated_by_id_50e64691_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `settings_revenue_types_categories_is_active_a16c2623` ON `settings_revenue_types_categories` (`is_active`);
CREATE INDEX `settings_revenue_types_categories_sort_order_5229f8be` ON `settings_revenue_types_categories` (`sort_order`);
ALTER TABLE `settings_revenue_types_mappings` ADD CONSTRAINT `settings_revenue_type_created_by_id_e139ba6c_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_revenue_types_mappings` ADD CONSTRAINT `settings_revenue_typ_group_id_997a0311_fk_settings_` FOREIGN KEY (`group_id`) REFERENCES `settings_revenue_types_categories` (`id`);
ALTER TABLE `settings_revenue_types_mappings` ADD CONSTRAINT `settings_revenue_typ_property_id_2d50fba8_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_revenue_types_mappings` ADD CONSTRAINT `settings_revenue_type_updated_by_id_61e1080f_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `settings_revenue_types_mappings_is_active_0c6f3f7d` ON `settings_revenue_types_mappings` (`is_active`);
CREATE INDEX `settings_revenue_types_mappings_sort_order_2ae75329` ON `settings_revenue_types_mappings` (`sort_order`);
ALTER TABLE `settings_room_type_details` ADD CONSTRAINT `settings_room_type_details_created_by_id_9880637b_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_room_type_details` ADD CONSTRAINT `settings_room_type_details_property_id_551da035_fk_properties_id` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_room_type_details` ADD CONSTRAINT `settings_room_type_d_source_system_id_85f831d8_fk_dataops_s` FOREIGN KEY (`source_system_id`) REFERENCES `dataops_source_systems` (`id`);
ALTER TABLE `settings_room_type_details` ADD CONSTRAINT `settings_room_type_details_updated_by_id_06a769b3_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_room_type_details` ADD CONSTRAINT `settings_room_type_d_mapping_id_93f08976_fk_settings_` FOREIGN KEY (`mapping_id`) REFERENCES `settings_room_types_mappings` (`id`);
CREATE INDEX `settings_room_type_details_is_active_b355eaba` ON `settings_room_type_details` (`is_active`);
CREATE INDEX `settings_room_type_details_sort_order_97baf0ce` ON `settings_room_type_details` (`sort_order`);
CREATE INDEX `settings_room_type_details_room_category_7836b32c` ON `settings_room_type_details` (`room_category`);
ALTER TABLE `settings_room_types_categories` ADD CONSTRAINT `settings_room_types_c_created_by_id_43932fb1_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_room_types_categories` ADD CONSTRAINT `settings_room_types__property_id_aa28a6fd_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_room_types_categories` ADD CONSTRAINT `settings_room_types_c_updated_by_id_1f52489b_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_room_types_categories` ADD CONSTRAINT `settings_room_types__group_id_9317cb92_fk_settings_` FOREIGN KEY (`group_id`) REFERENCES `settings_room_types_groups` (`id`);
CREATE INDEX `settings_room_types_categories_is_active_3965c233` ON `settings_room_types_categories` (`is_active`);
CREATE INDEX `settings_room_types_categories_sort_order_f02f370a` ON `settings_room_types_categories` (`sort_order`);
ALTER TABLE `settings_room_types_groups` ADD CONSTRAINT `settings_room_types_groups_created_by_id_4f3591e4_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_room_types_groups` ADD CONSTRAINT `settings_room_types_groups_property_id_bfa80912_fk_properties_id` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_room_types_groups` ADD CONSTRAINT `settings_room_types_groups_updated_by_id_06fae1ac_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `settings_room_types_groups_is_active_9b688bb8` ON `settings_room_types_groups` (`is_active`);
CREATE INDEX `settings_room_types_groups_sort_order_ab1a6695` ON `settings_room_types_groups` (`sort_order`);
ALTER TABLE `settings_room_types_mappings` ADD CONSTRAINT `settings_room_types__category_id_e072485d_fk_settings_` FOREIGN KEY (`category_id`) REFERENCES `settings_room_types_categories` (`id`);
ALTER TABLE `settings_room_types_mappings` ADD CONSTRAINT `settings_room_types_mappings_created_by_id_0cd882d1_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_room_types_mappings` ADD CONSTRAINT `settings_room_types__property_id_86d908b9_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_room_types_mappings` ADD CONSTRAINT `settings_room_types_mappings_updated_by_id_cd989f19_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `settings_room_types_mappings_is_active_06ee82e5` ON `settings_room_types_mappings` (`is_active`);
CREATE INDEX `settings_room_types_mappings_sort_order_9bf32fa1` ON `settings_room_types_mappings` (`sort_order`);
ALTER TABLE `settings_segment_categories` ADD CONSTRAINT `settings_segment_categories_created_by_id_cffccf28_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_segment_categories` ADD CONSTRAINT `settings_segment_cat_property_id_e373d3d6_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_segment_categories` ADD CONSTRAINT `settings_segment_categories_updated_by_id_685c762a_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_segment_categories` ADD CONSTRAINT `settings_segment_cat_group_id_edb6b962_fk_settings_` FOREIGN KEY (`group_id`) REFERENCES `settings_segment_groups` (`id`);
CREATE INDEX `settings_segment_categories_is_active_3c5a3a34` ON `settings_segment_categories` (`is_active`);
CREATE INDEX `settings_segment_categories_sort_order_c3d4f240` ON `settings_segment_categories` (`sort_order`);
ALTER TABLE `settings_segment_details` ADD CONSTRAINT `settings_segment_details_created_by_id_217de073_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_segment_details` ADD CONSTRAINT `settings_segment_details_property_id_ff804584_fk_properties_id` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_segment_details` ADD CONSTRAINT `settings_segment_det_source_system_id_2effe44d_fk_dataops_s` FOREIGN KEY (`source_system_id`) REFERENCES `dataops_source_systems` (`id`);
ALTER TABLE `settings_segment_details` ADD CONSTRAINT `settings_segment_details_updated_by_id_a730a6ab_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_segment_details` ADD CONSTRAINT `settings_segment_det_mapping_id_21f0043c_fk_settings_` FOREIGN KEY (`mapping_id`) REFERENCES `settings_segments` (`id`);
CREATE INDEX `settings_segment_details_is_active_c4ae885d` ON `settings_segment_details` (`is_active`);
CREATE INDEX `settings_segment_details_sort_order_26736541` ON `settings_segment_details` (`sort_order`);
ALTER TABLE `settings_segment_groups` ADD CONSTRAINT `settings_segment_groups_created_by_id_6bd4a81f_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_segment_groups` ADD CONSTRAINT `settings_segment_groups_property_id_a7108608_fk_properties_id` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_segment_groups` ADD CONSTRAINT `settings_segment_groups_updated_by_id_d1d7da3b_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `settings_segment_groups_is_active_cf3d5f83` ON `settings_segment_groups` (`is_active`);
CREATE INDEX `settings_segment_groups_sort_order_1d967aa9` ON `settings_segment_groups` (`sort_order`);
ALTER TABLE `settings_segments` ADD CONSTRAINT `settings_segments_category_id_0b36d522_fk_settings_` FOREIGN KEY (`category_id`) REFERENCES `settings_segment_categories` (`id`);
ALTER TABLE `settings_segments` ADD CONSTRAINT `settings_segments_created_by_id_cc8065ca_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_segments` ADD CONSTRAINT `settings_segments_property_id_5e3b0d34_fk_properties_id` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_segments` ADD CONSTRAINT `settings_segments_updated_by_id_e38b44e0_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `settings_segments_is_active_5c58f9ef` ON `settings_segments` (`is_active`);
CREATE INDEX `settings_segments_sort_order_0e3650a4` ON `settings_segments` (`sort_order`);
ALTER TABLE `settings_source_details` ADD CONSTRAINT `settings_source_details_created_by_id_86dc06d1_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_source_details` ADD CONSTRAINT `settings_source_details_property_id_7f3a3a34_fk_properties_id` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_source_details` ADD CONSTRAINT `settings_source_deta_source_system_id_a8dc5963_fk_dataops_s` FOREIGN KEY (`source_system_id`) REFERENCES `dataops_source_systems` (`id`);
ALTER TABLE `settings_source_details` ADD CONSTRAINT `settings_source_details_updated_by_id_4e65f723_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_source_details` ADD CONSTRAINT `settings_source_deta_mapping_id_b383af21_fk_settings_` FOREIGN KEY (`mapping_id`) REFERENCES `settings_sources_mappings` (`id`);
CREATE INDEX `settings_source_details_is_active_e7391caa` ON `settings_source_details` (`is_active`);
CREATE INDEX `settings_source_details_sort_order_bd4b98bc` ON `settings_source_details` (`sort_order`);
ALTER TABLE `settings_sources_categories` ADD CONSTRAINT `settings_sources_categories_created_by_id_cd4b5743_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_sources_categories` ADD CONSTRAINT `settings_sources_cat_property_id_b3b89d8b_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_sources_categories` ADD CONSTRAINT `settings_sources_categories_updated_by_id_5ef3c57a_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_sources_categories` ADD CONSTRAINT `settings_sources_cat_group_id_f1b62fb8_fk_settings_` FOREIGN KEY (`group_id`) REFERENCES `settings_sources_groups` (`id`);
CREATE INDEX `settings_sources_categories_is_active_9e7c1f2d` ON `settings_sources_categories` (`is_active`);
CREATE INDEX `settings_sources_categories_sort_order_78c46232` ON `settings_sources_categories` (`sort_order`);
ALTER TABLE `settings_sources_groups` ADD CONSTRAINT `settings_sources_groups_created_by_id_0973e70a_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_sources_groups` ADD CONSTRAINT `settings_sources_groups_property_id_942dbb1e_fk_properties_id` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_sources_groups` ADD CONSTRAINT `settings_sources_groups_updated_by_id_3b8e3f53_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `settings_sources_groups_is_active_a72f3a70` ON `settings_sources_groups` (`is_active`);
CREATE INDEX `settings_sources_groups_sort_order_6a71540b` ON `settings_sources_groups` (`sort_order`);
ALTER TABLE `settings_sources_mappings` ADD CONSTRAINT `settings_sources_map_category_id_fc62bf16_fk_settings_` FOREIGN KEY (`category_id`) REFERENCES `settings_sources_categories` (`id`);
ALTER TABLE `settings_sources_mappings` ADD CONSTRAINT `settings_sources_mappings_created_by_id_368c6459_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_sources_mappings` ADD CONSTRAINT `settings_sources_mappings_property_id_293e3942_fk_properties_id` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_sources_mappings` ADD CONSTRAINT `settings_sources_mappings_updated_by_id_fce2377c_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `settings_sources_mappings_is_active_8a207631` ON `settings_sources_mappings` (`is_active`);
CREATE INDEX `settings_sources_mappings_sort_order_577dd436` ON `settings_sources_mappings` (`sort_order`);
ALTER TABLE `settings_special_day_details` ADD CONSTRAINT `settings_special_day_details_created_by_id_48aa9a5f_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_special_day_details` ADD CONSTRAINT `settings_special_day_property_id_3a630eac_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_special_day_details` ADD CONSTRAINT `settings_special_day_source_system_id_c83ea981_fk_dataops_s` FOREIGN KEY (`source_system_id`) REFERENCES `dataops_source_systems` (`id`);
ALTER TABLE `settings_special_day_details` ADD CONSTRAINT `settings_special_day_details_updated_by_id_78e14f76_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_special_day_details` ADD CONSTRAINT `settings_special_day_mapping_id_6f88f0b3_fk_settings_` FOREIGN KEY (`mapping_id`) REFERENCES `settings_special_days_mappings` (`id`);
CREATE INDEX `settings_special_day_details_is_active_666492cb` ON `settings_special_day_details` (`is_active`);
CREATE INDEX `settings_special_day_details_sort_order_e0e917e8` ON `settings_special_day_details` (`sort_order`);
ALTER TABLE `settings_special_days_categories` ADD CONSTRAINT `settings_special_days_created_by_id_2e4a1c27_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_special_days_categories` ADD CONSTRAINT `settings_special_day_property_id_3ae1685b_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_special_days_categories` ADD CONSTRAINT `settings_special_days_updated_by_id_d6f62302_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `settings_special_days_categories_is_active_ea2ac9a7` ON `settings_special_days_categories` (`is_active`);
CREATE INDEX `settings_special_days_categories_sort_order_ea9864b1` ON `settings_special_days_categories` (`sort_order`);
ALTER TABLE `settings_special_days_mappings` ADD CONSTRAINT `settings_special_days_created_by_id_cbf22ae0_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_special_days_mappings` ADD CONSTRAINT `settings_special_day_group_id_ff4e87ab_fk_settings_` FOREIGN KEY (`group_id`) REFERENCES `settings_special_days_categories` (`id`);
ALTER TABLE `settings_special_days_mappings` ADD CONSTRAINT `settings_special_day_property_id_c4b3a3c5_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_special_days_mappings` ADD CONSTRAINT `settings_special_days_updated_by_id_eccbec19_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `settings_special_days_mappings_is_active_0252b81a` ON `settings_special_days_mappings` (`is_active`);
CREATE INDEX `settings_special_days_mappings_sort_order_d49a8d3a` ON `settings_special_days_mappings` (`sort_order`);
ALTER TABLE `settings_special_event_details` ADD CONSTRAINT `settings_special_even_created_by_id_da777464_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_special_event_details` ADD CONSTRAINT `settings_special_eve_property_id_86d25040_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_special_event_details` ADD CONSTRAINT `settings_special_eve_source_system_id_3fab551c_fk_dataops_s` FOREIGN KEY (`source_system_id`) REFERENCES `dataops_source_systems` (`id`);
ALTER TABLE `settings_special_event_details` ADD CONSTRAINT `settings_special_even_updated_by_id_a2b6fab0_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_special_event_details` ADD CONSTRAINT `settings_special_eve_mapping_id_79d6fba7_fk_settings_` FOREIGN KEY (`mapping_id`) REFERENCES `settings_special_events_mappings` (`id`);
CREATE INDEX `settings_special_event_details_is_active_b40e6cb5` ON `settings_special_event_details` (`is_active`);
CREATE INDEX `settings_special_event_details_sort_order_f4ef5b2a` ON `settings_special_event_details` (`sort_order`);
ALTER TABLE `settings_special_events_categories` ADD CONSTRAINT `settings_special_even_created_by_id_e76ad9bc_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_special_events_categories` ADD CONSTRAINT `settings_special_eve_property_id_70f71096_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_special_events_categories` ADD CONSTRAINT `settings_special_even_updated_by_id_8a7fb4f2_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `settings_special_events_categories_is_active_6bdb56ec` ON `settings_special_events_categories` (`is_active`);
CREATE INDEX `settings_special_events_categories_sort_order_9198a330` ON `settings_special_events_categories` (`sort_order`);
ALTER TABLE `settings_special_events_mappings` ADD CONSTRAINT `settings_special_even_created_by_id_212d7650_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_special_events_mappings` ADD CONSTRAINT `settings_special_eve_group_id_d75769e2_fk_settings_` FOREIGN KEY (`group_id`) REFERENCES `settings_special_events_categories` (`id`);
ALTER TABLE `settings_special_events_mappings` ADD CONSTRAINT `settings_special_eve_property_id_8f0ce26e_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_special_events_mappings` ADD CONSTRAINT `settings_special_even_updated_by_id_c46032ad_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `settings_special_events_mappings_is_active_ca791cbb` ON `settings_special_events_mappings` (`is_active`);
CREATE INDEX `settings_special_events_mappings_sort_order_b2dd3e4b` ON `settings_special_events_mappings` (`sort_order`);
ALTER TABLE `settings_transaction_code_details` ADD CONSTRAINT `settings_transaction__created_by_id_b7cf9fb1_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_transaction_code_details` ADD CONSTRAINT `settings_transaction_property_id_45b5cf3d_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_transaction_code_details` ADD CONSTRAINT `settings_transaction_source_system_id_86c10bcf_fk_dataops_s` FOREIGN KEY (`source_system_id`) REFERENCES `dataops_source_systems` (`id`);
ALTER TABLE `settings_transaction_code_details` ADD CONSTRAINT `settings_transaction__updated_by_id_559bc079_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_transaction_code_details` ADD CONSTRAINT `settings_transaction_mapping_id_8f39f422_fk_settings_` FOREIGN KEY (`mapping_id`) REFERENCES `settings_transaction_codes_mappings` (`id`);
CREATE INDEX `settings_transaction_code_details_is_active_54f55e4a` ON `settings_transaction_code_details` (`is_active`);
CREATE INDEX `settings_transaction_code_details_sort_order_1c4aa3bf` ON `settings_transaction_code_details` (`sort_order`);
ALTER TABLE `settings_transaction_codes_categories` ADD CONSTRAINT `settings_transaction__created_by_id_4217c9d9_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_transaction_codes_categories` ADD CONSTRAINT `settings_transaction_property_id_08f40074_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_transaction_codes_categories` ADD CONSTRAINT `settings_transaction__updated_by_id_c0d0ba92_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `settings_transaction_codes_categories_is_active_73f49627` ON `settings_transaction_codes_categories` (`is_active`);
CREATE INDEX `settings_transaction_codes_categories_sort_order_34fc27ba` ON `settings_transaction_codes_categories` (`sort_order`);
ALTER TABLE `settings_transaction_codes_mappings` ADD CONSTRAINT `settings_transaction__created_by_id_f5628819_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_transaction_codes_mappings` ADD CONSTRAINT `settings_transaction_group_id_3560aa82_fk_settings_` FOREIGN KEY (`group_id`) REFERENCES `settings_transaction_codes_categories` (`id`);
ALTER TABLE `settings_transaction_codes_mappings` ADD CONSTRAINT `settings_transaction_property_id_12f5ac6a_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_transaction_codes_mappings` ADD CONSTRAINT `settings_transaction__updated_by_id_98fdb360_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `settings_transaction_codes_mappings_is_active_ccbeda5c` ON `settings_transaction_codes_mappings` (`is_active`);
CREATE INDEX `settings_transaction_codes_mappings_sort_order_41b38978` ON `settings_transaction_codes_mappings` (`sort_order`);
ALTER TABLE `settings_travel_agent_details` ADD CONSTRAINT `settings_travel_agent_details_created_by_id_d1ba4084_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_travel_agent_details` ADD CONSTRAINT `settings_travel_agen_property_id_d07ef730_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_travel_agent_details` ADD CONSTRAINT `settings_travel_agen_source_system_id_9bb25911_fk_dataops_s` FOREIGN KEY (`source_system_id`) REFERENCES `dataops_source_systems` (`id`);
ALTER TABLE `settings_travel_agent_details` ADD CONSTRAINT `settings_travel_agent_details_updated_by_id_dee43cd1_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_travel_agent_details` ADD CONSTRAINT `settings_travel_agen_mapping_id_099f3344_fk_settings_` FOREIGN KEY (`mapping_id`) REFERENCES `settings_travel_agents_mappings` (`id`);
CREATE INDEX `settings_travel_agent_details_is_active_0707adc5` ON `settings_travel_agent_details` (`is_active`);
CREATE INDEX `settings_travel_agent_details_sort_order_b5f4f4ce` ON `settings_travel_agent_details` (`sort_order`);
ALTER TABLE `settings_travel_agents_categories` ADD CONSTRAINT `settings_travel_agent_created_by_id_6edd9535_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_travel_agents_categories` ADD CONSTRAINT `settings_travel_agen_property_id_58b61ab5_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_travel_agents_categories` ADD CONSTRAINT `settings_travel_agent_updated_by_id_ddb46e81_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_travel_agents_categories` ADD CONSTRAINT `settings_travel_agen_group_id_e8a241fb_fk_settings_` FOREIGN KEY (`group_id`) REFERENCES `settings_travel_agents_groups` (`id`);
CREATE INDEX `settings_travel_agents_categories_is_active_c4022560` ON `settings_travel_agents_categories` (`is_active`);
CREATE INDEX `settings_travel_agents_categories_sort_order_4509e3aa` ON `settings_travel_agents_categories` (`sort_order`);
ALTER TABLE `settings_travel_agents_groups` ADD CONSTRAINT `settings_travel_agents_groups_created_by_id_be6ea795_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_travel_agents_groups` ADD CONSTRAINT `settings_travel_agen_property_id_7f755eb8_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_travel_agents_groups` ADD CONSTRAINT `settings_travel_agents_groups_updated_by_id_f8aa7faa_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `settings_travel_agents_groups_is_active_da455d90` ON `settings_travel_agents_groups` (`is_active`);
CREATE INDEX `settings_travel_agents_groups_sort_order_57c13521` ON `settings_travel_agents_groups` (`sort_order`);
ALTER TABLE `settings_travel_agents_mappings` ADD CONSTRAINT `settings_travel_agen_category_id_2b0adcf7_fk_settings_` FOREIGN KEY (`category_id`) REFERENCES `settings_travel_agents_categories` (`id`);
ALTER TABLE `settings_travel_agents_mappings` ADD CONSTRAINT `settings_travel_agent_created_by_id_609e39d0_fk_users_id` FOREIGN KEY (`created_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `settings_travel_agents_mappings` ADD CONSTRAINT `settings_travel_agen_property_id_f16e695d_fk_propertie` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `settings_travel_agents_mappings` ADD CONSTRAINT `settings_travel_agent_updated_by_id_e95d3585_fk_users_id` FOREIGN KEY (`updated_by_id`) REFERENCES `users` (`id`);
CREATE INDEX `settings_travel_agents_mappings_is_active_d090ab3d` ON `settings_travel_agents_mappings` (`is_active`);
CREATE INDEX `settings_travel_agents_mappings_sort_order_03fa075d` ON `settings_travel_agents_mappings` (`sort_order`);
ALTER TABLE `token_blacklist_blacklistedtoken` ADD CONSTRAINT `token_blacklist_blac_token_id_3cc7fe56_fk_token_bla` FOREIGN KEY (`token_id`) REFERENCES `token_blacklist_outstandingtoken` (`id`);
ALTER TABLE `token_blacklist_outstandingtoken` ADD CONSTRAINT `token_blacklist_outstandingtoken_user_id_83bc629a_fk_users_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`);
ALTER TABLE `user_cluster_access` ADD CONSTRAINT `user_cluster_access_assigned_by_id_c4c1f73b_fk_users_id` FOREIGN KEY (`assigned_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `user_cluster_access` ADD CONSTRAINT `user_cluster_access_cluster_id_d056f360_fk_clusters_id` FOREIGN KEY (`cluster_id`) REFERENCES `clusters` (`id`);
ALTER TABLE `user_cluster_access` ADD CONSTRAINT `user_cluster_access_user_id_ef05f52e_fk_users_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`);
CREATE INDEX `user_cluster_access_is_active_d31a1d72` ON `user_cluster_access` (`is_active`);
ALTER TABLE `user_organization_access` ADD CONSTRAINT `user_organization_access_assigned_by_id_321094f7_fk_users_id` FOREIGN KEY (`assigned_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `user_organization_access` ADD CONSTRAINT `user_organization_ac_organization_id_5964ed9d_fk_organizat` FOREIGN KEY (`organization_id`) REFERENCES `organizations` (`id`);
ALTER TABLE `user_organization_access` ADD CONSTRAINT `user_organization_access_user_id_29959aac_fk_users_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`);
CREATE INDEX `user_organization_access_is_active_40ec95d0` ON `user_organization_access` (`is_active`);
ALTER TABLE `user_property_access` ADD CONSTRAINT `user_property_access_assigned_by_id_959fda89_fk_users_id` FOREIGN KEY (`assigned_by_id`) REFERENCES `users` (`id`);
ALTER TABLE `user_property_access` ADD CONSTRAINT `user_property_access_property_id_1945691e_fk_properties_id` FOREIGN KEY (`property_id`) REFERENCES `properties` (`id`);
ALTER TABLE `user_property_access` ADD CONSTRAINT `user_property_access_user_id_938ab48c_fk_users_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`);
CREATE INDEX `user_property_access_is_active_c4a21eba` ON `user_property_access` (`is_active`);
ALTER TABLE `users_groups` ADD CONSTRAINT `users_groups_user_id_group_id_fc7788e8_uniq` UNIQUE (`user_id`, `group_id`);
ALTER TABLE `users_groups` ADD CONSTRAINT `users_groups_user_id_f500bee5_fk_users_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`);
ALTER TABLE `users_groups` ADD CONSTRAINT `users_groups_group_id_2f3517aa_fk_auth_group_id` FOREIGN KEY (`group_id`) REFERENCES `auth_group` (`id`);
ALTER TABLE `users_user_permissions` ADD CONSTRAINT `users_user_permissions_user_id_permission_id_3b86cbdf_uniq` UNIQUE (`user_id`, `permission_id`);
ALTER TABLE `users_user_permissions` ADD CONSTRAINT `users_user_permissions_user_id_92473840_fk_users_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`);
ALTER TABLE `users_user_permissions` ADD CONSTRAINT `users_user_permissio_permission_id_6d08dcd2_fk_auth_perm` FOREIGN KEY (`permission_id`) REFERENCES `auth_permission` (`id`);

-- cache table (python manage.py createcachetable): login lock-out counters, site information
CREATE TABLE `django_cache` (
  `cache_key` varchar(255) NOT NULL PRIMARY KEY,
  `value` longtext NOT NULL,
  `expires` datetime(6) NOT NULL
);
CREATE INDEX `django_cache_expires` ON `django_cache` (`expires`);

-- every migration above is now applied
INSERT INTO `django_migrations` (`app`, `name`, `applied`) VALUES
  ('propertycore', '0001_initial', '2026-12-05 15:09:33'),
  ('contenttypes', '0001_initial', '2026-12-05 15:09:33'),
  ('contenttypes', '0002_remove_content_type_name', '2026-12-05 15:09:33'),
  ('auth', '0001_initial', '2026-12-05 15:09:33'),
  ('auth', '0002_alter_permission_name_max_length', '2026-12-05 15:09:33'),
  ('auth', '0003_alter_user_email_max_length', '2026-12-05 15:09:33'),
  ('auth', '0004_alter_user_username_opts', '2026-12-05 15:09:33'),
  ('auth', '0005_alter_user_last_login_null', '2026-12-05 15:09:33'),
  ('auth', '0006_require_contenttypes_0002', '2026-12-05 15:09:33'),
  ('auth', '0007_alter_validators_add_error_messages', '2026-12-05 15:09:33'),
  ('auth', '0008_alter_user_username_max_length', '2026-12-05 15:09:33'),
  ('auth', '0009_alter_user_last_name_max_length', '2026-12-05 15:09:33'),
  ('auth', '0010_alter_group_name_max_length', '2026-12-05 15:09:33'),
  ('auth', '0011_update_proxy_permissions', '2026-12-05 15:09:33'),
  ('auth', '0012_alter_user_first_name_max_length', '2026-12-05 15:09:33'),
  ('usercore', '0001_initial', '2026-12-05 15:09:33'),
  ('admin', '0001_initial', '2026-12-05 15:09:33'),
  ('admin', '0002_logentry_remove_auto_add', '2026-12-05 15:09:33'),
  ('admin', '0003_logentry_add_action_flag_choices', '2026-12-05 15:09:33'),
  ('analyticmetrics', '0001_initial', '2026-12-05 15:09:33'),
  ('analyticskpi', '0001_initial', '2026-12-05 15:09:33'),
  ('analyticskpi', '0002_initial', '2026-12-05 15:09:33'),
  ('coresecurity', '0001_initial', '2026-12-05 15:09:33'),
  ('coresecurity', '0002_initial', '2026-12-05 15:09:33'),
  ('coresecurity', '0003_initial', '2026-12-05 15:09:33'),
  ('propertycore', '0002_initial', '2026-12-05 15:09:33'),
  ('propertycore', '0003_property_attributes', '2026-12-05 15:09:33'),
  ('propertycore', '0004_property_profile_view', '2026-12-05 15:09:33'),
  ('propertycore', '0005_property_country_codes', '2026-12-05 15:09:33'),
  ('propertycore', '0006_organization_mapping_template', '2026-12-05 15:09:33'),
  ('propertycore', '0007_plain_number_values', '2026-12-05 15:09:33'),
  ('propertycore', '0008_clusters', '2026-12-05 15:09:33'),
  ('propertycore', '0009_clusters_from_attribute', '2026-12-05 15:09:33'),
  ('propertycore', '0010_status_attribute_off', '2026-12-05 15:09:33'),
  ('propertycore', '0011_organization_details_cluster_code', '2026-12-05 15:09:33'),
  ('dataopsfiles', '0001_initial', '2026-12-05 15:09:33'),
  ('dataopsfiles', '0002_initial', '2026-12-05 15:09:33'),
  ('dataopsfiles', '0003_uploads_and_reload_requests', '2026-12-05 15:09:33'),
  ('dataopsfiles', '0004_upload_loaded_at', '2026-12-05 15:09:33'),
  ('demos', '0001_initial', '2026-12-05 15:09:33'),
  ('jobs', '0001_initial', '2026-12-05 15:09:33'),
  ('notificationsannouncements', '0001_initial', '2026-12-05 15:09:33'),
  ('notificationsannouncements', '0002_initial', '2026-12-05 15:09:33'),
  ('notificationsannouncements', '0003_audience', '2026-12-05 15:09:33'),
  ('notificationsinbox', '0001_initial', '2026-12-05 15:09:33'),
  ('notificationsinbox', '0002_initial', '2026-12-05 15:09:33'),
  ('settingsmappings', '0001_initial', '2026-12-05 15:09:33'),
  ('settingsmappings', '0002_initial', '2026-12-05 15:09:33'),
  ('settingsmappings', '0003_source_profiles', '2026-12-05 15:09:33'),
  ('planningbudget', '0001_initial', '2026-12-05 15:09:33'),
  ('planningbudget', '0002_version_scope_capacity', '2026-12-05 15:09:33'),
  ('planningbudget', '0003_daily_phasing', '2026-12-05 15:09:33'),
  ('planningbudget', '0004_line_currency', '2026-12-05 15:09:33'),
  ('planningbudget', '0005_approval_request', '2026-12-05 15:09:33'),
  ('planningbudget', '0006_version_kind', '2026-12-05 15:09:33'),
  ('settingsmappings', '0004_operasyncstate', '2026-12-05 15:09:33'),
  ('settingsmappings', '0005_operations_domains', '2026-12-05 15:09:33'),
  ('settingsmappings', '0006_source_systems', '2026-12-05 15:09:33'),
  ('settingsmappings', '0007_calendars', '2026-12-05 15:09:33'),
  ('planningforecast', '0001_system_forecast', '2026-12-05 15:09:33'),
  ('powerbiembedded', '0001_initial', '2026-12-05 15:09:33'),
  ('powerbiembedded', '0002_initial', '2026-12-05 15:09:33'),
  ('profilecore', '0001_initial', '2026-12-05 15:09:33'),
  ('profilecore', '0002_initial', '2026-12-05 15:09:33'),
  ('profilecore', '0003_job_titles', '2026-12-05 15:09:33'),
  ('profilecore', '0004_seed_job_titles', '2026-12-05 15:09:33'),
  ('sessions', '0001_initial', '2026-12-05 15:09:33'),
  ('siteinfo', '0001_initial', '2026-12-05 15:09:33'),
  ('siteinfo', '0002_alter_siteinformation_login_headline_and_more', '2026-12-05 15:09:33'),
  ('siteinfo', '0003_alter_siteinformation_legal_notice', '2026-12-05 15:09:33'),
  ('siteinfo', '0004_siteinformation_privacy_text_and_more', '2026-12-05 15:09:33'),
  ('token_blacklist', '0001_initial', '2026-12-05 15:09:33'),
  ('token_blacklist', '0002_outstandingtoken_jti_hex', '2026-12-05 15:09:33'),
  ('token_blacklist', '0003_auto_20171017_2007', '2026-12-05 15:09:33'),
  ('token_blacklist', '0004_auto_20171017_2013', '2026-12-05 15:09:33'),
  ('token_blacklist', '0005_remove_outstandingtoken_jti', '2026-12-05 15:09:33'),
  ('token_blacklist', '0006_auto_20171017_2113', '2026-12-05 15:09:33'),
  ('token_blacklist', '0007_auto_20171017_2214', '2026-12-05 15:09:33'),
  ('token_blacklist', '0008_migrate_to_bigautofield', '2026-12-05 15:09:33'),
  ('token_blacklist', '0010_fix_migrate_to_bigautofield', '2026-12-05 15:09:33'),
  ('token_blacklist', '0011_linearizes_history', '2026-12-05 15:09:33'),
  ('token_blacklist', '0012_alter_outstandingtoken_user', '2026-12-05 15:09:33'),
  ('token_blacklist', '0013_alter_blacklistedtoken_options_and_more', '2026-12-05 15:09:33'),
  ('usercore', '0002_owner_role_single_superuser', '2026-12-05 15:09:33'),
  ('usercore', '0003_userclusteraccess_userorganizationaccess', '2026-12-05 15:09:33'),
  ('usercore', '0004_allow_site_team', '2026-12-05 15:09:33');

SET FOREIGN_KEY_CHECKS = 1;
