"""
Property import from Excel (site owner only): create or update one or many properties of one organization.

Replaces the old `import_properties` CSV command. Lighter than the setup workbook (setup_workbook.py), which
also carries the mapping hierarchy and codes: this file is one row per property, with the property's details
and **one column per active attribute of the chosen organization**, so each organization's template has its
own attribute columns.

    build_template(organization, include_existing=True, user=None) -> bytes of the .xlsx
    load_import_file(file, user, organization=None, check_only=False, set_up_mappings=True) -> Report

A row matches a property by its code (case-insensitive): a property of the organization is updated, an unknown
code (or an empty one) creates a property, a code of another organization is refused. Several properties may share
a resort code; code + resort are unique. An empty cell keeps what is stored
(nothing is ever cleared or deleted). For a new property, empty cells take the PMS values (config.property_def)
when the loader already knows the resort: name, city, country, currency, time zone; the code defaults to the
resort code and the time zone to the country's. New properties are onboarded like any new property: the
organization's standard attributes, codes synced from the database, standard mappings (unless switched off).
All or nothing: any error and nothing is saved. A .csv with the template's headers is read the same way.
"""

from __future__ import annotations

import csv
import datetime
import io

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models.functions import Upper
from django.utils import timezone

from apps.core.common.reference import (COUNTRY_TIMEZONES, DEFAULT_TIMEZONE, countries, currency_choices,
                                        normalize_country, timezone_choices)
from apps.properties.core.attributes import clean_attribute_value
from apps.properties.core.models import Organization, Property, PropertyAttribute, PropertyAttributeValue
from apps.core.common.excel_theme import PRIMARY_LIGHT, WHITE
from apps.properties.core.setup_workbook import (FILL, HEAD, NEW_PREFIX, Col, Report, SetupError, _Plan, _check_properties,
                                                 _save_property, _text)

MARKER = 'ZYENOS PROPERTY IMPORT v1'
SHEET = 'Properties'
LISTS = 'Lists'
EXTRA_ROWS = 200        # empty, formatted rows (with drop-downs) below the existing properties
MAX_ROWS = 10_000

T = PropertyAttribute.DataType

COLUMNS = [
    Col('resort', 'Resort code', 'req', 'PMS RESORT code (as in the extract file names). Several properties may share one. Fixed once the property exists.', 13),
    Col('name', 'Name', 'cond', 'Property name. Required for a new property unless the PMS already sends the resort.', 30),
    Col('code', 'Code', 'opt', 'Unique code: it says which property the row is. An existing code updates that property; a new one creates it. Empty for a new property: the resort code.', 12),
    Col('cluster', 'Cluster', 'opt', 'Cluster name in the organization; created if it does not exist.', 18),
    Col('property_type', 'Type', 'opt', 'hotel, resort, apartment, restaurant or cluster. Empty for a new property: hotel.', 12, 'types'),
    Col('city', 'City', 'opt', '', 14),
    Col('country', 'Country', 'cond', 'ISO code, e.g. AE. Required for a new property unless the PMS sends it.', 10, 'countries'),
    Col('currency', 'Currency', 'cond', 'ISO code, e.g. AED. Required for a new property unless the PMS sends it.', 10, 'currencies'),
    Col('timezone', 'Time zone', 'opt', "IANA zone, e.g. Asia/Dubai. Empty for a new property: the PMS's, else the country's.", 18, 'zones'),
    Col('total_rooms', 'Rooms', 'cond', 'Number of rooms (0 or more). Required for a new property.', 9),
    Col('is_active', 'Active', 'opt', 'Y or N. Empty for a new property: Y.', 8, 'yn'),
]
ATTR_HEAD = PRIMARY_LIGHT   # attribute columns: the theme's second header colour
TYPE_HINTS = {T.TEXT: 'Text.', T.NUMBER: 'A number.', T.BOOLEAN: 'Y or N.', T.DATE: 'A date (YYYY-MM-DD).', T.CHOICE: 'One of the list.'}


def organization_attributes(org) -> list[PropertyAttribute]:
    return list(PropertyAttribute.objects.filter(organization=org, is_active=True).order_by('sort_order', 'label'))


