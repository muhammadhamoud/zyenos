"""
Property setup workbook (site owner only).

One locked Excel file sets up or updates many properties at once: their details, attributes, and
for every mapping domain the standard hierarchy (groups, categories, standard codes) and the
source codes (market, room, package, channel, ... codes) mapped onto it.

    build_workbook(...)  -> bytes of the .xlsx
    load_workbook_file(file, user, check_only=..., fill_gaps=...) -> Report

Sheets (in this order):
- *Read me*: the guide (steps, colours, every sheet and column explained, example, rules, common errors).
- *Properties*: one row per property. `Ref` is the key every other sheet uses: an existing
  property's code (unique; several properties may share a resort), or NEW-01, NEW-02 ... for
  properties to create.
- *Attributes*: Ref, attribute key, value (the organization's attribute columns).
- per mapping domain *<Domain>* (standards): Ref, group, category, standard code, one row per
  standard code (a row with no code is a group or category on its own).
- per mapping domain *<Domain> codes*: Ref, source code, name, the standard name it maps to (drop-down of the
  property's names on the standards sheet), the standard code looked up from that name (a locked formula), needs
  review. The loader goes by the name; files made before the name column go by the code. *Rate codes*: Ref, rate code, name, market code, booking source code.
- *Lists* (hidden): the drop-down lists, and the marker that tells the loader the file is ours.

Rules when loading: all or nothing (any error and nothing is saved); an empty cell keeps what is
stored; nothing is deleted; codes are upper-cased. Existing properties keep their organization
and resort code (the Opera key). New properties have their codes synced from the database (when
Opera already sends them), then get the file's standards; with *fill gaps* the organization
standard fills every domain the file leaves empty and maps the codes still unmapped
(`apply_standard_mappings`).
"""

from __future__ import annotations

import datetime
import io
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models.functions import Upper
from django.utils import timezone

from apps.core.common.reference import countries, currency_choices, normalize_country, timezone_choices
from apps.properties.core.attributes import clean_attribute_value
from apps.properties.core.models import Cluster, Organization, Property, PropertyAttribute, PropertyAttributeValue

MARKER = 'ZYENOS PROPERTY SETUP v1'
MARKER_MAPPINGS = 'ZYENOS MAPPINGS v1'   # the same sheets without Properties / Attributes: Settings > Mappings export / import
EXCEL_MAX_ROWS = 1_048_576
NEW_PREFIX = 'NEW-'
LISTS = 'Lists'
MAX_ERRORS = 150
EXTRA_ROWS = {'properties': 20, 'attributes': 80, 'standards': 120, 'codes': 250}
LARGE_DOMAINS = {'rate-codes', 'transaction-codes'}   # thousands of codes per property, synced from Opera: off by default

# Colours: header by kind, cell fill by kind (the site theme, with amber and gray as signals).
from apps.core.common.excel_theme import FILL, HEAD, PRIMARY, PRIMARY_DARK, PRIMARY_LIGHT, WHITE  # noqa: E402


class SetupError(Exception):
    """The file cannot be read at all (not our template, wrong format)."""


@dataclass(frozen=True)
class Col:
    key: str
    header: str
    kind: str = 'opt'           # req (always), cond (required with another column), opt, key (locked key)
    hint: str = ''
    width: int = 16
    list_name: str = ''         # drop-down from the Lists sheet
    list_ref: str = ''          # drop-down from another sheet's column, set per workbook
    added: bool = False         # a column added later: files made before it may lack it


@dataclass
class SheetSpec:
    title: str
    kind: str                   # properties, attributes, standards, codes, rates
    cols: list
    domain: object = None

    def index(self, key):
        return [c.key for c in self.cols].index(key)


REF = Col('ref', 'Ref', 'req', 'The property: its code, or NEW-01 ... for a property to create (see Properties).', 11, 'refs')
REF_MAPPINGS = Col('ref', 'Property code', 'req', 'The property: its code (drop-down). Only properties you may change are accepted.', 14, 'refs')
PROPERTY_NAME = Col('property_name', 'Property', 'key', 'The property name, for reading only.', 28)

PROPERTY_COLS = [
    Col('ref', 'Ref', 'key', 'Key used on every other sheet. Fixed for existing properties.', 11),
    Col('resort', 'Resort code', 'req', 'PMS RESORT code (the code in the extract file names). Fixed once the property exists.', 13),
    Col('name', 'Name', 'req', 'Property name as shown in the portal.', 30),
    Col('code', 'Code', 'req', 'Unique short code, e.g. DXBJV.', 12),
    Col('organization', 'Organization', 'req', 'Organization code (list). Fixed for existing properties.', 16, 'orgs'),
    Col('cluster', 'Cluster', 'opt', 'Cluster name in the organization; created if it does not exist.', 18),
    Col('property_type', 'Type', 'req', 'hotel, resort, apartment, restaurant or cluster.', 12, 'types'),
    Col('city', 'City', 'opt', '', 14),
    Col('country', 'Country', 'req', 'ISO code, e.g. AE (list).', 10, 'countries'),
    Col('currency', 'Currency', 'req', 'ISO code, e.g. AED (list).', 10, 'currencies'),
    Col('timezone', 'Time zone', 'req', 'IANA zone, e.g. Asia/Dubai (list).', 18, 'zones'),
    Col('total_rooms', 'Rooms', 'req', 'Number of rooms (0 or more).', 9),
    Col('is_active', 'Active', 'req', 'Y or N.', 8, 'yn'),
]
ATTRIBUTE_COLS = [
    REF,
    Col('attribute', 'Attribute', 'req', "Attribute key of the property's organization (list).", 22, 'attributes'),
    Col('label', 'Label', 'key', 'For reading only.', 24),
    Col('value', 'Value', 'opt', 'Yes/No: Y or N; dates: YYYY-MM-DD. Empty keeps the stored value.', 30),
]


def _standards_cols(has_category):
    cols = [REF,
            Col('group_code', 'Group code', 'cond', 'Required unless the row only has a standard code without a group.', 14),
            Col('group_name', 'Group name', 'cond', 'Required with a group code.', 24)]
    if has_category:
        cols += [Col('category_code', 'Category code', 'cond', 'Needs a group code. Required with a standard code.', 15),
                 Col('category_name', 'Category name', 'cond', 'Required with a category code.', 24)]
    cols += [Col('code', 'Standard code', 'opt', 'The standard code source codes are mapped to. Empty: the row is a group or category on its own.', 15),
             Col('name', 'Standard name', 'cond', 'Required with a standard code.', 28),
             Col('description', 'Description', 'opt', '', 28),
             Col('sort_order', 'Sort', 'opt', 'Whole number; order inside its category.', 7)]
    return cols


CODES_COLS = [
    REF,
    Col('code', 'Source code', 'req', 'The code as the PMS sends it (market code, room category, channel, ...).', 16),
    Col('name', 'Name', 'opt', '', 30),
    Col('standard_name', 'Standard name', 'opt', "Choose the standard name (list: the property's rows on the standards sheet). "
        'The standard code next to it fills in by itself. Empty keeps the mapping.', 28, added=True),
    Col('standard_code', 'Standard code', 'key', 'Filled in from the standard name (looked up on the standards sheet, same property).', 15),
    Col('review', 'Needs review', 'opt', 'Y or N. Empty: N when a standard name is given.', 12, 'yn'),
]
RATE_COLS = [
    REF,
    Col('code', 'Rate code', 'req', '', 16),
    Col('name', 'Name', 'opt', '', 30),
    Col('market_code', 'Market code', 'opt', 'A Segmentation source code of the same property.', 14),
    Col('origin_code', 'Booking source code', 'opt', 'A Booking Source code (PMS origin of booking) of the same property.', 14),
    Col('commission_code', 'Commission code', 'opt', 'From the PMS; change it if needed.', 14),
    Col('commissionable', 'Commissionable', 'opt', 'Y or N (from the PMS).', 13, 'yn'),
    Col('commission_percent', 'Commission %', 'opt', 'Commission paid on this rate, 0 to 100. Empty keeps it.', 13),
]


# ---------------------------------------------------------------------------------- domains

def _domains(domain_keys=None):
    from apps.settings.mappings.services.registry import DOMAINS
    out = []
    for d in DOMAINS:
        if domain_keys is not None and d.key not in domain_keys:
            continue
        out.append(d)
    return out


def domain_choices():
    """(key, label, on by default) for the generator form."""
    return [(d.key, d.label.strip(), d.key not in LARGE_DOMAINS) for d in _domains()]


def _has_codes(d):
    return d.detail_model is not None and d.mapping_model is not None and 'mapping' in {f.name for f in d.detail_model._meta.fields}


# Sheet names of the two lists whose names were swapped on 2026-12-08 (Origin = PMS channel codes, Booking Source =
# PMS origins of booking): new names, so a file made before is never read into the other list. Files with the old
# sheet names are refused (OLD_SHEETS).
SHEET_LABELS = {'booking-sources': 'Origin (channel)', 'origins': 'Booking Source (source)'}
OLD_SHEETS = ('Origin', 'Origin codes', 'Booking Source', 'Booking Source codes')


