from django.apps import AppConfig


class UsageConfig(AppConfig):
    """Usage report: page views and sign-ins of the portal's users (/usage/)."""
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.usage'
    label = 'usage'
    verbose_name = 'Usage report'

    def ready(self):
        from . import signals  # noqa: F401  (records sign-ins and failed sign-ins)
