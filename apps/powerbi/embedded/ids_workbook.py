"""
Power BI ids of the report catalog from Excel (site owner only): the catalog (seed_report_catalog) creates the groups
and reports with no ids; this sheet fills in the Power BI report, workspace and dataset ids of many reports at once.

    build_workbook(user=None) -> bytes of the .xlsx: one row per report, keyed by its slug, with the ids stored now
    load_ids_file(file, user=None, check_only=False, overwrite=False) -> IdsReport

Rules of the import:
- A row is matched on the report's **slug** (case-insensitive). An unknown or repeated slug is an error. Group and
  report names in the sheet are for reading only: they are never saved (rename on Reports & groups).
- Ids are GUIDs (braces and capitals are accepted and stored lower case, without braces).
- An **empty cell keeps** what is stored: the import never clears an id.
- An id already stored is **kept** when the sheet has another one, unless `overwrite` (listed as kept, not an error).
- A report needs both its report id and workspace id. The embed URL, when left empty, is the standard address built
  from the two (as add_report and the report form), and follows the ids when they change.
- No dataset id is a warning: row-level security (the PropertyAccess role) needs it.
- All or nothing: any error and nothing is saved. `check_only` reports what loading would do and saves nothing.
A .csv with the sheet's headers is read the same way.
"""

from __future__ import annotations

import csv
import io
import uuid
from dataclasses import dataclass, field

from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.db import transaction
from django.utils import timezone

from apps.core.common.excel_theme import FILL, GRAY, HEAD, PRIMARY, WHITE
from apps.powerbi.embedded.models import PowerBIReport

MARKER = 'ZYENOS POWER BI IDS v1'
SHEET = 'Reports'
MAX_ROWS = 5_000
ID_FIELDS = ('powerbi_report_id', 'workspace_id', 'dataset_id')
LABELS = {'powerbi_report_id': 'report id', 'workspace_id': 'workspace id', 'dataset_id': 'dataset id',
          'embed_url': 'embed URL'}

# key, header, kind (HEAD/FILL of excel_theme: key = read only, cond = needed with another column, opt), width, hint
COLUMNS = [
    ('group', 'Group', 'key', 26, 'For reading only: not saved.'),
    ('name', 'Report', 'key', 34, 'For reading only: not saved.'),
    ('slug', 'Slug', 'key', 30, 'Says which report the row is. Do not change it.'),
    ('powerbi_report_id', 'Report id', 'cond', 40, 'Power BI report GUID (in the report URL after /reports/). Needs the workspace id.'),
    ('workspace_id', 'Workspace id', 'cond', 40, 'Power BI workspace GUID (in the report URL after /groups/).'),
    ('dataset_id', 'Dataset id', 'opt', 40, 'Semantic model (dataset) GUID. Needed for row-level security.'),
    ('embed_url', 'Embed URL', 'opt', 44, 'Leave empty: built from the report and workspace ids.'),
    ('status', 'Status', 'key', 16, 'For reading only: Connected when both ids are stored.'),
]
HEADERS = {h.lower(): k for k, h, *_ in COLUMNS}


def standard_embed_url(report_id: str, workspace_id: str) -> str:
    return f'https://app.powerbi.com/reportEmbed?reportId={report_id}&groupId={workspace_id}'


