"""
Shared settings. Every value that differs per environment comes from the environment
(.env is loaded for local development; real environment variables take precedence).

Database layout (see README "Database"):
    one PostgreSQL database (default `opera`) shared with the ROI loader.
    - schema `portal`     : everything Django owns (users, properties, mappings, ...)
    - schema `config`     : Opera configuration loaded by roi_loader (read-only for Django)
    - schema `reporting`  : SQL views for dashboards (read-only for Django, created later)
"""

from datetime import timedelta
from pathlib import Path
import os
import sys

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / '.env')


def env_bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {'1', 'true', 'yes', 'on'}


def env_list(name: str, default: str = '') -> list[str]:
    return [item.strip() for item in os.getenv(name, default).split(',') if item.strip()]


APP_NAME = 'Zyenth'
APP_SLOGAN = "Built for What's Next."
APP_LOGO = 'img/logo.svg'
# Defaults only: Django admin > Site information overrides them (apps/core/siteinfo).
APP_COMPANY = os.getenv('APP_COMPANY', '')   # legal owner in the sign-in notices; empty: the site name
APP_LOGO_STATIC = ''                         # a static image as the default logo; empty: the built-in mark

SECRET_KEY = os.getenv('DJANGO_SECRET_KEY', '')
DEBUG = env_bool('DJANGO_DEBUG', False)
ALLOWED_HOSTS = env_list('DJANGO_ALLOWED_HOSTS', '127.0.0.1,localhost')
CSRF_TRUSTED_ORIGINS = env_list('DJANGO_CSRF_TRUSTED_ORIGINS')

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.humanize',
    'django.forms',  # built-in widget templates for FORM_RENDERER below
    'corsheaders',
    'rest_framework',
    'rest_framework_simplejwt',
    'rest_framework_simplejwt.token_blacklist',
    'drf_spectacular',
    'django_filters',

    'apps.core.common.apps.CoreCommonConfig',
    'apps.core.security.apps.CoreSecurityConfig',
    'apps.core.siteinfo.apps.SiteInfoConfig',       # site name, subtitle, logo, sign-in texts and notices (Django admin)
    'apps.properties.core.apps.PropertiesCoreConfig',
    'apps.usermanagement.users.apps.UserManagementUsersConfig',
    'apps.usermanagement.profiles.apps.UserManagementProfilesConfig',
    'apps.usermanagement.roles.apps.UserManagementRolesConfig',
    'apps.analytics.metrics.apps.AnalyticsMetricsConfig',
    'apps.notifications.inbox.apps.NotificationsInboxConfig',
    'apps.notifications.announcements.apps.NotificationsAnnouncementsConfig',
    'apps.powerbi.embedded.apps.PowerBIEmbeddedConfig',
    'apps.dataops.files.apps.DataOpsFilesConfig',
    'apps.planning.budget.apps.PlanningBudgetConfig',
    'apps.planning.forecast.apps.PlanningForecastConfig',
    'apps.planning.exchange.apps.PlanningExchangeConfig',
    'apps.helpcenter.apps.HelpCenterConfig',
    'apps.settings.mappings.apps.SettingsMappingsConfig',
    'apps.api.apps.ApiConfig',
    'apps.jobs.apps.JobsConfig',            # background jobs (code syncs, standard mappings): apps/jobs/runner.py
    'apps.demos.apps.DemosConfig',          # demo data and load tests (commands refuse unless DEMOS_ALLOWED)
    'apps.usage.apps.UsageConfig',          # usage report: page views and sign-ins (/app/usage)
    'apps.finance.apps.FinanceConfig',      # plans, contracts, invoices, payments (/app/finance, public /billing/...)
]

MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'apps.api.app.middleware.AngularRedirectMiddleware',  # Django pages with an Angular version -> /app/...
    'apps.core.common.middleware.UserPreferencesMiddleware',  # profile language + timezone
    'apps.core.common.middleware.DownloadDoneCookieMiddleware',  # stops the navbar loader after a file download
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'apps.api.middleware.RequestIDMiddleware',
    'apps.usage.middleware.PageViewMiddleware',   # records the Django pages signed-in users open (usage report)
]