def sheet_specs(domain_keys=None, setup=True) -> list[SheetSpec]:
    specs = [SheetSpec('Properties', 'properties', PROPERTY_COLS), SheetSpec('Attributes', 'attributes', ATTRIBUTE_COLS)] if setup else []
    for d in _domains(domain_keys):
        label = SHEET_LABELS.get(d.key, d.label.strip())
        if d.key == 'rate-codes':
            specs.append(SheetSpec('Rate codes', 'rates', RATE_COLS, d))
            continue
        if d.mapping_model is not None:
            specs.append(SheetSpec(label, 'standards', _standards_cols(d.category_model is not None), d))
        if _has_codes(d):
            specs.append(SheetSpec(f'{label} codes', 'codes', CODES_COLS, d))
    if not setup:
        for spec in specs:
            spec.cols = [REF_MAPPINGS, PROPERTY_NAME] + [c for c in spec.cols if c.key != 'ref']
    return specs


def _parent_name(d):
    """FK from a standard code to its parent: category, or group where there are no categories."""
    return 'category' if d.category_model is not None else 'group'


# ---------------------------------------------------------------------------- reading the DB

def standard_rows(d, prop) -> list[dict]:
    """A property's hierarchy in one domain, one row per standard code (groups / categories alone too)."""
    rows = []
    groups = list(d.group_model.objects.filter(property=prop).order_by('sort_order', 'code')) if d.group_model else []
    codes = defaultdict(list)
    parent = _parent_name(d)
    for m in d.mapping_model.objects.filter(property=prop).order_by('sort_order', 'code'):
        codes[getattr(m, f'{parent}_id')].append(m)

    def code_row(base, m):
        return {**base, 'code': m.code, 'name': m.name, 'description': m.description or '', 'sort_order': m.sort_order or ''}

    if d.category_model is not None:
        cats = defaultdict(list)
        for c in d.category_model.objects.filter(property=prop).order_by('sort_order', 'code'):
            cats[c.group_id].append(c)
        for g in groups:
            gb = {'group_code': g.code, 'group_name': g.name}
            if not cats[g.id]:
                rows.append(gb)
            for c in cats[g.id]:
                cb = {**gb, 'category_code': c.code, 'category_name': c.name}
                if not codes[c.id]:
                    rows.append(cb)
                rows += [code_row(cb, m) for m in codes[c.id]]
    else:
        for g in groups:
            gb = {'group_code': g.code, 'group_name': g.name}
            if not codes[g.id]:
                rows.append(gb)
            rows += [code_row(gb, m) for m in codes[g.id]]
    rows += [code_row({}, m) for m in codes[None]]
    return rows


def code_filter_text(code_filter) -> str:
    """'only codes that need review, only active codes' for the filters of an export ('' when none)."""
    f = code_filter or {}
    parts = [text for key, text in (('review', 'only codes that need review'), ('active', 'only active codes')) if f.get(key)]
    return ', '.join(parts)


def _filtered(qs, code_filter):
    """Mappings export filters on the codes: needs review, active (the standards sheets stay complete)."""
    f = code_filter or {}
    if f.get('review'):
        qs = qs.filter(is_review_required=True)
    if f.get('active'):
        qs = qs.filter(is_active=True)
    return qs


def code_rows(d, prop, code_filter=None) -> list[dict]:
    qs = _filtered(d.detail_model.objects.filter(property=prop), code_filter).select_related('mapping').order_by('code')
    return [{'code': x.code, 'name': x.name or '', 'standard_code': x.mapping.code if x.mapping_id else '',
             'standard_name': x.mapping.name if x.mapping_id else '',
             'review': 'Y' if x.is_review_required else 'N'} for x in qs]


def rate_rows(d, prop, code_filter=None) -> list[dict]:
    qs = _filtered(d.detail_model.objects.filter(property=prop), code_filter).select_related('mapping', 'origin').order_by('code')
    return [{'code': x.code, 'name': x.name or '', 'market_code': x.mapping.code if x.mapping_id else '',
             'origin_code': x.origin.code if x.origin_id else '', 'commission_code': x.commission_code or '',
             'commissionable': x.commissionable or '',
             'commission_percent': f'{x.commission_percent.normalize():f}' if x.commission_percent is not None else ''} for x in qs]


class _Rollback(Exception):
    pass


def sample_standards(org, *, source='peers', template=None, domain_keys=None, user=None) -> dict:
    """
    The hierarchy a new property of `org` would get ({domain key: rows}): made on a temporary
    property inside a transaction that is rolled back, so nothing is kept.
    """
    from apps.settings.mappings.services.standardize import apply_standard_mappings

    if source == 'none':
        return {}
    out = {}
    try:
        with transaction.atomic():
            temp = Property(organization=org, name='Setup sample 0000', code='__SETUP_SAMPLE__', resort='__SETUP_SAMPLE__')
            temp.save()
            apply_standard_mappings(temp, source=source, template=template, domain_keys=domain_keys, user=user)
            for d in _domains(domain_keys):
                if d.mapping_model is not None and d.key not in LARGE_DOMAINS:
                    out[d.key] = standard_rows(d, temp)
            raise _Rollback
    except _Rollback:
        pass
    return out


# ------------------------------------------------------------------------------- building

def _lists(orgs, attributes, refs):
    return {
        'refs': refs,
        'orgs': [o.code for o in orgs],
        'types': [c.value for c in Property.PropertyType],
        'yn': ['Y', 'N'],
        'countries': [code for code, _ in countries()],
        'currencies': [code for code, _ in currency_choices()],
        'zones': [z for z, _ in timezone_choices()],
        'attributes': attributes,
    }


def _password():
    return getattr(settings, 'SETUP_WORKBOOK_PASSWORD', '') or None


