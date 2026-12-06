"""
Clusters were a free-text property attribute ('cluster'). This turns each distinct value into a
Cluster of the property's organization, links the properties to it and switches the attribute
off (its values are kept). property_profile gets organization and cluster columns at the end,
and keeps 'cluster' inside its attributes JSON (now from Property.cluster) for existing queries.
"""

from django.conf import settings
from django.db import migrations


def view_sql(opera_join: str) -> str:
    return f"""
create or replace view property_profile as
select p.id as property_id,
       p.code as property_code,
       p.resort,
       p.name as property_name,
       p.organization_id,
       p.is_active,
       coalesce(
           jsonb_object_agg(a.key, coalesce(v.value, od.opera ->> nullif(a.opera_column, '')))
               filter (where a.id is not null and coalesce(v.value, od.opera ->> nullif(a.opera_column, '')) is not null),
           '{{}}'::jsonb
       ) || case when c.name is not null then jsonb_build_object('cluster', c.name) else '{{}}'::jsonb end as attributes,
       od.opera as opera_property_def,
       o.code as organization_code,
       o.name as organization_name,
       p.cluster_id,
       c.name as cluster_name
  from properties p
  join organizations o on o.id = p.organization_id
  left join clusters c on c.id = p.cluster_id
  {opera_join}
  left join property_attributes a on a.organization_id = p.organization_id and a.is_active
  left join property_attribute_values v on v.attribute_id = a.id and v.property_id = p.id
 group by p.id, od.opera, o.code, o.name, c.name
"""


def opera_join(cur):
    schema = settings.OPERA_CONFIG_SCHEMA
    cur.execute('select to_regclass(%s) is not null', [f'{schema}.property_def'])
    if cur.fetchone()[0]:
        return ('left join lateral (select to_jsonb(pd) - \'row_id\' - \'row_hash\' - \'source_file\' as opera '
                f'from "{schema}".property_def pd where upper(pd.resort) = upper(p.resort) limit 1) od on true')
    return 'cross join (select null::jsonb as opera) od'


def forwards(apps, schema_editor):
    Attribute = apps.get_model('propertycore', 'PropertyAttribute')
    Value = apps.get_model('propertycore', 'PropertyAttributeValue')
    Cluster = apps.get_model('propertycore', 'Cluster')
    Property = apps.get_model('propertycore', 'Property')
    for attribute in Attribute.objects.filter(key='cluster'):
        for value in Value.objects.filter(attribute=attribute).select_related('property'):
            name = value.value.strip()
            if not name:
                continue
            cluster, _ = Cluster.objects.get_or_create(organization_id=attribute.organization_id, name=name)
            Property.objects.filter(pk=value.property_id, cluster__isnull=True).update(cluster=cluster)
        attribute.is_active = False
        attribute.save(update_fields=['is_active'])
    if schema_editor.connection.vendor != 'postgresql':
        return  # the view exists only on PostgreSQL (see 0004)
    with schema_editor.connection.cursor() as cur:
        cur.execute(view_sql(opera_join(cur)))


class Migration(migrations.Migration):
    dependencies = [('propertycore', '0008_clusters')]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
