"""
Property attributes: user-defined columns on the property profile, defaulting to Opera's
config.property_def where an attribute names an Opera column.

The effective value (portal value, else Opera value) is computed in one place, the SQL view
`property_profile` (see migration 0004), so the portal pages, filters, SQL and Power BI all
agree.
"""

from __future__ import annotations

import datetime
import json
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import connection

from apps.core.common.dbvendor import is_postgres, opera_data_available
from apps.properties.core.models import PropertyAttribute

PROFILE_VIEW = 'property_profile'
BOOLEAN_TRUE = {'true', 'yes', 'y', '1'}
BOOLEAN_FALSE = {'false', 'no', 'n', '0'}

_T = PropertyAttribute.DataType

# The standard attributes every organization gets: (key, label, type, offered as a filter).
# Keys match the ones import_properties creates, so values, SQL and Power BI line up.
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
    """{property_id: {'attributes': {key: value}, 'opera': {...property_def...} or None}}."""
    if not property_ids:
        return {}
    if not is_postgres():
        return _profiles_orm(property_ids)
    with connection.cursor() as cur:
        cur.execute(
            f'select property_id, attributes, opera_property_def from {PROFILE_VIEW} where property_id = any(%s)',
            [list(property_ids)],
        )
        return {pid: {'attributes': _json(attrs) or {}, 'opera': _json(opera)} for pid, attrs, opera in cur.fetchall()}


def _profiles_orm(property_ids) -> dict[int, dict]:
    """The property_profile view built with the ORM, for databases without it (MySQL): the portal values of
    the organization's active attributes, plus the cluster. No Opera fallback (no Opera data there)."""
    from apps.properties.core.models import Property, PropertyAttributeValue
    props = {p.pk: p for p in Property.objects.filter(pk__in=list(property_ids)).select_related('cluster')}
    out = {pid: {'attributes': {}, 'opera': None} for pid in props}
    values = (PropertyAttributeValue.objects.filter(property_id__in=list(props), attribute__is_active=True)
              .values_list('property_id', 'attribute__key', 'value', 'attribute__organization_id'))
    for pid, key, value, org_id in values:
        if value not in (None, '') and org_id == props[pid].organization_id:
            out[pid]['attributes'][key] = value
    for pid, prop in props.items():
        if prop.cluster_id:
            out[pid]['attributes']['cluster'] = prop.cluster.name
    return out


def _json(value):
    # Django's psycopg setup hands jsonb back as text from a raw cursor.
    return json.loads(value) if isinstance(value, str) else value


def filter_property_ids(property_ids, filters: dict[str, str]) -> list[int]:
    """Property ids whose effective attribute values equal every filter (case-insensitive)."""
    property_ids = list(property_ids)
    if not filters or not property_ids:
        return property_ids
    if not is_postgres():
        wanted = {k: str(v).lower() for k, v in filters.items()}
        return [pid for pid, profile in _profiles_orm(property_ids).items()
                if all(str(profile['attributes'].get(k, '')).lower() == v for k, v in wanted.items())]
    where, params = ['property_id = any(%s)'], [property_ids]
    for key, value in filters.items():
        where.append('lower(attributes ->> %s) = lower(%s)')
        params += [key, value]
    with connection.cursor() as cur:
        cur.execute(f'select property_id from {PROFILE_VIEW} where {" and ".join(where)}', params)
        return [row[0] for row in cur.fetchall()]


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
    with connection.cursor() as cur:
        cur.execute('select to_regclass(%s) is not null', [f'{schema}.property_def'])
        if not cur.fetchone()[0]:
            return []
        cur.execute(
            "select to_jsonb(pd) - 'row_id' - 'row_hash' - 'source_file' "
            f'from "{schema}".property_def pd {where} order by pd.resort',
            list(params),
        )
        return [_json(row[0]) for row in cur.fetchall()]


def opera_property_def(resort: str) -> dict | None:
    """The Opera config.property_def row of one resort, or None."""
    rows = _opera_rows('where upper(pd.resort) = upper(%s)', [resort or ''])
    return rows[0] if rows else None


def opera_resorts_to_set_up() -> list[dict]:
    """Resorts the loader knows (config.property_def) that are not a portal property yet."""
    from apps.properties.core.models import Property
    taken = {r.upper() for r in Property.objects.exclude(resort='').values_list('resort', flat=True)}
    return [row for row in _opera_rows() if (row.get('resort') or '').upper() not in taken]