def build_workbook(*, properties, new_count=0, organization=None, source='peers', template=None,
                   domain_keys=None, user=None, mode='setup', progress=None, code_filter=None) -> bytes:
    """
    The setup workbook for `properties` (existing, pre-filled with what is stored) plus `new_count`
    rows for new properties in `organization`, pre-filled with the standards they would get
    (`source`: peers / property / standard / none, as on the New property form). Existing
    properties with no hierarchy in a domain get the same sample rows to start from.
    """
    from openpyxl import Workbook
    from openpyxl.comments import Comment
    from openpyxl.styles import Alignment, Font, PatternFill, Protection
    from openpyxl.utils import get_column_letter, quote_sheetname
    from openpyxl.workbook.protection import WorkbookProtection
    from openpyxl.worksheet.datavalidation import DataValidation

    properties = sorted(properties, key=lambda p: p.code.upper())
    if domain_keys is None:
        domain_keys = [k for k, _, on in domain_choices() if on]
    setup = mode != 'mappings'
    if not setup:
        new_count, organization = 0, None      # the mappings file only holds existing properties
    specs = sheet_specs(domain_keys, setup=setup)
    new_refs = [f'{NEW_PREFIX}{i:02d}' for i in range(1, new_count + 1)]
    refs = [p.code for p in properties] + new_refs

    orgs = {p.organization_id: p.organization for p in properties}
    if organization is not None:
        orgs[organization.pk] = organization
    attributes = list(PropertyAttribute.objects.filter(organization_id__in=list(orgs), is_active=True)
                      .order_by('organization_id', 'sort_order', 'key'))
    attr_keys = sorted({a.key for a in attributes})
    lists = _lists(Organization.objects.filter(is_active=True).order_by('code'), attr_keys, refs)

    samples = {}

    def sample_for(org):
        if org.pk not in samples:
            samples[org.pk] = sample_standards(org, source=source, template=template, domain_keys=domain_keys, user=user)
        return samples[org.pk]

    # ---- rows per sheet: (values, locked keys)
    data = {s.title: [] for s in specs}
    for p in properties if setup else []:
        data['Properties'].append(({
            'ref': p.code, 'resort': p.resort, 'name': p.name, 'code': p.code, 'organization': p.organization.code,
            'cluster': p.cluster.name if p.cluster_id else '', 'property_type': p.property_type, 'city': p.city or '',
            'country': p.country or '', 'currency': p.currency, 'timezone': p.timezone, 'total_rooms': p.total_rooms,
            'is_active': 'Y' if p.is_active else 'N'}, {'ref', 'resort', 'organization'}))
    org_defaults = organization
    for ref in new_refs if setup else []:
        data['Properties'].append(({
            'ref': ref, 'organization': org_defaults.code if org_defaults else '', 'property_type': 'hotel',
            'country': 'AE', 'currency': 'AED', 'timezone': 'Asia/Dubai', 'total_rooms': '', 'is_active': 'Y'}, {'ref'}))

    values = defaultdict(dict)
    for v in PropertyAttributeValue.objects.filter(property__in=properties).select_related('attribute'):
        values[v.property_id][v.attribute_id] = v.value
    for p in properties if setup else []:
        for a in attributes:
            if a.organization_id == p.organization_id:
                data['Attributes'].append(({'ref': p.code, 'attribute': a.key, 'label': a.label,
                                            'value': values[p.pk].get(a.id, '')}, {'ref', 'attribute', 'label'}))
    if organization is not None:
        for ref in new_refs:
            for a in attributes:
                if a.organization_id == organization.pk:
                    data['Attributes'].append(({'ref': ref, 'attribute': a.key, 'label': a.label}, {'ref', 'attribute', 'label'}))

    for i_spec, s in enumerate(specs, start=1):
        if progress:
            progress(i_spec - 1, len(specs) + 1, f'Reading {s.title}')
        d = s.domain
        if s.kind == 'standards':
            for p in properties:
                rows = standard_rows(d, p)
                locked = lambda r: {'ref'} | ({'code'} if r.get('code') else {'category_code'} if r.get('category_code') else {'group_code'})
                if rows:
                    data[s.title] += [({'ref': p.code, 'property_name': p.name, **r}, locked(r)) for r in rows]
                else:   # nothing yet: start from the standard rows (new, so editable)
                    data[s.title] += [({'ref': p.code, 'property_name': p.name, **r}, {'ref'}) for r in sample_for(p.organization).get(d.key, [])]
            if organization is not None:
                for ref in new_refs:
                    data[s.title] += [({'ref': ref, **r}, {'ref'}) for r in sample_for(organization).get(d.key, [])]
        elif s.kind == 'codes':
            for p in properties:
                data[s.title] += [({'ref': p.code, 'property_name': p.name, **r}, {'ref', 'code'}) for r in code_rows(d, p, code_filter)]
        elif s.kind == 'rates':
            for p in properties:
                data[s.title] += [({'ref': p.code, 'property_name': p.name, **r}, {'ref', 'code'}) for r in rate_rows(d, p, code_filter)]

    too_big = [(t, len(r)) for t, r in data.items() if len(r) + EXTRA_ROWS['codes'] + 1 > EXCEL_MAX_ROWS]
    if too_big:
        t, n = too_big[0]
        raise SetupError(f'{t} would need {n:,} rows, more than one Excel sheet holds: choose fewer properties or one mapping type.')
    if progress:
        progress(len(specs), len(specs) + 1, 'Writing the Excel file')

    # ---- workbook
    wb = Workbook()
    readme = wb.active
    readme.title = 'Read me'
    head_font = Font(bold=True, color=WHITE)
    thin = Alignment(vertical='top', wrap_text=True)
    unlocked, locked_p = Protection(locked=False), Protection(locked=True)
    fills = {k: PatternFill('solid', fgColor=v) for k, v in FILL.items()}
    pw = _password()

    sheets = {}
    for s in specs:
        ws = wb.create_sheet(s.title)
        sheets[s.title] = ws
    lst = wb.create_sheet(LISTS)

    # Lists sheet (hidden): one column per list, marker in Z1.
    list_ranges = {}
    for i, (name, items) in enumerate(lists.items(), start=1):
        col = get_column_letter(i)
        lst.cell(1, i, name)
        for r, item in enumerate(items, start=2):
            lst.cell(r, i, item)
        list_ranges[name] = f'{quote_sheetname(LISTS)}!${col}$2:${col}${max(len(items) + 1, 2)}'
    lst['Z1'] = MARKER if setup else MARKER_MAPPINGS
    lst['Z2'] = timezone.localtime().strftime('%Y-%m-%d %H:%M')
    lst['Z3'] = getattr(user, 'email', '') or ''
    lst.sheet_state = 'hidden'
    lst.protection.sheet = True
    if pw:
        lst.protection.password = pw

    # The standards sheets' code column feeds the codes sheets' drop-downs.
    code_list = {}
    for s in specs:
        if s.kind == 'standards':
            n = len(data[s.title]) + EXTRA_ROWS['standards'] + 1
            sheet = quote_sheetname(s.title)
            ref_c, code_c, name_c = (get_column_letter(s.index(k) + 1) for k in ('ref', 'code', 'name'))
            # the codes sheet looks the standard code up by property and name, and lists the property's names
            code_list[s.domain.key] = {
                'ref': f'{sheet}!${ref_c}$2:${ref_c}${n}', 'code': f'{sheet}!${code_c}$2:${code_c}${n}',
                'name': f'{sheet}!${name_c}$2:${name_c}${n}',
                'names_of': lambda row_ref, sheet=sheet, ref_c=ref_c, name_c=name_c:
                    f'OFFSET({sheet}!${name_c}$1,MATCH({row_ref},{sheet}!${ref_c}:${ref_c},0)-1,0,'
                    f'COUNTIF({sheet}!${ref_c}:${ref_c},{row_ref}),1)',
            }
        if s.kind == 'codes':
            n = len(data[s.title]) + EXTRA_ROWS['codes'] + 1
            col_c = get_column_letter(s.index('code') + 1)
            code_list[f'{s.domain.key}:source'] = f'{quote_sheetname(s.title)}!${col_c}$2:${col_c}${n}'

    for s in specs:
        ws = sheets[s.title]
        rows = data[s.title]
        extra = EXTRA_ROWS[{'rates': 'codes'}.get(s.kind, s.kind)]
        last = len(rows) + extra + 1
        for c, col in enumerate(s.cols, start=1):
            cell = ws.cell(1, c, col.header + (' *' if col.kind == 'req' else ''))
            cell.fill = PatternFill('solid', fgColor=HEAD[col.kind])
            cell.font = head_font
            cell.alignment = Alignment(vertical='center')
            cell.protection = locked_p
            if col.hint:
                cell.comment = Comment(('Required. ' if col.kind == 'req' else '') + col.hint, 'Zyenth')
            ws.column_dimensions[get_column_letter(c)].width = col.width
        for r in range(2, last + 1):
            vals, lock = rows[r - 2] if r - 2 < len(rows) else ({}, set())
            lookup = code_list.get(s.domain.key) if s.kind == 'codes' else None
            for c, col in enumerate(s.cols, start=1):
                v = vals.get(col.key, '')
                if lookup and col.key == 'standard_code':
                    ref, name = f'${get_column_letter(s.index("ref") + 1)}{r}', f'${get_column_letter(s.index("standard_name") + 1)}{r}'
                    v = (f'=IF({name}="","",IFERROR(LOOKUP(2,1/(({lookup["ref"]}={ref})*({lookup["name"]}={name})),'
                         f'{lookup["code"]}),"(not found)"))')
                cell = ws.cell(r, c, v if v != '' else None)
                if col.key != 'total_rooms' and col.key != 'sort_order':
                    cell.number_format = '@'
                is_locked = col.kind == 'key' or col.key in lock
                cell.protection = locked_p if is_locked else unlocked
                cell.fill = fills['locked'] if is_locked else fills[col.kind if col.kind in FILL else 'opt']
        # drop-downs
        for c, col in enumerate(s.cols, start=1):
            source = list_ranges.get(col.list_name) if col.list_name else None
            if s.kind == 'codes' and col.key == 'standard_name' and s.domain.key in code_list:
                source = code_list[s.domain.key]['names_of'](f'${get_column_letter(s.index("ref") + 1)}2')
            if s.kind == 'rates' and col.key == 'market_code':
                source = code_list.get('segmentations:source')
            if s.kind == 'rates' and col.key == 'origin_code':
                source = code_list.get('origins:source')
            if not source:
                continue
            dv = DataValidation(type='list', formula1=source, allow_blank=True,
                                showErrorMessage=col.key in ('ref', 'is_active', 'review', 'property_type', 'organization'),
                                error='Choose a value from the list.', errorTitle=col.header)
            ws.add_data_validation(dv)
            letter = get_column_letter(c)
            dv.add(f'{letter}2:{letter}{last}')
        for key in ('total_rooms', 'sort_order'):
            if key in [c.key for c in s.cols]:
                letter = get_column_letter(s.index(key) + 1)
                dv = DataValidation(type='whole', operator='greaterThanOrEqual', formula1='0', allow_blank=True,
                                    error='A whole number, 0 or more.')
                ws.add_data_validation(dv)
                dv.add(f'{letter}2:{letter}{last}')
        ws.freeze_panes = 'B2'
        ws.auto_filter.ref = f'A1:{get_column_letter(len(s.cols))}{last}'
        ws.protection.sheet = True
        ws.protection.autoFilter = False
        ws.protection.formatColumns = False
        ws.protection.formatRows = False
        if pw:
            ws.protection.password = pw

    _write_readme(readme, specs, len(properties), len(new_refs), fills, mode=mode, code_filter=code_filter)
    readme.protection.sheet = True
    if pw:
        readme.protection.password = pw
    wb.security = WorkbookProtection(lockStructure=True)
    if pw:
        wb.security.workbookPassword = pw
    wb.active = 1   # open on Properties (mappings: the first mapping sheet)
    wb.calculation.fullCalcOnLoad = True    # the standard code lookups show their values on opening
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# -------------------------------------------------------------------------------- Read me