# ---------------------------------------------------------------------------------------------- export
def build_workbook(user=None) -> bytes:
    from openpyxl import Workbook
    from openpyxl.comments import Comment
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    reports = list(PowerBIReport.objects.select_related('report_group')
                   .order_by('report_group__sort_order', 'report_group__name', 'sort_order', 'name'))
    wb = Workbook()
    ws = wb.active
    ws.title = SHEET
    for c, (_, header, kind, width, hint) in enumerate(COLUMNS, start=1):
        cell = ws.cell(1, c, header)
        cell.fill = PatternFill('solid', fgColor=HEAD[kind])
        cell.font = Font(bold=True, color=WHITE)
        cell.alignment = Alignment(vertical='center')
        cell.comment = Comment(hint, 'Zyenos')
        ws.column_dimensions[get_column_letter(c)].width = width
    fills = {k: PatternFill('solid', fgColor=v) for k, v in FILL.items()}
    for r, rep in enumerate(reports, start=2):
        row = {'group': rep.report_group.name, 'name': rep.name, 'slug': rep.slug,
               'powerbi_report_id': rep.powerbi_report_id, 'workspace_id': rep.workspace_id,
               'dataset_id': rep.dataset_id,
               # the standard address is left out: it follows the ids by itself
               'embed_url': '' if rep.embed_url == standard_embed_url(rep.powerbi_report_id, rep.workspace_id) else rep.embed_url,
               'status': 'Connected' if rep.powerbi_report_id and rep.workspace_id else 'To connect'}
        for c, (key, _, kind, _, _) in enumerate(COLUMNS, start=1):
            cell = ws.cell(r, c, row[key] or None)
            cell.fill = fills['locked' if kind == 'key' else kind]
            cell.number_format = '@'
    ws.freeze_panes = 'D2'
    ws.auto_filter.ref = f'A1:{get_column_letter(len(COLUMNS))}{max(len(reports) + 1, 2)}'

    readme = wb.create_sheet('Read me')
    readme.column_dimensions['A'].width = 110
    lines = [
        ('Power BI ids of the report catalog', Font(bold=True, size=14, color=PRIMARY)),
        (f'{len(reports)} reports, exported {timezone.localtime():%d %b %Y %H:%M}'
         + (f' by {user.email}' if getattr(user, 'email', '') else '') + '.', None),
        ('', None),
        ('How to fill it in', Font(bold=True, color=GRAY)),
        ('1. For each report published in Power BI, paste its report id and workspace id (and the dataset id for row-level security).', None),
        ('   They are in the report address: app.powerbi.com/groups/<workspace id>/reports/<report id>/...', None),
        ('2. Leave the grey columns as they are: the slug says which report the row is; names are for reading only.', None),
        ('3. Load the file on Reports & groups > Power BI ids from Excel: Check first, then Import.', None),
        ('', None),
        ('Rules', Font(bold=True, color=GRAY)),
        ('An empty cell keeps what is stored: nothing is ever cleared.', None),
        ('An id already stored is kept unless "Replace ids already stored" is ticked.', None),
        ('Embed URL: leave empty, it is built from the two ids.', None),
        ('Any problem and nothing is saved. Rows can be deleted from the sheet: only the rows in the file are read.', None),
    ]
    for r, (text, font) in enumerate(lines, start=1):
        cell = readme.cell(r, 1, text)
        if font:
            cell.font = font
    readme['Z1'] = MARKER
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


# ---------------------------------------------------------------------------------------------- import
class IdsFileError(Exception):
    """The file cannot be read at all (not a sheet, no Slug column)."""


@dataclass
class IdsReport:
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    lines: list = field(default_factory=list)      # one per report that changes
    kept: list = field(default_factory=list)       # ids in the sheet that differ from a stored one, not replaced
    updated: int = 0
    unchanged: int = 0
    saved: bool = False


def _rows(file) -> list[tuple[int, dict]]:
    """(sheet row number, {column key: text}) for every row below the header."""
    name = (getattr(file, 'name', '') or '').lower()
    if name.endswith('.csv'):
        text = file.read()
        text = text.decode('utf-8-sig') if isinstance(text, bytes) else text
        table = list(csv.reader(io.StringIO(text)))
    else:
        from openpyxl import load_workbook
        try:
            wb = load_workbook(file, read_only=True, data_only=True)
        except Exception as exc:
            raise IdsFileError('The file is not an Excel workbook (.xlsx) or a .csv.') from exc
        ws = wb[SHEET] if SHEET in wb.sheetnames else wb.worksheets[0]
        table = [list(r) for r in ws.iter_rows(values_only=True)]
    if not table:
        raise IdsFileError('The file is empty.')
    head = [HEADERS.get(str(h or '').replace('*', '').strip().lower()) for h in table[0]]
    if 'slug' not in head:
        raise IdsFileError('No "Slug" column: use the sheet downloaded from Reports & groups.')
    if len(table) - 1 > MAX_ROWS:
        raise IdsFileError(f'More than {MAX_ROWS:,} rows.')
    out = []
    for n, values in enumerate(table[1:], start=2):
        row = {k: str(v).strip() for k, v in zip(head, values) if k and v is not None and str(v).strip()}
        if row:
            out.append((n, row))
    return out


