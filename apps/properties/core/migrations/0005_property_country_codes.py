"""Store Property.country as an ISO country code ('UAE' / 'United Arab Emirates' -> 'AE')."""

from django.db import migrations


def to_codes(apps, schema_editor):
    from apps.core.common.reference import normalize_country

    Property = apps.get_model('propertycore', 'Property')
    for prop in Property.objects.exclude(country=''):
        code = normalize_country(prop.country)
        if code != prop.country:
            Property.objects.filter(pk=prop.pk).update(country=code)


class Migration(migrations.Migration):
    dependencies = [('propertycore', '0004_property_profile_view')]
    operations = [migrations.RunPython(to_codes, migrations.RunPython.noop)]
