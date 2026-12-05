from django.apps import AppConfig


class DemosConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.demos'
    label = 'demos'
    verbose_name = 'Demo data and load tests'