KIND_LABEL = {'req': 'Required', 'cond': 'Sometimes', 'opt': 'Optional', 'key': 'Locked'}

# What each sheet kind holds, for the guide: (what one row is, what it is for).
SHEET_GUIDE = {
    'properties': ('One row per property.',
                   'The property itself: names, codes, organization, location, currency, rooms. '
                   'Existing properties are filled in with what is stored; NEW-01, NEW-02 … rows create new properties.'),
    'attributes': ('One row per property and attribute.',
                   "The organization's extra property fields (for example brand, star rating, opening date). Type the Value only."),
    'standards': ('One row per standard code.',
                  'The standard hierarchy reports group by: group > category > standard code (Day of Week: group > code). '
                  'Every property has its own copy, so a property can differ from the others.'),
    'codes': ('One row per source code.',
              'The codes the PMS sends for the property, and the standard code each one is mapped to. '
              'This is what puts a reservation in the right segment, room type, channel … in the reports.'),
    'rates': ('One row per rate code.',
              'PMS rate codes with the market code and booking source code they belong to.'),
}

# Longer explanations than the header notes, per (sheet kind, column key).
COLUMN_GUIDE = {
    ('properties', 'ref'): 'The key that ties every sheet together. Existing properties: their code as it was when the file was made (locked). '
                           'New properties: NEW-01, NEW-02 … To add one more, type the next NEW-nn in an empty row. A NEW row left empty is ignored.',
    ('properties', 'resort'): 'The RESORT code the PMS uses, the one in the extract file names (ROI_DAILY_<RESORT>_…). '
                              'It links the property to its PMS data, so it cannot change once the property exists.',
    ('properties', 'name'): 'The property name shown in the portal, menus and reports. Unique within the organization.',
    ('properties', 'code'): 'A short unique code used in the portal, for example DXBJV. Often the same as the resort code.',
    ('properties', 'organization'): 'The organization (owner company) the property belongs to: its standards, attributes and users. '
                                    'Choose from the list. For an existing property change it on the property page, not here.',
    ('properties', 'cluster'): 'Optional group of properties inside the organization (for example "Dubai Marina"). Created if it does not exist yet.',
    ('properties', 'property_type'): 'hotel, resort, apartment, restaurant or cluster.',
    ('properties', 'city'): 'Free text.',
    ('properties', 'country'): 'Two-letter ISO country code, for example AE. Choose from the list.',
    ('properties', 'currency'): 'The currency the property reports in, for example AED. Budgets and revenue use it.',
    ('properties', 'timezone'): 'The property clock, for example Asia/Dubai. Business dates and "today" follow it.',
    ('properties', 'total_rooms'): 'Rooms available to sell. Occupancy and RevPAR are calculated on it.',
    ('properties', 'is_active'): 'Y: the property shows in the portal. N: hidden but kept.',
    ('attributes', 'ref'): 'The property (from the Properties sheet).',
    ('attributes', 'attribute'): "The attribute's key. Each property gets the attributes of its own organization.",
    ('attributes', 'label'): 'The attribute name as shown in the portal, for reading only.',
    ('attributes', 'value'): 'The value. Yes/No attributes: Y or N. Dates: YYYY-MM-DD. Lists: one of the allowed values. Empty keeps what is stored.',
    ('standards', 'ref'): 'The property the hierarchy belongs to.',
    ('standards', 'group_code'): 'Top level of the hierarchy, for example TRN (Transient) or GRP (Group). Repeat the same group on every row inside it.',
    ('standards', 'group_name'): 'The group name shown in reports.',
    ('standards', 'category_code'): 'Middle level, inside the group, for example RTL (Retail) under TRN. A category belongs to one group only. '
                                    'Day of Week has no categories.',
    ('standards', 'category_name'): 'The category name shown in reports.',
    ('standards', 'code'): 'Lowest level: the standard code that source codes are mapped to, for example BAR. '
                           'Leave it empty to add a group or a category that has no standard codes yet.',
    ('standards', 'name'): 'The standard code name shown in reports.',
    ('standards', 'description'): 'Free text, for your own notes.',
    ('standards', 'sort_order'): 'Order inside its category in reports and lists (whole number; lowest first).',
    ('codes', 'ref'): 'The property the code belongs to.',
    ('codes', 'code'): 'The code exactly as the PMS sends it. Existing codes are locked; type a new one in an empty row to add it before the PMS sends it.',
    ('codes', 'name'): 'The description of the code.',
    ('codes', 'standard_name'): "The standard the code is mapped to: choose its name from the drop-down, which lists the names on this "
                                "domain's standards sheet for the same property. Empty keeps the current mapping; an unmapped code "
                                'shows as "Unmapped" in reports. A name typed by hand must match a standard name of the property.',
    ('codes', 'standard_code'): 'Locked: looked up from the standard name, to show which code the name stands for. '
                                '"(not found)": the property has no standard with that name.',
    ('codes', 'review'): 'Y flags the code for a second look on the Mappings pages. Empty: N once a standard name is given.',
    ('rates', 'ref'): 'The property the rate code belongs to.',
    ('rates', 'code'): 'The rate code as the PMS sends it.',
    ('rates', 'name'): 'The description of the rate code.',
    ('rates', 'market_code'): 'A market code from the Segmentation codes sheet of the same property.',
    ('rates', 'origin_code'): 'A code from the Booking Source (source) codes sheet of the same property.',
}

COMMON_PROBLEMS = [
    ('Ref … is not on the Properties sheet', 'Every row on the other sheets needs a Ref that is a row on Properties. Add the property there or fix the Ref.'),
    ('… is required', 'An amber cell is empty on a row that is used. Fill it, or clear the whole row.'),
    ('organization … does not exist / Country … is not in the list',
     'Choose the value from the cell drop-down rather than typing it (the same for currency and time zone).'),
    ('code … is used by another property / a property named … already exists',
     'Another property (in the file or in the portal) has it. Codes are unique; names are unique within an organization.'),
    ('… has no standard named … in Segmentation (or another domain)',
     "A codes sheet maps to a standard name the property does not have. Add it on the domain's standards sheet first, or pick one from the drop-down."),
    ('standard name … is used by several standard codes',
     'Two standard codes of the property have the same name, so the name does not say which one. Rename one on the standards sheet.'),
    ('category … is "…" in group … on row …', 'A category code sits under two different groups (or two names) for the same property. Use one group and one name.'),
    ('standard code … also on row …', 'The same standard code is twice for one property. Keep one row.'),
    ('This is not a property setup template', 'Only files downloaded from Load from Excel can be loaded. Copy your data into a freshly generated template.'),
]


