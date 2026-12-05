from .base import *  # noqa: F401,F403

DEBUG = True
SECRET_KEY = SECRET_KEY or 'dev-only-insecure-key'  # noqa: F405
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
TAILWIND_USE_CDN = env_bool('TAILWIND_USE_CDN', True)  # noqa: F405

try:
    import django_browser_reload  # noqa: F401
except ImportError:  # optional dev tool (requirements-dev.txt)
    pass
else:
    INSTALLED_APPS += ['django_browser_reload']  # noqa: F405
    MIDDLEWARE += ['django_browser_reload.middleware.BrowserReloadMiddleware']  # noqa: F405