ROOT_URLCONF = 'config.urls'
# Widget templates may live in templates/widgets/ (property pickers), so render forms with TEMPLATES.
FORM_RENDERER = 'django.forms.renderers.TemplatesSetting'
WSGI_APPLICATION = 'config.wsgi.application'
ASGI_APPLICATION = 'config.asgi.application'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'apps.core.common.context_processors.global_ui',
                'apps.core.common.context_processors.app_navigation',
                'apps.powerbi.embedded.context_processors.report_menu',
                'apps.helpcenter.context_processors.help_menu',
            ],
        },
    },
]

# --------------------------------------------------------------------------- database
DB_SCHEMA = os.getenv('DB_SCHEMA', 'portal')
# Apps whose tables live in a schema of their own, next to Django's schema (app label -> schema).
# scripts/app_schemas.sql (as postgres) creates the schemas; `migrate` then moves the tables there
# (apps.core.common.schemas). All of them are on the search path, so Django finds them unqualified.
DB_APP_SCHEMAS = {
    'settingsmappings': os.getenv('DB_SETTINGS_SCHEMA', 'settings'),   # mapping hierarchies and codes
    'powerbiembedded': os.getenv('DB_POWERBI_SCHEMA', 'powerbi'),      # reports, groups, subscriptions, audit
    'dataopsfiles': os.getenv('DB_DATAOPS_SCHEMA', 'dataops'),         # files, uploads, loads, reload requests
    'planningexchange': os.getenv('DB_PLANNING_SCHEMA', 'planning'),   # currencies, exchange rate tables and rates
}
DB_SEARCH_PATH = list(dict.fromkeys([DB_SCHEMA, *DB_APP_SCHEMAS.values()]))
OPERA_CONFIG_SCHEMA = os.getenv('OPERA_CONFIG_SCHEMA', 'config')
# Optional password on the property setup workbook's sheet protection (empty: locked without a password).
SETUP_WORKBOOK_PASSWORD = os.getenv('SETUP_WORKBOOK_PASSWORD', '')
# The Standard organization and its master property: the standard mappings new properties copy (setup_standard).
STANDARD_ORGANIZATION_CODE = os.getenv('STANDARD_ORGANIZATION_CODE', 'STANDARD')
STANDARD_PROPERTY_CODE = os.getenv('STANDARD_PROPERTY_CODE', 'STANDARD')
# Demo data and load tests (apps/demos): the demo_* commands refuse to run unless this is true.
# Use them on a copy of the database, never on the one people work in.
# Background jobs (apps/jobs): 'thread' runs them inside the web server (nothing else to start),
# 'worker' leaves them to `python manage.py run_jobs` in its own process.
JOBS_MODE = os.getenv('JOBS_MODE', 'thread')
JOBS_THREADS = int(os.getenv('JOBS_THREADS', '2'))
JOBS_STALE_MINUTES = int(os.getenv('JOBS_STALE_MINUTES', '15'))
DEMOS_ALLOWED = os.getenv('DEMOS_ALLOWED', 'False').lower() in ('1', 'true', 'yes')
DEMOS_PASSWORD = os.getenv('DEMOS_PASSWORD', '')   # password of the demo users; random (printed) when empty
OPERA_REPORTING_SCHEMA = os.getenv('OPERA_REPORTING_SCHEMA', 'reporting')
OPERA_DASHBOARD_SCHEMA = os.getenv('OPERA_DASHBOARD_SCHEMA', 'dashboard')  # scripts/dashboard_views.sql

# Data Management: the ROI loader's inbox (same folders as its LANDING_DIR) and its timing.
ROI_LANDING_DIR = Path(os.getenv('ROI_LANDING_DIR', str(BASE_DIR.parent.parent / 'data' / 'incoming')))
ROI_FILE_DUE_HOUR = int(os.getenv('ROI_FILE_DUE_HOUR', '8'))        # business date D is due on D+1 at this hour
ROI_LOADER_DAYS_BACK = int(os.getenv('ROI_LOADER_DAYS_BACK', '7'))  # the scheduled load's --days-back window
ROI_COVER_DAYS = int(os.getenv('ROI_COVER_DAYS', '3'))              # a daily file also carries this many past days
ROI_UPLOAD_MAX_MB = int(os.getenv('ROI_UPLOAD_MAX_MB', '1024'))