def _attribute_headers(attributes) -> list[tuple[str, PropertyAttribute]]:
    """(header, attribute): the label, or 'Label (key)' when two attributes share a label or a label is a detail column."""
    taken = {c.header.lower() for c in COLUMNS}
    labels = [a.label.strip().lower() for a in attributes]
    out = []
    for a in attributes:
        label = a.label.strip()
        clash = labels.count(label.lower()) > 1 or label.lower() in taken
        out.append((f'{label} ({a.key})' if clash else label, a))
    return out


# ------------------------------------------------------------------------------------------ the template

def build_template(organization, *, include_existing=True, user=None) -> bytes:
    """The import template of `organization`: details columns, then one column per active attribute."""
    from openpyxl import Workbook
    from openpyxl.comments import Comment
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter, quote_sheetname
    from openpyxl.worksheet.datavalidation import DataValidation

    attributes = organization_attributes(organization)
    attr_cols = _attribute_headers(attributes)
    props = list(Property.objects.filter(organization=organization).select_related('cluster').order_by('code')) \
        if include_existing else []
    values = {}
    for pid, aid, value in PropertyAttributeValue.objects.filter(property__in=props, attribute__in=attributes) \
            .values_list('property_id', 'attribute_id', 'value'):
        values[(pid, aid)] = value

    wb = Workbook()
    ws = wb.active
    ws.title = SHEET
    readme = wb.create_sheet('Read me')
    lst = wb.create_sheet(LISTS)

    lists = {
        'types': [c.value for c in Property.PropertyType],
        'yn': ['Y', 'N'],
        'countries': [code for code, _ in countries()],
        'currencies': [code for code, _ in currency_choices()],
        'zones': [z for z, _ in timezone_choices()],
    }
    for a in attributes:
        if a.data_type == T.CHOICE:
            lists[f'attr:{a.key}'] = [str(c) for c in a.choices or []]
    ranges = {}
    for i, (name, items) in enumerate(lists.items(), start=1):
        col = get_column_letter(i)
        lst.cell(1, i, name)
        for r, item in enumerate(items, start=2):
            lst.cell(r, i, item)
        ranges[name] = f'{quote_sheetname(LISTS)}!${col}$2:${col}${max(len(items) + 1, 2)}'
    lst['ZZ1'] = MARKER
    lst['ZZ2'] = organization.code
    lst['ZZ3'] = timezone.localtime().strftime('%Y-%m-%d %H:%M')
    lst['ZZ4'] = getattr(user, 'email', '') or ''
    lst.sheet_state = 'hidden'

    head_font = Font(bold=True, color=WHITE)
    last = len(props) + EXTRA_ROWS + 1
    headers = [(c.header + (' *' if c.kind == 'req' else ''), HEAD[c.kind], c.hint, c.width) for c in COLUMNS]
    for header, a in attr_cols:
        hint = f'Attribute "{a.key}" of {organization.code}. {TYPE_HINTS.get(a.data_type, "")}'
        if a.description:
            hint += f' {a.description}'
        headers.append((header, ATTR_HEAD, hint + ' Empty keeps the stored value.', max(12, min(len(header) + 4, 30))))
    for c, (header, colour, hint, width) in enumerate(headers, start=1):
        cell = ws.cell(1, c, header)
        cell.fill = PatternFill('solid', fgColor=colour)
        cell.font = head_font
        cell.alignment = Alignment(vertical='center')
        if hint:
            cell.comment = Comment(hint, 'Zyenth')
        ws.column_dimensions[get_column_letter(c)].width = width

    fills = {k: PatternFill('solid', fgColor=v) for k, v in FILL.items()}
    for r, p in enumerate(props, start=2):
        row = {'resort': p.resort, 'name': p.name, 'code': p.code, 'cluster': p.cluster.name if p.cluster_id else '',
               'property_type': p.property_type, 'city': p.city or '', 'country': p.country or '', 'currency': p.currency,
               'timezone': p.timezone, 'total_rooms': p.total_rooms, 'is_active': 'Y' if p.is_active else 'N'}
        for c, col in enumerate(COLUMNS, start=1):
            v = row.get(col.key, '')
            ws.cell(r, c, v if v != '' else None)
        for c, (_, a) in enumerate(attr_cols, start=len(COLUMNS) + 1):
            v = values.get((p.pk, a.pk))
            if v is not None and a.data_type == T.NUMBER:
                try:
                    v = float(v) if '.' in v else int(v)
                except ValueError:
                    pass
            ws.cell(r, c, v)
    for r in range(2, last + 1):
        for c, col in enumerate(COLUMNS, start=1):
            cell = ws.cell(r, c)
            cell.fill = fills[col.kind if col.kind in fills else 'opt']
            if col.key != 'total_rooms':
                cell.number_format = '@'
        for c, (_, a) in enumerate(attr_cols, start=len(COLUMNS) + 1):
            cell = ws.cell(r, c)
            if a.data_type == T.DATE:
                cell.number_format = 'yyyy-mm-dd'
            elif a.data_type != T.NUMBER:
                cell.number_format = '@'

    def dropdown(col_index, source):
        letter = get_column_letter(col_index)
        dv = DataValidation(type='list', formula1=f'={source}', allow_blank=True, showErrorMessage=True,
                            error='Choose a value from the list.')
        ws.add_data_validation(dv)
        dv.add(f'{letter}2:{letter}{last}')

    for c, col in enumerate(COLUMNS, start=1):
        if col.list_name in ranges:
            dropdown(c, ranges[col.list_name])
    for c, (_, a) in enumerate(attr_cols, start=len(COLUMNS) + 1):
        if a.data_type == T.BOOLEAN:
            dropdown(c, ranges['yn'])
        elif a.data_type == T.CHOICE and lists.get(f'attr:{a.key}'):
            dropdown(c, ranges[f'attr:{a.key}'])
    ws.freeze_panes = 'B2'
    ws.auto_filter.ref = f'A1:{get_column_letter(len(headers))}{max(len(props) + 1, 2)}'

    _write_readme(readme, organization, attr_cols, len(props))
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _write_readme(ws, org, attr_cols, n_existing):
    from openpyxl.styles import Alignment, Font
    lines = [
        (f'Import properties: {org.name} ({org.code})', 'title'),
        ('', ''),
        ('1. Fill in the Properties sheet: one row per property. Rows already there are the organization\'s properties '
         f'({n_existing}) with what is stored; change any cell to update them, or add rows for new properties.', ''),
        ('2. Load the file on New property > Import from Excel. Check first: it shows what loading would do without saving.', ''),
        ('', ''),
        ('Rules', 'head'),
        ('A row is matched by its Code. A new or empty Code creates a property in this organization; '
         "a Code of another organization is refused. Several properties may share a resort code.", ''),
        ('An empty cell keeps the stored value. Nothing is cleared or deleted.', ''),
        ('All or nothing: one error and nothing is saved. The check lists every problem with its row.', ''),
        ('New property: Name, Country, Currency and Time zone are taken from the PMS when the loader already '
         'knows the resort; Code defaults to the resort code, Type to hotel, Active to Y. Rooms is required.', ''),
        ('New properties get the standard attributes, their codes from the database and the standard mappings, '
         'like a property created on the New property page.', ''),
        ('Columns: amber = required, light amber = required for a new property, blue = optional, '
         f'teal = attributes of {org.code}. Every header has a note.', ''),
        ('', ''),
        ('Attribute columns', 'head'),
    ]
    lines += [(f'{header}: {TYPE_HINTS.get(a.data_type, "")}' + (f' Choices: {", ".join(map(str, a.choices))}.' if a.choices else ''), '')
              for header, a in attr_cols] or [('This organization has no attributes yet (Properties > Attributes).', '')]
    lines += [('', ''), ('Keep the headers and the hidden Lists sheet: they tell the portal which organization the file is for. '
                         'Columns can be moved; attribute columns you do not need can be deleted.', '')]
    ws.column_dimensions['A'].width = 120
    for r, (text, style) in enumerate(lines, start=1):
        cell = ws.cell(r, 1, text)
        cell.alignment = Alignment(wrap_text=True, vertical='top')
        if style == 'title':
            cell.font = Font(bold=True, size=14)
        elif style == 'head':
            cell.font = Font(bold=True)


