from django.apps import AppConfig


class PropertiesCoreConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.properties.core'
    label = 'propertycore'
    verbose_name = 'Properties'

    def ready(self):
        from apps.properties.core import signals  # noqa: F401  (new organizations get the standard attributes)