# Two databases, each with its own engine, server and login:
#   default  the PORTAL: Django's tables (users, properties, mappings, budgets, ...). Any engine below.
#   opera    the HOTEL DATA the ROI loader writes (config, reservation, etl, dashboard, reporting). The portal only
#            reads it, except the tables it publishes to (dashboard.budget, dashboard.forecast,
#            dashboard.system_forecast). Its SQL is PostgreSQL. With another engine, or none, the portal runs
#            without hotel data (apps.core.common.dbvendor.opera_data_available()).
# They may share one server (local), or not; nothing joins across them. Django migrates `default` only
# (config.db_router). Engines (DB_ENGINE, OPERA_DB_ENGINE):
#   django.db.backends.postgresql  default
#   django.db.backends.mysql       MySQL 8 / MariaDB 10.5+ (pip install mysqlclient, or PyMySQL)
#   mssql                          SQL Server 2016+ / Azure SQL (pip install mssql-django; ODBC Driver 18)
#   django.db.backends.sqlite3     tests and quick local checks (NAME is the file path)
DEFAULT_PORTS = {'postgresql': '5432', 'mysql': '3306', 'mssql': '1433', 'sqlite': ''}


def _vendor(engine: str) -> str:
    engine = engine.lower()
    return ('mysql' if 'mysql' in engine else 'mssql' if 'mssql' in engine or 'sql_server' in engine
            else 'sqlite' if 'sqlite' in engine else 'postgresql')


def _db_options(vendor: str, prefix: str, search_path=None) -> dict:
    if vendor == 'mssql':
        return {'driver': os.getenv(f'{prefix}ODBC_DRIVER', 'ODBC Driver 18 for SQL Server'),
                'extra_params': os.getenv(f'{prefix}ODBC_EXTRA_PARAMS', 'Encrypt=yes;TrustServerCertificate=no')}
    if vendor == 'mysql':
        try:
            import MySQLdb  # noqa: F401  (mysqlclient)
        except ImportError:  # hosts that cannot build mysqlclient: PyMySQL stands in for it
            import pymysql
            pymysql.version_info = (2, 2, 1, 'final', 0)
            pymysql.install_as_MySQLdb()
        return {'charset': 'utf8mb4', 'init_command': "SET sql_mode='STRICT_TRANS_TABLES'"}
    if vendor == 'postgresql' and search_path:
        return {'options': f'-c search_path={",".join(search_path)}'}
    return {}


def _env(name: str, default: str = '') -> str:
    return os.getenv(name, default).strip().strip('"\'')


# ---- default: the portal
DB_ENGINE = _env('DB_ENGINE', 'django.db.backends.postgresql')
DB_VENDOR = _vendor(DB_ENGINE)
DB_IS_MYSQL = DB_VENDOR == 'mysql'
if DB_VENDOR != 'postgresql':
    DB_APP_SCHEMAS = {}   # app schemas (search_path) are a PostgreSQL feature: elsewhere all tables share one schema
# PostgreSQL: unqualified names resolve to Django's own schema first (new tables and django_migrations go
# there), then the app schemas. A schema that does not exist yet is skipped.
_PORTAL = {
    'ENGINE': DB_ENGINE,
    'NAME': _env('DB_NAME', 'portal'),
    'USER': _env('DB_USER', 'postgres'),
    'PASSWORD': os.getenv('DB_PASSWORD', ''),
    'HOST': _env('DB_HOST', '127.0.0.1'),
    'PORT': _env('DB_PORT', DEFAULT_PORTS[DB_VENDOR]),
    'CONN_MAX_AGE': int(os.getenv('DB_CONN_MAX_AGE', '60')),
    'CONN_HEALTH_CHECKS': True,
    'OPTIONS': _db_options(DB_VENDOR, 'DB_', DB_SEARCH_PATH),
}

