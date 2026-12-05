from decimal import Decimal, InvalidOperation

from django.db import migrations


def plain_numbers(apps, schema_editor):
    """Number attribute values were stored with Decimal.normalize(), e.g. 1500 as '1.5E+3'."""
    Value = apps.get_model('propertycore', 'PropertyAttributeValue')
    for row in Value.objects.filter(attribute__data_type='number', value__icontains='e'):
        try:
            text = format(Decimal(row.value).normalize(), 'f')
        except InvalidOperation:
            continue
        row.value = text.rstrip('0').rstrip('.') if '.' in text else text
        row.save(update_fields=['value'])


class Migration(migrations.Migration):
    dependencies = [('propertycore', '0006_organization_mapping_template')]
    operations = [migrations.RunPython(plain_numbers, migrations.RunPython.noop)]
