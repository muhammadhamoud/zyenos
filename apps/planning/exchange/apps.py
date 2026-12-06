from django.apps import AppConfig


class PlanningExchangeConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.planning.exchange'
    label = 'planningexchange'
    verbose_name = 'Exchange rates'
