"""
Two databases (config/settings/base.py): `default` holds the portal, `opera` the hotel data of the ROI loader.

Models live in `default`. A model of hotel data (unmanaged, e.g. analytics MetricsData) says so with
`OPERA_DATA = True` and is read from `opera`. Django never migrates `opera`: the ROI loader owns its tables, and
scripts/dashboard_views.sql the few the portal writes to. Nothing may relate rows across the two databases.
"""

OPERA = 'opera'


class DatabaseRouter:
    def db_for_read(self, model, **hints):
        return OPERA if getattr(model, 'OPERA_DATA', False) else None

    db_for_write = db_for_read

    def allow_relation(self, obj1, obj2, **hints):
        if getattr(obj1, 'OPERA_DATA', False) != getattr(obj2, 'OPERA_DATA', False):
            return False
        return None

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        if db == OPERA:
            return False
        return None