def _write_readme(ws, specs, n_existing, n_new, fills, mode='setup', code_filter=None):
    """The Read me sheet: a guide to every sheet and column of this workbook."""
    from math import ceil

    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import quote_sheetname

    widths = {'A': 34, 'B': 13, 'C': 105}
    for letter, w in widths.items():
        ws.column_dimensions[letter].width = w
    wrap = Alignment(vertical='top', wrap_text=True)
    head_fill = PatternFill('solid', fgColor=PRIMARY)
    state = {'row': 1}

    def put(a='', b='', c='', *, style='', fill=None, link=None):
        r = state['row']
        for col, text in enumerate((a, b, c), start=1):
            cell = ws.cell(r, col, text or None)
            cell.alignment = wrap
            if style == 'title':
                cell.font = Font(bold=True, size=16, color=PRIMARY_DARK)
            elif style == 'h':
                cell.font = Font(bold=True, size=13, color=PRIMARY)
            elif style == 'sub':
                cell.font = Font(bold=True, size=11)
            elif style == 'th':
                cell.font = Font(bold=True, color=WHITE)
                cell.fill = head_fill
        if fill:
            ws.cell(r, 1).fill = fills[fill]
            ws.cell(r, 2).fill = fills[fill]
            if fill in HEAD:
                ws.cell(r, 1).font = Font(bold=True, color=HEAD[fill])
        if link:
            ws.cell(r, 1).hyperlink = f'#{quote_sheetname(link)}!A1'
            ws.cell(r, 1).font = Font(color=PRIMARY_LIGHT, underline='single', bold=True)
        # Row height for the wrapped text (Excel does not grow rows written by openpyxl).
        lines = max(ceil(len(str(t)) / (widths[l] * 1.1)) if t else 1 for l, t in zip('ABC', (a, b, c)))
        if style not in ('title', 'h') and lines > 1:
            ws.row_dimensions[r].height = 15 * lines
        state['row'] += 1

    def gap():
        state['row'] += 1

    total = n_existing + n_new
    mappings = mode == 'mappings'
    if mappings:
        put('Mappings workbook', style='title')
        put(f'Generated {timezone.localtime():%d %b %Y %H:%M}', '',
            f'The mappings of {n_existing} propert{"y" if n_existing == 1 else "ies"}, as they are now. '
            'Change them or add codes, then load the file on Settings > Mappings > Import from Excel.')
        if code_filter_text(code_filter):
            put('Filtered', '', f'Codes sheets: {code_filter_text(code_filter)}. The standards sheets are complete. '
                                'Codes left out are not changed when you import this file.')
    else:
        put('Property setup workbook', style='title')
        put(f'Generated {timezone.localtime():%d %b %Y %H:%M}', '',
            f'For {n_existing} existing and {n_new} new propert{"y" if total == 1 else "ies"}. '
            'Fill it in, then load it on New property > Load from Excel (site owner only).')
    gap()

    put('How it works', style='h')
    steps_mappings = [
        ('1. Standards sheets', 'One per mapping type (Segmentation, Room Type, …): the groups, categories and standard codes of each property. '
                                'Rename them, or add rows for new groups, categories and standard codes.'),
        ('2. Codes sheets', 'One per mapping type: the source codes, each mapped to a standard. Choose the standard name '
                            '(drop-down) to re-map a code; its standard code fills in next to it. Or add a row with a new code of your own.'),
        ('3. Ref', 'Every row starts with the property (its code, drop-down). Only properties you may change are accepted.'),
        ('4. Import', 'Settings > Mappings > Import from Excel. Tick Only check to see what would change without saving. '
                      'The whole file is checked first: any problem and nothing is saved.'),
    ]
    for step, text in steps_mappings if mappings else [
        ('1. Fill in Properties', 'One row per property. Existing properties show what is stored: change what you need. '
                                  'NEW-nn rows create properties: fill every amber cell.'),
        ('2. Attributes', "The organization's extra fields per property. Fill the Value column."),
        ('3. Standards sheets', 'One per mapping domain (Segmentation, Room Type, …): the groups, categories and standard codes. '
                                'New properties come pre-filled with the standards they would get; adjust them if this property differs.'),
        ('4. Codes sheets', 'One per domain: the codes the PMS sends, each mapped to a standard: choose its name (drop-down), '
                            'the standard code fills in next to it.'),
        ('5. Check, then Load', 'On the page press Check first: it lists what would change, or every problem by sheet and row, '
                                'and saves nothing. When it is clean, press Load.'),
    ]:
        put(step, '', text)
    gap()

    put('Colours', style='h')
    put('Required *', 'Amber', 'Must be filled on every row you use. The header ends with *.', fill='req')
    put('Sometimes required', 'Orange', 'Required together with another column on the same row (for example a group name with a group code). '
                                         'The header note says when.', fill='cond')
    put('Optional', 'Blue / white', 'Fill it if you have it.', fill='opt')
    put('Locked', 'Grey', 'Keys and labels that cannot change in this file. Every other cell outside the table is locked as well.', fill='locked')
    gap()

    put('Sheets in this workbook', style='h')
    put('Sheet', 'One row is', 'What it is for', style='th')
    for s in specs:
        one_row, what = SHEET_GUIDE[s.kind]
        if s.domain is not None:
            d = s.domain
            src = getattr(d.opera_source, 'label', '') if d.opera_source else ''
            if s.kind == 'standards':
                what = f'{d.description} {what}'
            elif s.kind == 'codes':
                what = (f'{src}. {what}' if src else
                        f'{d.description} The codes are kept by hand: type each one, with the standard name it belongs to.')
        put(s.title, one_row, what, link=s.title)
    gap()

    put('Columns', style='h')
    put('Hover any header in the workbook to see its note. Only one sheet of each kind is described here; '
        'every standards sheet and every codes sheet has the same columns.', '', '')
    seen = set()
    for s in specs:
        if s.kind in seen:
            continue
        seen.add(s.kind)
        cols = s.cols if s.kind != 'standards' else _standards_cols(True)
        title = {'standards': 'Standards sheets (Segmentation, Room Type, …)', 'codes': 'Codes sheets (… codes)'}.get(s.kind, s.title)
        gap()
        put(title, style='sub')
        put('Column', 'Required?', 'What it means', style='th')
        for col in cols:
            put(col.header + (' *' if col.kind == 'req' else ''), KIND_LABEL[col.kind],
                COLUMN_GUIDE.get((s.kind, col.key), col.hint), fill=col.kind if col.kind in FILL else 'locked')
    gap()

    if any(s.kind == 'standards' for s in specs):
        put('Example: a standards sheet', style='h')
        put('Ref | Group | Category | Standard code', '', 'What the row does', style='th')
        for a, c in [
            ('DXBJV | TRN Transient | RTL Retail | BAR Best Available', 'Standard code BAR in category RTL, in group TRN.'),
            ('DXBJV | TRN Transient | RTL Retail | PKG Packages', 'A second standard code in the same category: repeat group and category.'),
            ('DXBJV | GRP Group | GCO Corporate group |', 'A category with no standard code yet: leave the standard code empty.'),
            ('DXBJV | CMP Complimentary | |', 'A group on its own.'),
        ]:
            put(a, '', c)
        put('Then on Segmentation codes', '', 'Market code RACK, Standard name Best Available (code BAR): reservations on RACK report as Best Available > Retail > Transient.')
        gap()

    put('Rules when loading', style='h')
    rules_mappings = [
        ('Checked first', 'Any problem and nothing is saved. The page lists every problem with its sheet and row.'),
        ('Empty keeps', 'An empty cell keeps what is stored. Clearing a cell does not delete the value.'),
        ('Nothing is deleted', 'Rows you remove from the file stay in the portal. Delete groups, codes or mappings on the Mappings pages.'),
        ('Capitals', 'Codes are stored in capitals (bar becomes BAR).'),
        ('Your properties', 'Rows of a property you cannot change are refused.'),
        ('Locked cells', 'Codes already stored are grey: they are the keys. Add a new row for a new code.'),
        ('Saved per property', 'After the check, each property is saved in one go; the progress card shows how far it is.'),
    ]
    for a, c in rules_mappings if mappings else [
        ('All or nothing', 'Any problem and nothing is saved. The page lists every problem with its sheet and row.'),
        ('Empty keeps', 'An empty cell keeps what is stored. Clearing a cell does not delete the value.'),
        ('Nothing is deleted', 'Rows you remove from the file stay in the portal. Delete groups, codes or mappings on the Mappings pages.'),
        ('Capitals', 'Codes are stored in capitals (bar becomes BAR).'),
        ('Fixed keys', 'An existing property keeps its organization and resort code.'),
        ('New properties', 'Their source codes are read from the PMS data when the PMS already sends the resort, then the standards in this file are applied.'),
        ('Fill gaps', 'Ticked on the load page: every domain this file leaves empty gets the organization standard, '
                      'and codes still unmapped are mapped the way the other properties map them.'),
        ('After loading', 'Generate a fresh template for the next change: in this file the NEW rows now name existing properties and are refused.'),
    ]:
        put(a, '', c)
    gap()

    put('Common problems', style='h')
    put('The page says', '', 'What to do', style='th')
    for a, c in COMMON_PROBLEMS:
        put(a, '', c)
    ws.freeze_panes = None
    ws.sheet_view.showGridLines = False


# -------------------------------------------------------------------------------- loading

@dataclass
class Report:
    errors: list = field(default_factory=list)
    lines: list = field(default_factory=list)      # one per property
    notes: list = field(default_factory=list)
    saved: bool = False
    created: int = 0
    updated: int = 0
    unchanged: int = 0

    @property
    def error_count(self):
        return len(self.errors)

    def error(self, sheet, row, text):
        self.errors.append(f'{sheet}, row {row}: {text}' if row else f'{sheet}: {text}')


def _text(v) -> str:
    if v is None:
        return ''
    if isinstance(v, bool):
        return 'Y' if v else 'N'
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    if isinstance(v, datetime.datetime):
        return v.date().isoformat()
    if isinstance(v, datetime.date):
        return v.isoformat()
    return str(v).strip()


def _read(wb, spec, report):
    """Rows of a sheet as (row number, {key: text}), skipping empty rows."""
    if spec.title not in wb.sheetnames:
        return []
    ws = wb[spec.title]
    it = ws.iter_rows(values_only=True)
    try:
        header = [_text(h).removesuffix(' *').strip().lower() for h in next(it)]
    except StopIteration:
        return []
    by_header = {c.header.lower(): c.key for c in spec.cols}
    keys = [by_header.get(h) for h in header]
    missing = [c.header for c in spec.cols if c.header.lower() not in header and c.kind != 'key' and not c.added]
    if missing:
        report.error(spec.title, 0, f'missing columns {", ".join(missing)}; generate a new template.')
        return []
    out = []
    for n, raw in enumerate(it, start=2):
        row = {k: _text(v) for k, v in zip(keys, raw) if k}
        if not any(v for k, v in row.items() if k not in ('ref', 'label')):
            continue
        if spec.kind == 'attributes' and not row.get('value'):
            continue
        row['ref'] = row.get('ref', '').upper()
        out.append((n, row))
    return out