# ---- opera: the hotel data. Server, port and login default to the portal's (same server, same login);
# OPERA_DB_NAME empty (or OPERA_DB_ENGINE=none) means there is no hotel data at all.
OPERA_DB_ENGINE = _env('OPERA_DB_ENGINE', 'django.db.backends.postgresql')
# Default: a database "opera" next to a PostgreSQL portal (the local layout). With another portal engine (e.g. MySQL on
# shared hosting) there is no hotel data unless OPERA_DB_NAME (and OPERA_DB_HOST, ...) are set explicitly; otherwise the
# portal would try a PostgreSQL server that is not there and log a warning every minute.
OPERA_DB_NAME = _env('OPERA_DB_NAME', 'opera' if DB_VENDOR == 'postgresql' else '')
OPERA_DB_ENABLED = bool(OPERA_DB_NAME) and OPERA_DB_ENGINE.lower() not in ('', 'none', 'off')
OPERA_DB_VENDOR = _vendor(OPERA_DB_ENGINE) if OPERA_DB_ENABLED else ''

DATABASES = {'default': _PORTAL}
if OPERA_DB_ENABLED:
    _same_server = OPERA_DB_VENDOR == DB_VENDOR
    DATABASES['opera'] = {
        'ENGINE': OPERA_DB_ENGINE,
        'NAME': OPERA_DB_NAME,
        'USER': _env('OPERA_DB_USER', _PORTAL['USER'] if _same_server else ''),
        'PASSWORD': os.getenv('OPERA_DB_PASSWORD', _PORTAL['PASSWORD'] if _same_server else ''),
        'HOST': _env('OPERA_DB_HOST', _PORTAL['HOST'] if _same_server else ''),
        'PORT': _env('OPERA_DB_PORT', DEFAULT_PORTS[OPERA_DB_VENDOR]),
        'CONN_MAX_AGE': int(os.getenv('OPERA_DB_CONN_MAX_AGE', os.getenv('DB_CONN_MAX_AGE', '60'))),
        'CONN_HEALTH_CHECKS': True,
        'OPTIONS': _db_options(OPERA_DB_VENDOR, 'OPERA_DB_'),
    }
DATABASE_ROUTERS = ['config.db_router.DatabaseRouter']

AUTH_USER_MODEL = 'usercore.User'
AUTHENTICATION_BACKENDS = ['apps.usermanagement.users.backends.EmailOrUsernameModelBackend']

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 10}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'en'
LANGUAGES = [('en', 'English'), ('ar', 'Arabic')]  # Profile.locale choices; see UserPreferencesMiddleware
TIME_ZONE = 'Asia/Dubai'
USE_I18N = True
USE_TZ = True

STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / os.getenv('STATIC_ROOT', 'staticfiles')
STATICFILES_DIRS = [BASE_DIR / 'static']
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / os.getenv('MEDIA_ROOT', 'media')
# Django serves /media/ itself when DEBUG is on, or when SERVE_MEDIA=True (hosts where no front web server
# serves the folder, e.g. cPanel/Passenger). Fine for avatars and logos; a front server is faster for heavy use.
SERVE_MEDIA = env_bool('SERVE_MEDIA', False)
# Files that must not be public (help center attachments, ticket files): outside MEDIA_ROOT, served only by
# views that check access. Back this folder up with media/.
PRIVATE_MEDIA_ROOT = BASE_DIR / os.getenv('PRIVATE_MEDIA_ROOT', 'private_media')
HELP_MAX_UPLOAD_MB = int(os.getenv('HELP_MAX_UPLOAD_MB', '25'))

