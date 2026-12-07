"""
Special days and special events: dated occurrences (details) of standard days and events.

Unlike the other domains their details are not synced from the PMS: they are typed in on the Mappings
pages or come from the built-in defaults (data/calendars.py). When a property gets its calendar
hierarchy (standard mappings: copied from another property, or the built-in defaults) its dates come
with it. `ensure_calendars(prop)` sets up both for a property that has none (the system forecast
calls it).
"""

from __future__ import annotations

from django.db import transaction

from apps.settings.mappings.services.source_systems import MANUAL, source_system_id

CALENDAR_DOMAINS = ('special-days', 'special-events')


def _domain(key):
    from apps.settings.mappings.services.registry import DOMAINS_BY_KEY
    return DOMAINS_BY_KEY[key]


def seed_occurrences(domain_key: str, prop, user=None) -> int:
    """Create the built-in dated occurrences the property does not have yet (by code). Returns rows created."""
    from apps.settings.mappings.data.calendars import OCCURRENCES
    d = _domain(domain_key)
    mappings = dict(d.mapping_model.objects.filter(property=prop).values_list('code', 'id'))
    have = set(d.detail_model.objects.filter(property=prop).values_list('code', flat=True))
    manual = source_system_id(MANUAL)
    rows = []
    for o in OCCURRENCES[domain_key]():
        if o['code'] in have or o['mapping_code'] not in mappings:
            continue
        base = d.mapping_model.objects.filter(pk=mappings[o['mapping_code']]).values_list('name', flat=True).first()
        rows.append(d.detail_model(
            property=prop, code=o['code'], name=o['name'] or f'{base} {o["year"]}', mapping_id=mappings[o['mapping_code']],
            effective_from=o['effective_from'], effective_to=o['effective_to'],
            notes='Estimated date: check and correct.' if o['estimated'] else None,
            metadata={'estimated': o['estimated'], 'built_in': True}, source_system_id=manual))
    for r in rows:   # save(): sets the source system
        r.save()
    return len(rows)


def copy_occurrences(domain_key: str, source, target) -> int:
    """Copy the source property's dated occurrences the target does not have (mapped by standard code)."""
    d = _domain(domain_key)
    mappings = dict(d.mapping_model.objects.filter(property=target).values_list('code', 'id'))
    have = set(d.detail_model.objects.filter(property=target).values_list('code', flat=True))
    n = 0
    for x in d.detail_model.objects.filter(property=source).select_related('mapping'):
        if x.code in have:
            continue
        d.detail_model(property=target, code=x.code, name=x.name, description=x.description, notes=x.notes,
                       mapping_id=mappings.get(x.mapping.code) if x.mapping else None,
                       effective_from=x.effective_from, effective_to=x.effective_to,
                       source_system_id=x.source_system_id,
                       metadata={**(x.metadata or {}), 'copied_from': source.resort or source.code}).save()
        n += 1
    return n


def ensure_builtin_codes(domain_key: str, prop) -> int:
    """Add the built-in categories and standard days / events a property's calendar is missing (by code),
    e.g. ones added in a later release. Never changes or removes anything. Returns codes added."""
    from apps.settings.mappings.data import calendars as data
    d = _domain(domain_key)
    if not d.mapping_model.objects.filter(property=prop).exists():
        return 0
    rows = data.get_default_special_day_structure() if domain_key == 'special-days' else data.get_default_special_event_structure()
    # Matched on today's codes, so a property still on the long codes of earlier releases
    # (RAMADAN, PUBLIC, ...) is not given a second copy (RAM, PUB, ...).
    cats = {data.canonical(c.code, category=True): c for c in d.group_model.objects.filter(property=prop)}
    have = {data.canonical(c) for c in d.mapping_model.objects.filter(property=prop).values_list('code', flat=True)}
    n = 0
    for r in rows:
        if r['mapping_code'] in have:
            continue
        cat = cats.get(r['group_code'])
        if cat is None:
            cat = cats[r['group_code']] = d.group_model.objects.create(
                property=prop, code=r['group_code'], name=r['group_name'], description=r.get('group_description'))
        d.mapping_model.objects.create(property=prop, group=cat, code=r['mapping_code'], name=r['mapping_name'],
                                       description=r.get('description'))
        n += 1
    return n


@transaction.atomic
def ensure_calendars(prop, user=None) -> dict:
    """Give the property its special days and events (hierarchy and dates) when it has none: from another
    property of its organization that has them, else the built-in defaults. Returns {domain: dates added}."""
    from apps.settings.mappings.services.standardize import apply_standard_mappings
    out = {}
    for key in CALENDAR_DOMAINS:
        d = _domain(key)
        ensure_builtin_codes(key, prop)
        if d.detail_model.objects.filter(property=prop).exists():
            continue
        apply_standard_mappings(prop, domain_keys=[key], user=user)
        if not d.detail_model.objects.filter(property=prop).exists():   # hierarchy was there already, without dates
            seed_occurrences(key, prop, user)
        out[key] = d.detail_model.objects.filter(property=prop).count()
    return out
