from django.apps import AppConfig


class CoreCommonConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.core.common'
    label = 'corecommon'
    verbose_name = 'Core Common'

    def ready(self):
        from django.db.models.signals import post_migrate, pre_migrate

        from .charset import before_migrate
        from .schemas import after_migrate

        # Before `migrate` (MySQL/MariaDB only): database and tables utf8mb4, so seeded text like "→" fits.
        pre_migrate.connect(before_migrate, dispatch_uid='corecommon.mysql_utf8mb4')
        # After `migrate`: tables of the apps in settings.DB_APP_SCHEMAS go to their own schema.
        post_migrate.connect(after_migrate, dispatch_uid='corecommon.app_schemas')
