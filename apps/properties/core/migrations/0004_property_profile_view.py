"""
View property_profile: one row per property with every active attribute's effective value
(portal value, else the Opera config.property_def column it names) as JSON, plus the raw
Opera property_def row. Filter with e.g.  attributes ->> 'region' = 'GCC'.

The Opera join is only built when config.property_def exists (not in a test database).
PostgreSQL only: on MySQL, SQL Server or SQLite the migration does nothing (no view there).
Changing the attribute tables later: drop the view first and recreate it with this SQL.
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
       ) as attributes,
       od.opera as opera_property_def
  from properties p
  {opera_join}
  left join property_attributes a on a.organization_id = p.organization_id and a.is_active
  left join property_attribute_values v on v.attribute_id = a.id and v.property_id = p.id
 group by p.id, od.opera
"""


def create_view(apps, schema_editor):
    if schema_editor.connection.vendor != 'postgresql':
        return  # PostgreSQL SQL (jsonb, lateral): other databases have no view, attributes.py builds it with the ORM
    schema = settings.OPERA_CONFIG_SCHEMA
    with schema_editor.connection.cursor() as cur:
        cur.execute('select to_regclass(%s) is not null', [f'{schema}.property_def'])
        has_opera = cur.fetchone()[0]
        if has_opera:
            join = (
                'left join lateral (select to_jsonb(pd) - \'row_id\' - \'row_hash\' - \'source_file\' as opera '
                f'from "{schema}".property_def pd where upper(pd.resort) = upper(p.resort) limit 1) od on true'
            )
        else:
            join = 'cross join (select null::jsonb as opera) od'
        cur.execute(view_sql(join))


def drop_view(apps, schema_editor):
    if schema_editor.connection.vendor != 'postgresql':
        return
    schema_editor.execute('drop view if exists property_profile')


class Migration(migrations.Migration):
    dependencies = [('propertycore', '0003_property_attributes')]
    operations = [migrations.RunPython(create_view, drop_view)]
