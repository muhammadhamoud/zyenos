from django.apps import AppConfig


class SiteInfoConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.core.siteinfo'
    label = 'siteinfo'
    verbose_name = 'Site information'

    def ready(self):
        from apps.core.siteinfo import signals  # noqa: F401 - clears the cached site information on save
