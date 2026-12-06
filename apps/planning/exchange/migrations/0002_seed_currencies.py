"""Seed the ISO 4217 currencies once (apps/planning/exchange/iso_currencies.py). Existing codes are left as
they are, so a currency the site owner changed keeps its name and symbol."""

from django.db import migrations


def seed(apps, schema_editor):
    from apps.planning.exchange.iso_currencies import CURRENCIES
    Currency = apps.get_model('planningexchange', 'Currency')
    have = set(Currency.objects.values_list('code', flat=True))
    Currency.objects.bulk_create([Currency(code=c, name=n, symbol=s, decimals=d, is_active=True)
                                  for c, n, s, d in CURRENCIES if c not in have])


class Migration(migrations.Migration):

    dependencies = [
        ('planningexchange', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(seed, migrations.RunPython.noop),
    ]