# ------------------------------------------------------------------------------------------ loading

def _read_rows(file, name):
    """(organization code from the file or '', header list, [(row number, [cells])])."""
    name = (name or '').lower()
    if name.endswith('.csv'):
        raw = file.read()
        text = raw.decode('utf-8-sig') if isinstance(raw, bytes) else raw
        rows = list(csv.reader(io.StringIO(text)))
        if not rows:
            raise SetupError('The file is empty.')
        return '', [_text(h) for h in rows[0]], list(enumerate(rows[1:], start=2))
    from openpyxl import load_workbook
    try:
        wb = load_workbook(file, read_only=True, data_only=True)
    except Exception as exc:
        raise SetupError(f'This is not an Excel (.xlsx) or .csv file: {exc.__class__.__name__}.')
    if LISTS not in wb.sheetnames or _text(wb[LISTS]['ZZ1'].value) != MARKER:
        if 'Lists' in wb.sheetnames and _text(wb['Lists']['Z1'].value).startswith('ZYENOS PROPERTY SETUP'):
            raise SetupError('This is a property setup workbook: load it on New property > Load from Excel.')
        raise SetupError('This is not a property import template: download one on this page and fill that in.')
    if SHEET not in wb.sheetnames:
        raise SetupError(f'The {SHEET} sheet is missing.')
    org_code = _text(wb[LISTS]['ZZ2'].value)
    it = wb[SHEET].iter_rows(values_only=True)
    try:
        header = [_text(h) for h in next(it)]
    except StopIteration:
        raise SetupError(f'The {SHEET} sheet is empty.')
    return org_code, header, [(n, list(r)) for n, r in enumerate(it, start=2)]


