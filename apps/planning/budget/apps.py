from django.apps import AppConfig


class PlanningBudgetConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.planning.budget'
    label = 'planningbudget'
    verbose_name = 'Budget'