def _yn(value):
    v = (value or '').strip().upper()
    return {'Y': True, 'YES': True, 'TRUE': True, '1': True, 'N': False, 'NO': False, 'FALSE': False, '0': False}.get(v)


def _upper(v):
    return (v or '').strip().upper()


class _Plan:
    """Everything parsed and checked from a file, per property ref."""

    def __init__(self):
        self.props = {}                     # ref -> dict(values, instance or None, row)
        self.attributes = defaultdict(list)  # ref -> [(attribute, value)]
        self.standards = defaultdict(dict)   # domain key -> ref -> dict(groups, cats, codes)
        self.codes = defaultdict(dict)       # domain key -> ref -> [row]
        self.rates = defaultdict(list)       # ref -> [row]
        self.unused = set()                 # NEW rows left empty: their rows elsewhere are ignored
        self.mode = 'setup'

    def known(self, ref, report, title, n):
        """True when the ref is a property of the file; reports an unknown one, ignores unused NEW rows."""
        if ref in self.props:
            return True
        if ref not in self.unused:
            if self.mode == 'mappings':
                report.error(title, n, 'Ref is empty: choose the property (resort code).')
            else:
                report.error(title, n, f'Ref {ref or "(empty)"} is not on the Properties sheet.')
        return False


def _mapping_properties(rows, report, plan, allowed_ids):
    """Mappings file: the properties are the refs used on the sheets; each must exist and be one the user may change."""
    first = {}
    for title, items in rows.items():
        for n, r in items:
            if r['ref'] and r['ref'] not in first:
                first[r['ref']] = (title, n)
    by_code = {p.code.upper(): p for p in Property.objects.annotate(code_upper=Upper('code'))
               .filter(code_upper__in=[x.upper() for x in first]).select_related('organization')} if first else {}
    for ref, (title, n) in first.items():
        prop = by_code.get(ref.upper())
        if prop is None:
            report.error(title, n, f'{ref} is not a property.')
            plan.unused.add(ref)
        elif allowed_ids is not None and prop.pk not in allowed_ids:
            report.error(title, n, f'you cannot change the mappings of {ref}.')
            plan.unused.add(ref)
        else:
            plan.props[ref] = {'row': n, 'values': {}, 'instance': prop, 'org': prop.organization}


def _check_properties(rows, report, plan):
    title = 'Properties'
    type_map = {c.value: c.value for c in Property.PropertyType} | {c.label.lower(): c.value for c in Property.PropertyType}
    country_codes = {code for code, _ in countries()}
    currency_codes = {code for code, _ in currency_choices()}
    zones = {z for z, _ in timezone_choices()}
    orgs = {o.code.upper(): o for o in Organization.objects.all()}
    seen_code = {}
    for n, r in rows:
        ref = r['ref']
        if not ref:
            report.error(title, n, 'Ref is empty.')
            continue
        if ref in plan.props:
            report.error(title, n, f'Ref {ref} is used twice.')
            continue
        inst = Property.objects.filter(code__iexact=ref).select_related('organization', 'cluster').first()
        if inst is None and not any(r.get(k) for k in ('resort', 'name', 'code')):
            plan.unused.add(ref)    # an untouched NEW row
            continue
        v = {}
        resort = _upper(r.get('resort'))
        if inst:
            if resort and resort != inst.resort.upper():
                report.error(title, n, f'the resort code of {inst.resort} cannot change.')
        else:
            if not resort:
                report.error(title, n, f'{ref}: Resort code is required for a new property.')
            v['resort'] = resort   # may be shared with other properties: the code tells them apart
        for key, label, max_len in (('name', 'Name', 140), ('code', 'Code', 40)):
            val = (r.get(key) or '').strip()
            if not val:
                if not inst:
                    report.error(title, n, f'{label} is required.')
                continue
            if len(val) > max_len:
                report.error(title, n, f'{label} is longer than {max_len} characters.')
            v[key] = val
        code = v.get('code')
        if code:
            clash = Property.objects.filter(code__iexact=code)
            if inst:
                clash = clash.exclude(pk=inst.pk)
            if clash.exists():
                report.error(title, n, f'code {code} is used by another property.')
            if code.upper() in seen_code:
                report.error(title, n, f'code {code} also on row {seen_code[code.upper()]}.')
            seen_code[code.upper()] = n
        org_code = _upper(r.get('organization'))
        if inst:
            if org_code and org_code != inst.organization.code.upper():
                report.error(title, n, f'{inst.resort} belongs to {inst.organization.code}; change the organization on the property page.')
            org = inst.organization
        else:
            org = orgs.get(org_code)
            if not org:
                report.error(title, n, f'organization {org_code or "(empty)"} does not exist.' if org_code else 'Organization is required.')
            v['organization'] = org
        name = v.get('name')
        if org and name and (not inst or name != inst.name):
            from django.utils.text import slugify
            slug = slugify(f'{org.code}-{name}')
            clash = Property.objects.filter(slug=slug)
            if inst:
                clash = clash.exclude(pk=inst.pk)
            if not inst and clash.exists():
                report.error(title, n, f'a property named "{name}" already exists in {org.code}; choose another name.')
        cluster = (r.get('cluster') or '').strip()
        if cluster:
            v['cluster'] = cluster[:140]
        t = (r.get('property_type') or '').strip().lower()
        if t:
            if t not in type_map:
                report.error(title, n, f'type {t} is not one of {", ".join(c.value for c in Property.PropertyType)}.')
            else:
                v['property_type'] = type_map[t]
        elif not inst:
            v['property_type'] = Property.PropertyType.HOTEL
        if r.get('city'):
            v['city'] = r['city'][:120]
        for key, label, check, norm in (
            ('country', 'Country', country_codes, lambda x: normalize_country(x).upper()),
            ('currency', 'Currency', currency_codes, _upper),
            ('timezone', 'Time zone', zones, lambda x: x.strip()),
        ):
            raw = r.get(key) or ''
            if not raw:
                if not inst:
                    report.error(title, n, f'{label} is required.')
                continue
            val = norm(raw)
            if check and val not in check:
                report.error(title, n, f'{label} {raw} is not in the list.')
            v[key] = val
        rooms = r.get('total_rooms') or ''
        if rooms:
            try:
                v['total_rooms'] = int(float(rooms))
                if v['total_rooms'] < 0:
                    raise ValueError
            except ValueError:
                report.error(title, n, f'Rooms must be a whole number, 0 or more (got {rooms}).')
        elif not inst:
            report.error(title, n, 'Rooms is required.')
        if r.get('is_active'):
            a = _yn(r['is_active'])
            if a is None:
                report.error(title, n, 'Active is Y or N.')
            else:
                v['is_active'] = a
        plan.props[ref] = {'row': n, 'values': v, 'instance': inst, 'org': org}


def _check_attributes(rows, report, plan):
    title = 'Attributes'
    cache = {}
    seen = set()
    for n, r in rows:
        ref, key = r['ref'], (r.get('attribute') or '').strip()
        if not plan.known(ref, report, title, n):
            continue
        p = plan.props[ref]
        org = p['org']
        if org is None:
            continue
        if org.pk not in cache:
            cache[org.pk] = {a.key: a for a in PropertyAttribute.objects.filter(organization=org, is_active=True)}
        attr = cache[org.pk].get(key)
        if not attr:
            report.error(title, n, f'{org.code} has no attribute {key or "(empty)"}.')
            continue
        if (ref, key) in seen:
            report.error(title, n, f'{ref} {key} is given twice.')
            continue
        seen.add((ref, key))
        try:
            value = clean_attribute_value(attr, r.get('value'))
        except ValidationError as exc:
            report.error(title, n, f'{ref} {attr.label}: {exc.messages[0]}')
            continue
        if value is not None:
            plan.attributes[ref].append((attr, value))


