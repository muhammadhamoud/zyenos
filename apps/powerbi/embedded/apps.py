from django.apps import AppConfig


class PowerBIEmbeddedConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.powerbi.embedded'
    label = 'powerbiembedded'
    verbose_name = 'Power BI Embedded'

    def ready(self):
        from apps.powerbi.embedded import signals  # noqa: F401  (Reports menu cache invalidation)
