"""
Which system a mapping source code comes from (`SourceMappingBase.source_system`).

The choices are rows of `dataops_source_systems` (PMS, Opera, RMS, CRS; more can be added in
the admin). A code gets one when it is created or loaded (sync from the database, setup
workbook, the form) and nobody chose one:

* the domain's source names a system (`OperaSource.system`, e.g. an RMS feed): that one;
* otherwise the property's PMS: *Opera* when its resort is in the Opera extract
  (`config.property_def`), else *PMS* (system not known).

A value someone set is never replaced. `fill_source_systems` sets it on rows that have none.
"""

from __future__ import annotations

from django.db import connection
from apps.core.common.dbvendor import opera_data_available

PMS, OPERA, RMS, CRS, MANUAL = 'pms', 'opera', 'rms', 'crs', 'manual'

SYSTEMS = {
    PMS: ('PMS', 'Property management system, when the system is not known.'),
    OPERA: ('Opera', 'Oracle Opera PMS (ROI extract loaded into the config and reservation schemas).'),
    RMS: ('RMS', 'Revenue management system.'),
    CRS: ('CRS', 'Central reservation system.'),
    MANUAL: ('Manual', 'Maintained by hand on the portal (special days and events calendars).'),
}

_ids: dict[str, int] = {}


def source_system_id(slug: str) -> int:
    """Id of the SourceSystem with this slug, created on first use."""
    if slug not in _ids:
        from apps.dataops.files.models import SourceSystem
        name, description = SYSTEMS.get(slug, (slug.upper(), ''))
        obj, _ = SourceSystem.objects.get_or_create(slug=slug, defaults={'name': name, 'description': description})
        _ids[slug] = obj.pk
    return _ids[slug]


def ensure_source_systems():
    """Create the standard source systems that are missing (so the forms can offer them)."""
    return [source_system_id(slug) for slug in SYSTEMS]


def opera_resorts() -> set[str]:
    """Resorts the Opera extract knows (config.property_def), in capitals."""
    from django.conf import settings
    table = f'{getattr(settings, "OPERA_CONFIG_SCHEMA", "config")}.property_def'
    if not opera_data_available():
        return set()
    with connection.cursor() as cur:
        cur.execute('select to_regclass(%s) is not null', [table])
        if not cur.fetchone()[0]:
            return set()
        cur.execute(f'select distinct upper(resort) from {table} where resort is not null')
        return {row[0] for row in cur.fetchall()}


def property_system(property_obj, resorts: set[str] | None = None) -> str:
    """'opera' when the property's resort is in the Opera extract, else 'pms'."""
    resort = (getattr(property_obj, 'resort', None) or '').strip().upper()
    if not resort:
        return PMS
    if resorts is None:
        resorts = opera_resorts()
    return OPERA if resort in resorts else PMS


def default_source_system_id(property_obj, source=None, resorts=None) -> int:
    system = getattr(source, 'system', None) or property_system(property_obj, resorts)
    return source_system_id(system)


def fill_source_systems(*, dry_run=False, domain_keys=None) -> dict[str, dict[str, int]]:
    """
    Set the source system on mapping codes that have none: per domain, Opera for properties in the
    Opera extract (or the system the domain's source names), PMS for the others.
    Returns {domain: {system: rows}}.
    """
    from apps.properties.core.models import Property
    from apps.settings.mappings.services.registry import DOMAINS

    resorts = opera_resorts()
    opera_ids = [p.pk for p in Property.objects.only('id', 'resort') if property_system(p, resorts) == OPERA]
    out = {}
    for d in DOMAINS:
        model = d.detail_model or (d.mapping_model if d.key == 'day-of-week' else None)
        if model is None or 'source_system' not in {f.name for f in model._meta.concrete_fields}:
            continue
        if domain_keys and d.key not in domain_keys:
            continue
        empty = model.objects.filter(source_system__isnull=True)
        named = getattr(d.opera_source, 'system', None)
        if named:
            plan = {named: empty}
        else:
            plan = {OPERA: empty.filter(property_id__in=opera_ids), PMS: empty.exclude(property_id__in=opera_ids)}
        counts = {}
        for system, qs in plan.items():
            counts[system] = qs.count() if dry_run else qs.update(source_system_id=source_system_id(system))
        out[d.key] = counts
    return out
