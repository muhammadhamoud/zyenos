"""
Property attributes: user-defined columns on the property profile, defaulting to Opera's
config.property_def where an attribute names an Opera column.

The effective value (portal value, else Opera value) is computed in one place, property_profiles(),
so the pages and filters agree. The Opera values come from the hotel data database (`opera`), which may
be on another server, so they are merged here in Python. The SQL view `property_profile` in the portal
database shows the portal values only (migration 0012).
"""

from __future__ import annotations

import datetime
import json
from collections import defaultdict
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError

from apps.core.common.dbvendor import opera_cursor, opera_data_available
from apps.properties.core.models import PropertyAttribute

PROFILE_VIEW = 'property_profile'   # SQL view in the portal database (PostgreSQL): portal values only
BOOLEAN_TRUE = {'true', 'yes', 'y', '1'}
BOOLEAN_FALSE = {'false', 'no', 'n', '0'}

_T = PropertyAttribute.DataType

# The standard attributes every organization gets: (key, label, type, offered as a filter).
# Keys match the ones the old import_properties command created, so values, SQL and Power BI line up.
# The Standard organization holds the live copy (seeded from this list by setup_standard); new
# organizations copy the Standard's definitions, so a label or attribute added there spreads.
STANDARD_ATTRIBUTES = [
    ('full_name', 'Full name', _T.TEXT, False),
    ('brand', 'Brand', _T.TEXT, True),
    ('managed', 'Managed', _T.BOOLEAN, True),
    ('is_open', 'Open', _T.BOOLEAN, True),
    ('open_date', 'Open date', _T.DATE, False),
    ('is_comp', 'Comparable', _T.BOOLEAN, True),
    ('latitude', 'Latitude', _T.NUMBER, False),
    ('longitude', 'Longitude', _T.NUMBER, False),
    ('booking_id', 'Booking.com ID', _T.TEXT, False),
    ('expedia_id', 'Expedia ID', _T.TEXT, False),
    ('tripadvisor_id', 'Tripadvisor ID', _T.TEXT, False),
    ('str_id', 'STR ID', _T.TEXT, False),
    ('sunsystem_id', 'Finance system ID', _T.TEXT, False),
    ('sort_order', 'Sort order', _T.NUMBER, False),
]
_COPIED = ('label', 'description', 'data_type', 'choices', 'opera_column', 'is_filterable', 'sort_order')


def standard_attribute_template(exclude_org=None) -> list[dict]:
    """
    The attribute definitions a new organization gets: the Standard organization's active
    attributes when it has any, else the built-in STANDARD_ATTRIBUTES.
    """
    from apps.settings.mappings.services.standard_org import standard_codes

    std = (PropertyAttribute.objects.filter(organization__code=standard_codes()[0], is_active=True)
           .exclude(organization=exclude_org).order_by('sort_order', 'key'))
    if std.exists():
        return [{'key': a.key, **{f: getattr(a, f) for f in _COPIED}} for a in std]
    return [{'key': key, 'label': label, 'data_type': kind, 'is_filterable': filterable, 'sort_order': 100 + n,
             'description': '', 'choices': [], 'opera_column': ''}
            for n, (key, label, kind, filterable) in enumerate(STANDARD_ATTRIBUTES, start=1)]


def ensure_standard_attributes(organization) -> list[PropertyAttribute]:
    """
    Give `organization` every standard attribute it does not have yet (by key, active or not).
    Existing attributes are never changed. Returns the ones created.
    """
    if organization is None or organization.pk is None:
        return []
    have = set(PropertyAttribute.objects.filter(organization=organization).values_list('key', flat=True))
    created = []
    for item in standard_attribute_template(exclude_org=organization):
        if item['key'] in have:
            continue
        created.append(PropertyAttribute.objects.create(
            organization=organization, key=item['key'], is_active=True, **{f: item[f] for f in _COPIED}))
    return created


def plain_number(number: Decimal) -> str:
    """Decimal as plain text without trailing zeros or exponent: 1500, 25.0544, 0.5 (never 1.5E+3)."""
    text = format(number.normalize(), 'f')
    return text.rstrip('0').rstrip('.') if '.' in text else text


def clean_attribute_value(attribute: PropertyAttribute, raw) -> str | None:
    """Normalised text for storage, None for 'no value', ValidationError if it doesn't fit the type."""
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return None
    if isinstance(raw, bool):
        return 'true' if raw else 'false'
    if isinstance(raw, (datetime.date, Decimal, int, float)):
        raw = str(raw)
    value = str(raw).strip()
    kind = attribute.data_type
    if kind == PropertyAttribute.DataType.CHOICE:
        allowed = [str(c) for c in attribute.choices or []]
        match = next((c for c in allowed if c.lower() == value.lower()), None)
        if match is None:
            raise ValidationError(f'{attribute.label}: choose one of {", ".join(allowed) or "(no choices defined)"}.')
        return match
    if kind == PropertyAttribute.DataType.NUMBER:
        try:
            return plain_number(Decimal(value))
        except InvalidOperation as exc:
            raise ValidationError(f'{attribute.label}: enter a number.') from exc
    if kind == PropertyAttribute.DataType.BOOLEAN:
        if value.lower() in BOOLEAN_TRUE:
            return 'true'
        if value.lower() in BOOLEAN_FALSE:
            return 'false'
        raise ValidationError(f'{attribute.label}: enter yes or no.')
    if kind == PropertyAttribute.DataType.DATE:
        try:
            return datetime.date.fromisoformat(value).isoformat()
        except ValueError as exc:
            raise ValidationError(f'{attribute.label}: enter a date as YYYY-MM-DD.') from exc
    if len(value) > 255:
        raise ValidationError(f'{attribute.label}: at most 255 characters.')
    return value


