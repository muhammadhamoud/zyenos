from django.apps import AppConfig


class PlanningForecastConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.planning.forecast'
    label = 'planningforecast'
    verbose_name = 'Forecast'