def _guid(text: str) -> str | None:
    try:
        return str(uuid.UUID(text.strip().strip('{}')))
    except ValueError:
        return None


def load_ids_file(file, user=None, *, check_only=False, overwrite=False) -> IdsReport:
    rep = IdsReport()
    rows = _rows(file)
    by_slug = {r.slug.lower(): r for r in PowerBIReport.objects.all()}
    seen: dict[str, int] = {}
    plans = []   # (report, {field: new value})
    validate_url = URLValidator(schemes=['https'])

    for n, row in rows:
        slug = row.get('slug', '').lower()
        where = f'Row {n}' + (f' ({slug})' if slug else '')
        if not slug:
            if any(row.get(f) for f in (*ID_FIELDS, 'embed_url')):
                rep.errors.append(f'{where}: ids without a slug.')
            continue
        if slug in seen:
            rep.errors.append(f'{where}: the same slug as row {seen[slug]}.')
            continue
        seen[slug] = n
        report = by_slug.get(slug)
        if report is None:
            rep.errors.append(f'{where}: no report with this slug (add it to the catalog first).')
            continue

        new = {}
        bad = False
        for f in ID_FIELDS:
            if not row.get(f):
                continue
            value = _guid(row[f])
            if value is None:
                rep.errors.append(f'{where}: the {LABELS[f]} "{row[f]}" is not a GUID.')
                bad = True
                continue
            stored = getattr(report, f)
            if value == stored:
                continue
            if stored and not overwrite:
                rep.kept.append(f'{report.slug}: {LABELS[f]} {stored} kept (the sheet has {value}).')
                continue
            new[f] = value
        url = row.get('embed_url', '')
        if url:
            try:
                validate_url(url)
            except ValidationError:
                rep.errors.append(f'{where}: the embed URL must be an https:// address.')
                bad = True
        if bad:
            continue

        final = {f: new.get(f, getattr(report, f)) for f in ID_FIELDS}
        if bool(final['powerbi_report_id']) != bool(final['workspace_id']):
            missing = 'workspace id' if final['powerbi_report_id'] else 'report id'
            rep.errors.append(f'{where}: the {missing} is missing (a report needs both).')
            continue
        old_standard = standard_embed_url(report.powerbi_report_id, report.workspace_id)
        if url:
            if url != report.embed_url:
                if overwrite or not report.embed_url or report.embed_url == old_standard:
                    new['embed_url'] = url
                else:
                    rep.kept.append(f'{report.slug}: embed URL {report.embed_url} kept (the sheet has {url}).')
        elif final['powerbi_report_id'] and (not report.embed_url or report.embed_url == old_standard):
            standard = standard_embed_url(final['powerbi_report_id'], final['workspace_id'])
            if standard != report.embed_url:
                new['embed_url'] = standard
        if final['powerbi_report_id'] and not final['dataset_id']:
            rep.warnings.append(f'{report.slug}: no dataset id, so row-level security cannot apply to it.')
        if new:
            plans.append((report, new))
            changed = ', '.join(f'{LABELS[f]} {"replaced" if getattr(report, f) else "set"}' for f in new)
            rep.lines.append(f'{report.name} ({report.slug}): {changed}.')
        else:
            rep.unchanged += 1

    # the same Power BI report on two catalog entries is almost always a copy-paste slip
    owners: dict[str, list[str]] = {}
    planned = {r.pk: f for r, f in plans}
    for r in by_slug.values():
        rid = planned.get(r.pk, {}).get('powerbi_report_id', r.powerbi_report_id)
        if rid:
            owners.setdefault(rid, []).append(r.slug)
    for rid, slugs in owners.items():
        if len(slugs) > 1:
            rep.warnings.append(f'Report id {rid} is on {len(slugs)} reports: {", ".join(sorted(slugs))}.')

    rep.updated = len(plans)
    if rep.errors or check_only:
        return rep
    with transaction.atomic():
        for report, values in plans:
            for f, v in values.items():
                setattr(report, f, v)
            report.updated_by = user if getattr(user, 'pk', None) else report.updated_by
            report.save(update_fields=[*values, 'updated_by', 'updated_at'])
    rep.saved = True
    return rep