def _csv_date(value: str) -> str:
    """'15/11/2025' is ambiguous, so only ISO, US m/d/Y and 15-Nov-2025 (as Opera writes it) are read."""
    for fmt in ('%Y-%m-%d', '%m/%d/%Y', '%d-%b-%Y'):
        try:
            return datetime.datetime.strptime(value.strip(), fmt).date().isoformat()
        except ValueError:
            continue
    return value


def load_import_file(file, user, *, organization=None, check_only=False, set_up_mappings=True) -> Report:
    """Check the whole file, then save it in one transaction (rolled back with check_only)."""
    from apps.properties.core.attributes import _opera_defs
    from apps.settings.mappings.services.standardize import onboard_property, summarize

    report = Report()

    def err(n, text):
        report.errors.append(f'Row {n}: {text}' if n else text)

    org_code, header, raw_rows = _read_rows(file, getattr(file, 'name', ''))
    if org_code:
        file_org = Organization.objects.filter(code__iexact=org_code).first()
        if file_org is None:
            raise SetupError(f'The file is for organization {org_code}, which does not exist (any more).')
        organization = file_org     # the template names its organization; `organization` only serves a .csv
    if organization is None:
        raise SetupError('Choose the organization the properties belong to.')

    # headers -> detail keys and attributes
    attributes = organization_attributes(organization)
    by_header = {c.header.lower(): ('col', c.key) for c in COLUMNS} | {c.key: ('col', c.key) for c in COLUMNS}
    for head, a in _attribute_headers(attributes):
        by_header.setdefault(head.lower(), ('attr', a))
        by_header.setdefault(a.key.lower(), ('attr', a))
        by_header.setdefault(a.label.strip().lower(), ('attr', a))
    keys = []
    for h in header:
        h_clean = h.removesuffix('*').strip().lower()
        if not h_clean:
            keys.append(None)
            continue
        kind = by_header.get(h_clean)
        if kind is None:
            err(1, f'column "{h}" is not a property detail or an attribute of {organization.code}; '
                                   'rename or delete it (attributes are added on Properties > Attributes).')
        keys.append(kind)
    if not any(k == ('col', 'resort') for k in keys):
        err(1, 'the Resort code column is missing.')
    if report.errors:
        return report

    rows = []
    for n, cells in raw_rows:
        details, attrs = {}, {}
        for kind, v in zip(keys, cells):
            if kind is None:
                continue
            text = _text(v)
            if kind[0] == 'col':
                details[kind[1]] = text
            else:
                attrs[kind[1].pk] = (kind[1], text)
        if not any(details.values()) and not any(t for _, t in attrs.values()):
            continue
        rows.append((n, details, attrs))
    if len(rows) > MAX_ROWS:
        err(0, f'{len(rows):,} rows: at most {MAX_ROWS:,} per file.')
        return report
    if not rows:
        err(0, 'No property filled in.')
        return report

    # details: fill new properties' empty cells, then the setup workbook's checks
    codes = {d.get('code', '').strip().upper() for _, d, _ in rows} - {''}
    existing = {p.code.upper(): p for p in Property.objects.annotate(code_upper=Upper('code'))
                .filter(code_upper__in=codes).select_related('organization')} if codes else {}
    new_resorts = {d.get('resort', '').strip().upper() for _, d, _ in rows
                   if d.get('code', '').strip().upper() not in existing} - {''}
    opera = _opera_defs(new_resorts) if new_resorts else {}
    zones = {z for z, _ in timezone_choices()}
    checked_rows, refs = [], {}
    new_n = 0
    for n, d, attrs in rows:
        resort = d.get('resort', '').strip().upper()
        if not resort:
            err(n, 'Resort code is required.')
            continue
        code = d.get('code', '').strip()
        inst = existing.get(code.upper())
        if inst is not None and inst.organization_id != organization.pk:
            err(n, f'{code} belongs to {inst.organization.code}, not {organization.code}.')
            continue
        row = {**d, 'resort': resort, 'organization': organization.code}
        if inst is None:
            new_n += 1
            row['ref'] = f'{NEW_PREFIX}{new_n:02d}'
            od = opera.get(resort) or {}
            for key, opera_key in (('name', 'name'), ('city', 'city'), ('country', 'country_code'), ('currency', 'currency_code')):
                if not row.get(key) and od.get(opera_key):
                    row[key] = str(od[opera_key]).strip()
            if not row.get('total_rooms') and od.get('total_rooms'):   # the latest daily file's room count
                row['total_rooms'] = str(od['total_rooms'])
            if not row.get('timezone'):
                zone = str(od.get('timezone_region') or '').strip()
                country = normalize_country(row.get('country', '')).upper()
                row['timezone'] = zone if zone in zones else COUNTRY_TIMEZONES.get(country, DEFAULT_TIMEZONE)
            row.setdefault('code', '')
            row['code'] = row['code'] or resort
            row['is_active'] = row.get('is_active') or 'Y'
        else:
            row['ref'] = inst.code
        refs[row['ref']] = (n, resort, attrs)
        checked_rows.append((n, row))

    plan = _Plan()
    _check_properties(checked_rows, report, plan)   # its messages read 'Properties, row n: ...'
    report.errors = [e.replace(f'{SHEET}, row', 'Row', 1) for e in report.errors]

    # attributes
    for ref, (n, resort, attrs) in refs.items():
        if ref not in plan.props:
            continue
        for attr, text in attrs.values():
            if attr.data_type == T.DATE and text:
                text = _csv_date(text)
            try:
                value = clean_attribute_value(attr, text)
            except ValidationError as exc:
                err(n, f'{resort} {exc.messages[0]} (got {text!r})')
                continue
            if value is not None:
                plan.attributes[ref].append((attr, value))
    if report.errors:
        return report

    # save
    with transaction.atomic():
        for ref, p in plan.props.items():
            prop, changed = _save_property(ref, p, user, report)
            is_new = 'created' in changed
            parts = [] if is_new else ([f'details: {", ".join(changed)}'] if changed else [])
            n_attr = 0
            for attr, value in plan.attributes.get(ref, []):
                current = PropertyAttributeValue.objects.filter(property=prop, attribute=attr).first()
                if current is None or current.value != value:
                    PropertyAttributeValue.objects.update_or_create(
                        property=prop, attribute=attr, defaults={'value': value, 'updated_by': user})
                    n_attr += 1
            if n_attr:
                parts.append(f'{n_attr} attribute{"s" if n_attr != 1 else ""}')
            if is_new:
                sync, results = onboard_property(prop, user=user, source='peers' if set_up_mappings else 'none')
                synced = sum(getattr(r, 'created', 0) for r in sync)
                if synced:
                    parts.append(f'{synced} codes from the database')
                if results:
                    parts.append(summarize(results))
                report.created += 1
                verb = 'created'
            elif parts:
                report.updated += 1
                verb = 'updated'
            else:
                report.unchanged += 1
                verb = 'unchanged'
            report.lines.append(f'{prop.code} {prop.name}: {verb}' + (f' ({"; ".join(parts)})' if parts else ''))
        if check_only:
            transaction.set_rollback(True)
        else:
            report.saved = True
    return report