def property_profiles(property_ids) -> dict[int, dict]:
    """{property_id: {'attributes': {key: value}, 'opera': {...property_def...} or None}}.

    An attribute's value is the portal value, else the Opera property_def column it names (opera_column).
    Only the active attributes of the property's own organization count; `cluster` is the property's cluster."""
    from apps.properties.core.models import Property, PropertyAttributeValue
    ids = list(property_ids)
    if not ids:
        return {}
    props = {p.pk: p for p in Property.objects.filter(pk__in=ids).select_related('cluster')}
    attributes = defaultdict(list)
    for a in PropertyAttribute.objects.filter(organization_id__in={p.organization_id for p in props.values()}, is_active=True):
        attributes[a.organization_id].append(a)
    values = {(pid, aid): value for pid, aid, value in
              PropertyAttributeValue.objects.filter(property_id__in=list(props)).values_list('property_id', 'attribute_id', 'value')}
    needs_opera = any(a.opera_column for group in attributes.values() for a in group)
    opera = _opera_defs({p.resort for p in props.values() if p.resort}) if props else {}
    out = {}
    for pid, prop in props.items():
        od = opera.get((prop.resort or '').upper())
        found = {}
        for a in attributes[prop.organization_id]:
            value = values.get((pid, a.pk))
            if value in (None, '') and needs_opera and a.opera_column and od:
                value = _text(od.get(a.opera_column))
            if value not in (None, ''):
                found[a.key] = value
        if prop.cluster_id:
            found['cluster'] = prop.cluster.name
        out[pid] = {'attributes': found, 'opera': od}
    return out


def _text(value):
    """An Opera JSON value as the text the attribute holds (like SQL ->>)."""
    if value is None or isinstance(value, str):
        return value
    if isinstance(value, bool):
        return 'true' if value else 'false'
    return json.dumps(value) if isinstance(value, (dict, list)) else str(value)


def _json(value):
    # Django's psycopg setup hands jsonb back as text from a raw cursor.
    return json.loads(value) if isinstance(value, str) else value


def filter_property_ids(property_ids, filters: dict[str, str]) -> list[int]:
    """Property ids whose effective attribute values equal every filter (case-insensitive)."""
    property_ids = list(property_ids)
    if not filters or not property_ids:
        return property_ids
    wanted = {k: str(v).lower() for k, v in filters.items()}
    return [pid for pid, profile in property_profiles(property_ids).items()
            if all(str(profile['attributes'].get(k, '')).lower() == v for k, v in wanted.items())]


def filter_options(attributes, property_ids) -> dict[str, list[str]]:
    """Values to offer per filterable attribute: its choices, or the values in use."""
    options = {}
    keys = [a.key for a in attributes if a.data_type != PropertyAttribute.DataType.CHOICE]
    used: dict[str, set] = {k: set() for k in keys}
    if keys and property_ids:
        for profile in property_profiles(property_ids).values():
            for key in keys:
                if profile['attributes'].get(key) not in (None, ''):
                    used[key].add(str(profile['attributes'][key]))
    for attribute in attributes:
        if attribute.data_type == PropertyAttribute.DataType.CHOICE:
            options[attribute.key] = [str(c) for c in attribute.choices or []]
        else:
            options[attribute.key] = sorted(used.get(attribute.key, ()))
    return options



# ---------------------------------------------------------------- Opera property_def (read-only)
def _opera_rows(where: str = '', params=()) -> list[dict]:
    from django.conf import settings
    schema = settings.OPERA_CONFIG_SCHEMA
    if not opera_data_available():
        return []
    with opera_cursor() as cur:
        cur.execute('select to_regclass(%s) is not null, to_regclass(%s) is not null',
                    [f'{schema}.property_def', f'{schema}.extract_runs'])
        has_defs, has_runs = cur.fetchone()
        if not has_defs:
            return []
        # total_rooms: the sellable room count of the latest daily file (<KWARGS> NUMBER_ROOMS, config.extract_runs)
        rooms = ""
        if has_runs:
            rooms = (" || jsonb_build_object('total_rooms', (select er.total_rooms "
                     f'from "{schema}".extract_runs er where upper(er.resort) = upper(pd.resort) '
                     "order by er.business_date desc limit 1))")
        cur.execute(
            f"select (to_jsonb(pd) - 'row_id' - 'row_hash' - 'source_file'){rooms} "
            f'from "{schema}".property_def pd {where} order by pd.resort',
            list(params),
        )
        return [_json(row[0]) for row in cur.fetchall()]


def _opera_defs(resorts) -> dict[str, dict]:
    """{RESORT: property_def row} for these resorts (the first row of a resort, like the old view)."""
    wanted = sorted({r.upper() for r in resorts if r})
    out = {}
    if wanted:
        for row in _opera_rows('where upper(pd.resort) = any(%s)', [wanted]):
            out.setdefault((row.get('resort') or '').upper(), row)
    return out


def opera_property_def(resort: str) -> dict | None:
    """The Opera config.property_def row of one resort, or None."""
    rows = _opera_rows('where upper(pd.resort) = upper(%s)', [resort or ''])
    return rows[0] if rows else None


def opera_resorts_to_set_up() -> list[dict]:
    """Resorts the loader knows (config.property_def) that are not a portal property yet."""
    from apps.properties.core.models import Property
    taken = {r.upper() for r in Property.objects.exclude(resort='').values_list('resort', flat=True)}
    return [row for row in _opera_rows() if (row.get('resort') or '').upper() not in taken]