# A form posts one field per ticked item (e.g. a user's properties, a portfolio, report access). Django's
# default of 1,000 fields fails with TooManyFieldsSent once more than ~1,000 properties are ticked; the
# portal is built for ~10,000 properties, so allow that many plus room for the rest of the form.
DATA_UPLOAD_MAX_NUMBER_FIELDS = int(os.getenv('DATA_UPLOAD_MAX_NUMBER_FIELDS', '25000'))
STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'config.storage.StaticStorage'},   # see config/storage.py
}
if len(sys.argv) > 1 and sys.argv[1] == 'test':
    # Tests render pages without running collectstatic first: plain static names, no manifest needed.
    STORAGES['staticfiles'] = {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'}

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
LOGIN_URL = 'login'
# The Angular app is the front end (apps/api/app/middleware.py): Django pages it has redirect to /app/...; the Django
# templates stay as the backup (ANGULAR_FRONTEND=False for everyone, ?classic=1 for one session).
ANGULAR_FRONTEND = os.getenv('ANGULAR_FRONTEND', 'True').lower() in ('1', 'true', 'yes')
# Usage report (apps/usage): page views and sign-ins, kept USAGE_RETENTION_DAYS (manage.py prune_usage).
USAGE_TRACKING = env_bool('USAGE_TRACKING', True)
USAGE_RETENTION_DAYS = int(os.getenv('USAGE_RETENTION_DAYS', '400'))
LOGIN_REDIRECT_URL = '/app/' if ANGULAR_FRONTEND else 'analytics:metrics'   # the Dashboard page
LOGOUT_REDIRECT_URL = 'login'
EMAIL_BACKEND = os.getenv('EMAIL_BACKEND', 'django.core.mail.backends.console.EmailBackend')
DEFAULT_FROM_EMAIL = os.getenv('DEFAULT_FROM_EMAIL', 'Zyenth <noreply@example.com>')
# The site's public address, for links in e-mails sent without a request (finance: invoice and contract links from
# the daily billing run). No trailing slash, e.g. https://portal.example.com
SITE_URL = os.getenv('SITE_URL', 'http://localhost:8000').rstrip('/')
FINANCE_BCC = [a.strip() for a in os.getenv('FINANCE_BCC', '').split(',') if a.strip()]   # copy of every finance e-mail
# Card payments (apps/finance/stripe_pay.py): empty key = off. Webhook endpoint: <SITE_URL>/billing/stripe/webhook/
STRIPE_SECRET_KEY = os.getenv('STRIPE_SECRET_KEY', '')
STRIPE_WEBHOOK_SECRET = os.getenv('STRIPE_WEBHOOK_SECRET', '')
# SMTP (used when EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend), e.g. welcome e-mails.
EMAIL_HOST = os.getenv('EMAIL_HOST', 'localhost')
EMAIL_PORT = int(os.getenv('EMAIL_PORT', '587'))
EMAIL_HOST_USER = os.getenv('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.getenv('EMAIL_HOST_PASSWORD', '')
EMAIL_USE_TLS = os.getenv('EMAIL_USE_TLS', 'True').lower() in ('1', 'true', 'yes')
EMAIL_USE_SSL = os.getenv('EMAIL_USE_SSL', 'False').lower() in ('1', 'true', 'yes')  # port 465; don't combine with TLS
EMAIL_TIMEOUT = int(os.getenv('EMAIL_TIMEOUT', '15'))

# --------------------------------------------------------------------------- security
# Signed in for one working day: the session ends after 8 hours or when the browser closes, whichever comes first
# (no "Remember me"; browsers still fill the e-mail and password: autocomplete username / current-password).
SESSION_COOKIE_AGE = 60 * 60 * 8
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SAMESITE = 'Lax'
SESSION_COOKIE_SECURE = env_bool('SESSION_COOKIE_SECURE', not DEBUG)
CSRF_COOKIE_SECURE = env_bool('CSRF_COOKIE_SECURE', not DEBUG)
SECURE_SSL_REDIRECT = env_bool('SECURE_SSL_REDIRECT', False)
SECURE_HSTS_SECONDS = int(os.getenv('SECURE_HSTS_SECONDS', '0'))
SECURE_HSTS_INCLUDE_SUBDOMAINS = SECURE_HSTS_SECONDS > 0
SECURE_HSTS_PRELOAD = False
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'same-origin'
X_FRAME_OPTIONS = 'SAMEORIGIN'
if env_bool('USE_X_FORWARDED_PROTO', False):
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

# Failed logins per (username, IP) before a temporary lock-out (apps.usermanagement.users.throttle).
LOGIN_FAILURE_LIMIT = int(os.getenv('LOGIN_FAILURE_LIMIT', '5'))
LOGIN_LOCKOUT_SECONDS = int(os.getenv('LOGIN_LOCKOUT_SECONDS', '900'))

CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.db.DatabaseCache',
        'LOCATION': 'django_cache',
    }
}

