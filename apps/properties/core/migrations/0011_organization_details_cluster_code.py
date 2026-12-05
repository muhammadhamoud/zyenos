"""
Organizations get their legal and contact details (owner, signatory, licence, TRN, contacts).
Clusters get a short code (ID), unique in their organization; existing clusters get one from their name.
"""

from django.db import migrations, models
from django.utils.text import slugify


def fill_cluster_codes(apps, schema_editor):
    Cluster = apps.get_model('propertycore', 'Cluster')
    taken = {}
    for cluster in Cluster.objects.order_by('organization_id', 'id'):
        used = taken.setdefault(cluster.organization_id, set())
        base = slugify(cluster.name).upper()[:36] or 'CLUSTER'
        code, n = base, 1
        while code in used:
            n += 1
            code = f'{base}-{n}'
        used.add(code)
        cluster.code = code
        cluster.save(update_fields=['code'])


class Migration(migrations.Migration):
    dependencies = [('propertycore', '0010_status_attribute_off')]

    operations = [
        migrations.AddField('organization', 'legal_name', models.CharField(blank=True, help_text='As on the trade licence.', max_length=200)),
        migrations.AddField('organization', 'registration_number', models.CharField(blank=True, max_length=80, verbose_name='Trade licence / registration no.')),
        migrations.AddField('organization', 'tax_number', models.CharField(blank=True, max_length=80, verbose_name='Tax registration no. (TRN)')),
        migrations.AddField('organization', 'owner_name', models.CharField(blank=True, help_text='The company or person who owns the organization.', max_length=160, verbose_name='Owner')),
        migrations.AddField('organization', 'signatory_name', models.CharField(blank=True, help_text='Who signs contracts for the organization.', max_length=160, verbose_name='Signatory')),
        migrations.AddField('organization', 'signatory_title', models.CharField(blank=True, max_length=120, verbose_name='Signatory title')),
        migrations.AddField('organization', 'signatory_email', models.EmailField(blank=True, max_length=254, verbose_name='Signatory e-mail')),
        migrations.AddField('organization', 'signatory_phone', models.CharField(blank=True, max_length=40, verbose_name='Signatory phone')),
        migrations.AddField('organization', 'contact_email', models.EmailField(blank=True, max_length=254, verbose_name='Contact e-mail')),
        migrations.AddField('organization', 'contact_phone', models.CharField(blank=True, max_length=40, verbose_name='Contact phone')),
        migrations.AddField('organization', 'address', models.TextField(blank=True)),
        migrations.AddField('cluster', 'code', models.CharField(default='', help_text='Short ID, unique in the organization, e.g. JVC.', max_length=40), preserve_default=False),
        migrations.RunPython(fill_cluster_codes, migrations.RunPython.noop),
        migrations.AddConstraint('cluster', models.UniqueConstraint(fields=('organization', 'code'), name='cluster_org_code_uniq')),
    ]