def _check_standards(spec, rows, report, plan):
    d, title = spec.domain, spec.title
    has_cat = d.category_model is not None
    per = plan.standards[d.key]
    for n, r in rows:
        ref = r['ref']
        if not plan.known(ref, report, title, n):
            continue
        s = per.setdefault(ref, {'groups': {}, 'cats': {}, 'codes': {}, 'order': 0})
        gc, gn = _upper(r.get('group_code')), (r.get('group_name') or '').strip()
        cc, cn = (_upper(r.get('category_code')), (r.get('category_name') or '').strip()) if has_cat else ('', '')
        code, name = _upper(r.get('code')), (r.get('name') or '').strip()
        if not gc and not code:
            report.error(title, n, 'a row needs a group code or a standard code.')
            continue
        if gc:
            if not gn:
                report.error(title, n, f'group {gc} needs a name.')
            elif gc in s['groups'] and s['groups'][gc][0] != gn:
                report.error(title, n, f'group {gc} is named "{s["groups"][gc][0]}" on row {s["groups"][gc][1]}.')
            else:
                s['groups'].setdefault(gc, (gn, n))
        if cc:
            if not gc:
                report.error(title, n, f'category {cc} needs its group code.')
            if not cn:
                report.error(title, n, f'category {cc} needs a name.')
            prev = s['cats'].get(cc)
            if prev and (prev[0] != cn or prev[1] != gc):
                report.error(title, n, f'category {cc} is "{prev[0]}" in group {prev[1]} on row {prev[2]}.')
            elif not prev:
                s['cats'][cc] = (cn, gc, n)
        if code:
            if not name:
                report.error(title, n, f'standard code {code} needs a name.')
            if has_cat and gc and not cc:
                report.error(title, n, f'standard code {code}: give its category (or leave the group empty too).')
            if code in s['codes']:
                report.error(title, n, f'standard code {code} also on row {s["codes"][code]["row"]}.')
                continue
            sort = r.get('sort_order') or ''
            try:
                sort = int(float(sort)) if sort else None
            except ValueError:
                report.error(title, n, f'Sort must be a whole number (got {sort}).')
                sort = None
            s['order'] += 1
            s['codes'][code] = {'name': name[:140], 'parent': cc if has_cat else gc, 'description': r.get('description') or '',
                                'sort': sort, 'row': n, 'order': s['order']}


def _existing_codes(model, prop):
    if prop is None or model is None:
        return set()
    return set(model.objects.filter(property=prop).values_list('code', flat=True))


def _standard_names(model, prop, file_codes) -> dict:
    """{name casefolded: {standard codes}} of a property in one domain: what is stored, overridden by the file's standards sheet."""
    names = {}
    if prop is not None and model is not None:
        names = dict(model.objects.filter(property=prop).values_list('code', 'name'))
    names.update({code: c['name'] for code, c in file_codes.items()})
    out = defaultdict(set)
    for code, name in names.items():
        out[' '.join((name or '').split()).casefold()].add(code)
    return out


def _check_codes(spec, rows, report, plan):
    d, title = spec.domain, spec.title
    per = plan.codes[d.key]
    seen = {}
    known = {}
    for n, r in rows:
        ref, code = r['ref'], _upper(r.get('code'))
        if not plan.known(ref, report, title, n):
            continue
        p = plan.props[ref]
        if not code:
            report.error(title, n, 'Source code is required.')
            continue
        if (ref, code) in seen:
            report.error(title, n, f'{ref} {code} also on row {seen[(ref, code)]}.')
            continue
        seen[(ref, code)] = n
        std, std_name = _upper(r.get('standard_code')), ' '.join((r.get('standard_name') or '').split())
        if std or std_name:
            if ref not in known:
                known[ref] = _standard_names(d.mapping_model, p['instance'], plan.standards[d.key].get(ref, {}).get('codes', {}))
            if std_name:    # the name says which standard; the code column only shows the lookup
                found = known[ref].get(std_name.casefold())
                if not found:
                    report.error(title, n, f'{ref} has no standard named "{std_name}" in {d.label.strip()}.')
                    continue
                if len(found) > 1:
                    report.error(title, n, f'{ref}: standard name "{std_name}" is used by several standard codes '
                                           f'({", ".join(sorted(found))}) in {d.label.strip()}; rename one on the standards sheet.')
                    continue
                std = next(iter(found))
            elif std not in {c for codes in known[ref].values() for c in codes}:   # a file made before the name column
                report.error(title, n, f'{ref} has no standard code {std} in {d.label.strip()}.')
                continue
        review = None
        if r.get('review'):
            review = _yn(r['review'])
            if review is None:
                report.error(title, n, 'Needs review is Y or N.')
        per.setdefault(ref, []).append({'code': code, 'name': (r.get('name') or '')[:160], 'standard': std, 'review': review})


def _check_rates(spec, rows, report, plan):
    from apps.settings.mappings.services.registry import DOMAINS
    by_key = {d.key: d for d in DOMAINS}
    title = spec.title
    seen = {}
    pools = {}
    for n, r in rows:
        ref, code = r['ref'], _upper(r.get('code'))
        if not plan.known(ref, report, title, n):
            continue
        p = plan.props[ref]
        if not code:
            report.error(title, n, 'Rate code is required.')
            continue
        if (ref, code) in seen:
            report.error(title, n, f'{ref} {code} also on row {seen[(ref, code)]}.')
            continue
        seen[(ref, code)] = n
        for col, dkey in (('market_code', 'segmentations'), ('origin_code', 'origins')):
            val = _upper(r.get(col))
            if not val:
                continue
            k = (ref, dkey)
            if k not in pools:
                pools[k] = _existing_codes(by_key[dkey].detail_model, p['instance']) | {x['code'] for x in plan.codes[dkey].get(ref, [])}
            if val not in pools[k]:
                report.error(title, n, f'{ref} has no {"market" if dkey == "segmentations" else "booking source"} code {val}.')
        raw = r.get('commission_percent')
        pct = '' if raw is None else str(raw).strip().rstrip('%').replace(',', '.')   # 0 is a value, empty keeps
        if pct:
            try:
                pct = Decimal(pct).quantize(Decimal('0.01'))
                if not 0 <= pct <= 100:
                    raise InvalidOperation
            except InvalidOperation:
                report.error(title, n, f'{ref} {code}: commission % must be a number from 0 to 100, not {r.get("commission_percent")}.')
                continue
        yn = _upper(str(r.get('commissionable') or ''))[:1]
        if yn and yn not in ('Y', 'N'):
            report.error(title, n, f'{ref} {code}: commissionable must be Y or N.')
            continue
        plan.rates[ref].append({'code': code, 'name': (r.get('name') or '')[:160],
                                'market': _upper(r.get('market_code')), 'origin': _upper(r.get('origin_code')),
                                'commission_code': _upper(str(r.get('commission_code') or ''))[:20], 'commissionable': yn,
                                'commission_percent': pct if pct != '' else None})


# ----- saving

def _save_property(ref, p, user, report):
    v, inst = dict(p['values']), p['instance']
    cluster_name = v.pop('cluster', None)
    org = inst.organization if inst else v.pop('organization')
    v.pop('organization', None)
    changed = []
    if inst is None:
        inst = Property(organization=org, **{k: val for k, val in v.items()})
        changed = ['created']
    else:
        for k, val in v.items():
            if getattr(inst, k) != val:
                setattr(inst, k, val)
                changed.append(k)
    if cluster_name:
        cluster = Cluster.objects.filter(organization=org, name__iexact=cluster_name).first() or \
            Cluster.objects.create(organization=org, name=cluster_name)
        if inst.cluster_id != cluster.pk:
            inst.cluster = cluster
            changed.append('cluster')
    if changed:
        inst.save()
    p['instance'] = inst
    return inst, changed


def _upsert(model, prop, code, values, user):
    """Create or update by (property, code). Returns 'created', 'updated' or ''."""
    obj = model.objects.filter(property=prop, code=code).first()
    if obj is None:
        model.objects.create(property=prop, code=code, created_by=user, updated_by=user, **values)
        return 'created'
    diff = {k: val for k, val in values.items() if getattr(obj, k) != val}
    if diff:
        for k, val in diff.items():
            setattr(obj, k, val)
        obj.updated_by = user
        obj.save()
        return 'updated'
    return ''


def _save_standards(d, prop, s, user, tally):
    groups = {}
    for i, (gc, (gn, _)) in enumerate(s['groups'].items(), start=1):
        existing = d.group_model.objects.filter(property=prop, code=gc).first()
        vals = {'name': gn[:140]}
        if existing is None:
            vals['sort_order'] = i * 10
        tally[_upsert(d.group_model, prop, gc, vals, user)] += 1
        groups[gc] = d.group_model.objects.get(property=prop, code=gc)
    parents = {}
    if d.category_model is not None:
        for i, (cc, (cn, gc, _)) in enumerate(s['cats'].items(), start=1):
            vals = {'name': cn[:140], 'group': groups[gc]}
            if not d.category_model.objects.filter(property=prop, code=cc).exists():
                vals['sort_order'] = i * 10
            tally[_upsert(d.category_model, prop, cc, vals, user)] += 1
            parents[cc] = d.category_model.objects.get(property=prop, code=cc)
    else:
        parents = groups
    parent_field = _parent_name(d)
    for code, c in s['codes'].items():
        vals = {'name': c['name'], parent_field: parents.get(c['parent']) if c['parent'] else None}
        if c['description']:
            vals['description'] = c['description']
        exists = d.mapping_model.objects.filter(property=prop, code=code).exists()
        if c['sort'] is not None:
            vals['sort_order'] = c['sort']
        elif not exists:
            vals['sort_order'] = c['order'] * 10
        tally[_upsert(d.mapping_model, prop, code, vals, user)] += 1


