"""
The 'status' profile attribute repeated what Property.is_active already says (Active / Closed).
It is switched off; its values are kept.
"""

from django.db import migrations


def status_off(apps, schema_editor):
    apps.get_model('propertycore', 'PropertyAttribute').objects.filter(key='status').update(is_active=False)


def status_on(apps, schema_editor):
    apps.get_model('propertycore', 'PropertyAttribute').objects.filter(key='status').update(is_active=True)


class Migration(migrations.Migration):
    dependencies = [('propertycore', '0009_clusters_from_attribute')]
    operations = [migrations.RunPython(status_off, status_on)]
