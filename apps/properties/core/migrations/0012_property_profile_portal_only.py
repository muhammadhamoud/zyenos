"""
The portal and the hotel data are separate databases now (settings `default` and `opera`), possibly on different
servers, so the view property_profile can no longer join Opera's config.property_def. It keeps its columns and
shows the portal values only: `opera_property_def` stays, always NULL. The pages merge the Opera values in Python
(apps.properties.core.attributes.property_profiles).

PostgreSQL only, like 0004: other databases have no view.
"""

from django.db import migrations

VIEW_SQL = """
create or replace view property_profile as
select p.id as property_id,
       p.code as property_code,
       p.resort,
       p.name as property_name,
       p.organization_id,
       p.is_active,
       coalesce(
           jsonb_object_agg(a.key, v.value) filter (where a.id is not null and v.value is not null),
           '{}'::jsonb
       ) || case when c.name is not null then jsonb_build_object('cluster', c.name) else '{}'::jsonb end as attributes,
       null::jsonb as opera_property_def,
       o.code as organization_code,
       o.name as organization_name,
       p.cluster_id,
       c.name as cluster_name
  from properties p
  join organizations o on o.id = p.organization_id
  left join clusters c on c.id = p.cluster_id
  left join property_attributes a on a.organization_id = p.organization_id and a.is_active
  left join property_attribute_values v on v.attribute_id = a.id and v.property_id = p.id
 group by p.id, o.code, o.name, c.name
"""


def forwards(apps, schema_editor):
    if schema_editor.connection.vendor == 'postgresql':
        schema_editor.execute(VIEW_SQL)


class Migration(migrations.Migration):
    dependencies = [('propertycore', '0011_organization_details_cluster_code')]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