def _save_codes(d, prop, rows, user, tally):
    std = dict(d.mapping_model.objects.filter(property=prop).values_list('code', 'id'))
    for r in rows:
        obj = d.detail_model.objects.filter(property=prop, code=r['code']).first()
        if obj is None:
            obj = d.detail_model(property=prop, code=r['code'], created_by=user)
            tally['created'] += 1
            new = True
        else:
            new = False
        changed = new
        if r['name'] and obj.name != r['name']:
            obj.name, changed = r['name'], True
        if r['standard']:
            mid = std[r['standard']]
            if obj.mapping_id != mid:
                obj.mapping_id, changed = mid, True
                tally['mapped'] += 1
                if r['review'] is None and obj.is_review_required:
                    obj.is_review_required = False
        if r['review'] is not None and obj.is_review_required != r['review']:
            obj.is_review_required, changed = r['review'], True
        if changed:
            obj.updated_by = user
            obj.save()
            if not new:
                tally['updated'] += 1


def _save_rates(d, prop, rows, user, tally):
    from apps.settings.mappings.services.registry import DOMAINS
    by_key = {x.key: x for x in DOMAINS}
    seg = dict(by_key['segmentations'].detail_model.objects.filter(property=prop).values_list('code', 'id'))
    ori = dict(by_key['origins'].detail_model.objects.filter(property=prop).values_list('code', 'id'))
    for r in rows:
        obj = d.detail_model.objects.filter(property=prop, code=r['code']).first()
        new = obj is None
        if new:
            obj = d.detail_model(property=prop, code=r['code'], created_by=user)
        changed = new
        if r['name'] and obj.name != r['name']:
            obj.name, changed = r['name'], True
        if r['market'] and obj.mapping_id != seg.get(r['market']):
            obj.mapping_id, changed = seg.get(r['market']), True
        if r['origin'] and obj.origin_id != ori.get(r['origin']):
            obj.origin_id, changed = ori.get(r['origin']), True
        for field in ('commission_code', 'commissionable', 'commission_percent'):   # empty keeps what is stored
            value = r.get(field)
            if value not in (None, '') and getattr(obj, field) != value:
                setattr(obj, field, value)
                changed = True
        if changed:
            obj.updated_by = user
            obj.save()
            tally['created' if new else 'updated'] += 1


def load_workbook_file(file, user, *, check_only=False, fill_gaps=True, expect='setup', allowed_ids=None,
                       progress=None) -> Report:
    """Check the whole file, then save it in one transaction (or roll back with check_only).

    expect='mappings': a Settings > Mappings file (no Properties / Attributes sheets). Its properties are the refs on
    the sheets, each one of `allowed_ids`; nothing but mappings changes, and after the check each property is saved
    in its own transaction, so `progress(done, total, message)` can be followed from another connection."""
    from openpyxl import load_workbook
    from apps.settings.mappings.services.opera_sync import sync_property
    from apps.settings.mappings.services.standardize import apply_standard_mappings

    report = Report()
    try:
        wb = load_workbook(file, read_only=True, data_only=True)
    except Exception as exc:  # not an xlsx at all
        raise SetupError(f'This is not an Excel (.xlsx) file: {exc.__class__.__name__}.')
    marker = _text(wb[LISTS]['Z1'].value) if LISTS in wb.sheetnames else ''
    mode = {MARKER: 'setup', MARKER_MAPPINGS: 'mappings'}.get(marker)
    if mode is None:
        raise SetupError('This is not a property setup template: generate one on this page and fill that in.'
                         if expect == 'setup' else 'This is not a mappings file: export one on Settings > Mappings and fill that in.')
    if mode != expect:
        raise SetupError('This is a mappings file: load it on Settings > Mappings > Import from Excel.' if mode == 'mappings'
                         else 'This is a property setup file: load it on New property > Load from Excel (site owner).')
    setup = mode == 'setup'
    if progress:
        progress(0, 1, 'Reading the file')
    old = [t for t in OLD_SHEETS if t in wb.sheetnames]
    if old:
        raise SetupError(f'This file was made before Origin and Booking Source were renamed (sheet {old[0]!r}): Origin is '
                         'now the PMS channel codes and Booking Source the PMS origins of booking. Export a new file and '
                         'copy your changes into it.')
    present = [s for s in sheet_specs(None, setup=setup) if s.title in wb.sheetnames]
    rows = {s.title: _read(wb, s, report) for s in present}
    if report.errors:
        return report

    plan = _Plan()
    plan.mode = mode
    by_kind = defaultdict(list)
    for s in present:
        by_kind[s.kind].append(s)
    if progress:
        progress(0, 1, 'Checking every sheet')
    if setup:
        _check_properties(rows['Properties'], report, plan)
        if not plan.props and not report.errors:
            report.error('Properties', 0, 'no property filled in.')
    else:
        _mapping_properties(rows, report, plan, allowed_ids)
        if not plan.props and not report.errors:
            report.error('File', 0, 'no row filled in.')
    for s in by_kind['attributes']:
        _check_attributes(rows[s.title], report, plan)
    for s in by_kind['standards']:
        _check_standards(s, rows[s.title], report, plan)
    for s in by_kind['codes']:
        _check_codes(s, rows[s.title], report, plan)
    for s in by_kind['rates']:
        _check_rates(s, rows[s.title], report, plan)
    if report.errors:
        return report

    domains = {s.domain.key: s.domain for s in present if s.domain is not None}
    from contextlib import nullcontext
    total = len(plan.props)
    with transaction.atomic() if setup else nullcontext():
        for i_prop, (ref, p) in enumerate(plan.props.items(), start=1):
            if progress:
                progress(i_prop - 1, total, f'{"Checking" if check_only else "Saving"} {ref} ({i_prop} of {total})')
            with nullcontext() if setup else transaction.atomic():
                _load_one(ref, p, plan, domains, user, report, setup=setup, fill_gaps=fill_gaps)
                if check_only and not setup:
                    transaction.set_rollback(True)
        if progress:
            progress(total, total, 'Done')
        if check_only:
            if setup:
                transaction.set_rollback(True)
        else:
            report.saved = True
    return report


def _load_one(ref, p, plan, domains, user, report, *, setup, fill_gaps):
    """Save one property of a checked file: details and attributes (setup only), standards, codes, gaps."""
    from apps.settings.mappings.services.opera_sync import sync_property
    from apps.settings.mappings.services.standardize import apply_standard_mappings
    if setup:
        prop, changed = _save_property(ref, p, user, report)
    else:
        prop, changed = p['instance'], []
    is_new = changed == ['created'] or changed[:1] == ['created']
    parts = []
    if is_new:
        from apps.properties.core.attributes import ensure_standard_attributes
        added = ensure_standard_attributes(prop.organization)
        if added:
            parts.append(f'{len(added)} standard attribute{"s" if len(added) != 1 else ""} added to {prop.organization.code}')
    if is_new and prop.resort:
        synced = sum(getattr(r, 'created', 0) for r in sync_property(prop, user=user))
        if synced:
            parts.append(f'{synced} codes from the database')
    n_attr = 0
    for attr, value in plan.attributes.get(ref, []):
        cur = PropertyAttributeValue.objects.filter(property=prop, attribute=attr).first()
        if cur is None or cur.value != value:
            PropertyAttributeValue.objects.update_or_create(property=prop, attribute=attr, defaults={'value': value})
            n_attr += 1
    if n_attr:
        parts.append(f'{n_attr} attribute{"s" if n_attr != 1 else ""}')
    std_tally = defaultdict(int)
    for key, per in plan.standards.items():
        if ref in per:
            _save_standards(domains[key], prop, per[ref], user, std_tally)
    if std_tally['created'] or std_tally['updated']:
        parts.append(f'standards {std_tally["created"]} added, {std_tally["updated"]} changed')
    code_tally = defaultdict(int)
    for key, per in plan.codes.items():
        if ref in per:
            _save_codes(domains[key], prop, per[ref], user, code_tally)
    if ref in plan.rates and 'rate-codes' in domains:
        _save_rates(domains['rate-codes'], prop, plan.rates[ref], user, code_tally)
    if code_tally['created'] or code_tally['updated']:
        parts.append(f'codes {code_tally["created"]} added, {code_tally["updated"]} changed ({code_tally["mapped"]} mapped)')
    if fill_gaps:
        results = apply_standard_mappings(prop, user=user)
        filled = [r.domain for r in results if r.groups or r.categories or r.standard_codes]
        mapped = sum(r.codes_mapped for r in results)
        if filled:
            parts.append(f'standard hierarchy added in {len(filled)} domain{"s" if len(filled) != 1 else ""}')
        if mapped:
            parts.append(f'{mapped} codes mapped like the other properties')
    details = [c for c in changed if c != 'created']
    if details:
        parts.insert(0, 'details: ' + ', '.join(details))
    if is_new:
        report.created += 1
        verb = 'created'
    elif parts:
        report.updated += 1
        verb = 'updated'
    else:
        report.unchanged += 1
        verb = 'unchanged'
    report.lines.append(f'{prop.code} {prop.name}: {verb}' + (f' ({"; ".join(parts)})' if parts else ''))