TAILWIND_USE_CDN = env_bool('TAILWIND_USE_CDN', False)

# --------------------------------------------------------------------------- Power BI
# The Reports menu (report groups and reports a user may open) is cached per user and scope for this long; any
# change to reports, groups, subscriptions or roles clears it at once (apps.powerbi.embedded.menu_cache). 0 = off.
REPORT_MENU_CACHE_SECONDS = int(os.getenv('REPORT_MENU_CACHE_SECONDS', '600'))
POWERBI_TENANT_ID = os.getenv('POWERBI_TENANT_ID', '')
POWERBI_CLIENT_ID = os.getenv('POWERBI_CLIENT_ID', '')
POWERBI_CLIENT_SECRET = os.getenv('POWERBI_CLIENT_SECRET', '')
POWERBI_SCOPE = os.getenv('POWERBI_SCOPE', 'https://analysis.windows.net/powerbi/api/.default')
POWERBI_API_BASE_URL = os.getenv('POWERBI_API_BASE_URL', 'https://api.powerbi.com/v1.0/myorg')
POWERBI_AUTHORITY_URL = os.getenv('POWERBI_AUTHORITY_URL', 'https://login.microsoftonline.com')
# Name of the Power BI RLS role that filters by property (resort code). Empty = no RLS identity.
POWERBI_RLS_ROLE = os.getenv('POWERBI_RLS_ROLE', '')

# --------------------------------------------------------------------------- REST API
CORS_ALLOWED_ORIGINS = env_list('CORS_ALLOWED_ORIGINS', 'http://localhost:4200,http://127.0.0.1:4200')
CORS_ALLOW_CREDENTIALS = True
CORS_URLS_REGEX = r'^/api/.*$'

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'rest_framework_simplejwt.authentication.JWTAuthentication',
        'rest_framework.authentication.SessionAuthentication',
    ),
    'DEFAULT_PERMISSION_CLASSES': ('rest_framework.permissions.IsAuthenticated',),
    'DEFAULT_PAGINATION_CLASS': 'apps.api.pagination.StandardPageNumberPagination',
    'DEFAULT_RENDERER_CLASSES': ('apps.api.renderers.StandardJSONRenderer',),
    'DEFAULT_FILTER_BACKENDS': (
        'django_filters.rest_framework.DjangoFilterBackend',
        'rest_framework.filters.SearchFilter',
        'rest_framework.filters.OrderingFilter',
    ),
    'DEFAULT_SCHEMA_CLASS': 'drf_spectacular.openapi.AutoSchema',
    'DEFAULT_THROTTLE_CLASSES': (
        'rest_framework.throttling.AnonRateThrottle',
        'rest_framework.throttling.UserRateThrottle',
    ),
    'DEFAULT_THROTTLE_RATES': {
        'anon': os.getenv('DRF_ANON_THROTTLE', '60/hour'),
        'user': os.getenv('DRF_USER_THROTTLE', '2000/hour'),
        'login': os.getenv('DRF_LOGIN_THROTTLE', '10/minute'),
    },
}

SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=int(os.getenv('JWT_ACCESS_MINUTES', '15'))),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=int(os.getenv('JWT_REFRESH_DAYS', '1'))),
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': True,
}

SPECTACULAR_SETTINGS = {
    'TITLE': 'Zyenth API',
    'DESCRIPTION': 'API for Zyenth dashboard, mobile and integration clients.',
    'VERSION': '1.0.0',
    'SERVE_INCLUDE_SCHEMA': False,
}

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {'verbose': {'format': '%(levelname)s %(asctime)s %(name)s %(message)s'}},
    'handlers': {'console': {'class': 'logging.StreamHandler', 'formatter': 'verbose'}},
    'root': {'handlers': ['console'], 'level': os.getenv('LOG_LEVEL', 'INFO')},
}
