"""
Remove what the retired Analytics pages left in the database (Executive overview, Daily occupancy, Total revenue,
Performance, Goals & scorecard: app `analyticskpi`; the Overview page: app `dashboardhome`; both deleted on
2026-12-05). Drops their table with its rows, their migration records, and their content types (which also
removes their permissions). Works on PostgreSQL and MySQL; running it twice does nothing.

Not reversible: the table's data is gone (demo daily figures only).
"""

from django.db import migrations

RETIRED_APPS = ('analyticskpi', 'dashboardhome')
RETIRED_TABLE = 'analytics_property_daily_metrics'


def remove_retired(apps, schema_editor):
    connection = schema_editor.connection
    quoted = schema_editor.quote_name(RETIRED_TABLE)
    with connection.cursor() as cursor:
        cursor.execute(f'DROP TABLE IF EXISTS {quoted}')
        cursor.execute(
            'DELETE FROM django_migrations WHERE app IN (%s, %s)', list(RETIRED_APPS),
        )
    ContentType = apps.get_model('contenttypes', 'ContentType')
    ContentType.objects.using(connection.alias).filter(app_label__in=RETIRED_APPS).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('analyticmetrics', '0001_initial'),
        ('contenttypes', '0002_remove_content_type_name'),
        ('auth', '0012_alter_user_first_name_max_length'),
    ]

    operations = [
        migrations.RunPython(remove_retired, migrations.RunPython.noop),
    ]
