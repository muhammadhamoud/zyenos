"""
Budget template (download) and budget upload (all rows or none).

Template columns: resort_code, date, segment_code, segment_name, currency, room_nights, revenue.
- resort_code: the property's resort code, or its property code. Several properties may share a resort:
  the template then writes their property codes, and a shared resort code in an upload is refused.
- date: the 1st of the month for a budget by month (2027-01-01, 2027-02-01, ...), every day for a
  budget by day. A property's rows in a file are by month when every date is the 1st, else by day.
- segment_code: a segment of the property's segmentation (see the Segments sheet), or one of
  SERVICE_CHARGE, ADJUSTMENT, REBATE, HEDGE (revenue only, may be negative), or CAPACITY (rooms
  available in room nights, in room_nights; pre-filled with the actual rooms x days).
- currency: ISO code of the revenue (AED, USD, ...); empty means the property's own currency. The same
  property, segment and date may come once per currency (a budget in several currencies). Room nights and
  rooms available are the same in every currency: a row may leave room_nights empty to take them from the
  same line in another currency, and different values are refused. A file without the column (older
  template) is in each property's own currency.
- revenue: room revenue for a segment, the signed amount for the four extra lines.

Rows with neither room nights nor revenue are ignored (unfilled template rows). Any error refuses the
whole file. A row that is already in the version, or twice in the file, is an error: no duplicates.

An actual update (actuals.py) has its own template: by month, the months that have started only, the four extra
lines only (no CAPACITY, no segments). Its upload refuses any other line, a date that is not the 1st and a month
that has not started.
"""

from __future__ import annotations

import calendar
import csv
import io
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

from django.db import transaction

from apps.core.common.access import get_accessible_properties
from apps.planning.budget import actuals, currency as cur
from apps.planning.budget.models import BudgetLine, BudgetUpload
from apps.planning.budget.segments import (
    CAPACITY_CODE, CODE_OF_TYPE, EXTRA_CODES, EXTRA_LABELS, segment_index, segments_at_hand_many,
)

L, G = BudgetLine.LineType, BudgetLine.Granularity
COLUMNS = ['resort_code', 'date', 'segment_code', 'segment_name', 'currency', 'room_nights', 'revenue']
REQUIRED = ['resort_code', 'date', 'segment_code', 'room_nights', 'revenue']
MAX_ERRORS = 200


def periods(year: int, granularity: str) -> list[date]:
    if granularity == G.MONTH:
        return [date(year, m, 1) for m in range(1, 13)]
    d, out = date(year, 1, 1), []
    while d.year == year:
        out.append(d)
        d += timedelta(days=1)
    return out


# ---------------------------------------------------------------------- template

EXCEL_MAX_ROWS = 1_048_576


def actual_periods(year: int) -> list[date]:
    """An actual update's template: the 1st of every month that has started."""
    return [date(year, m, 1) for m in range(1, 13) if actuals.open_month(year, m)]


def template_rows(props, year: int, granularity: str, actual: bool = False) -> int:
    """Rows the template would have: per property and period, rooms available + its segments + the extra lines
    (an actual update: the extra lines of the months that have started)."""
    if actual:
        return 1 + len(props) * len(EXTRA_CODES) * len(actual_periods(year))
    at_hand = segments_at_hand_many(props)
    per_period = sum(1 + len(at_hand[p.pk]) + len(EXTRA_CODES) for p in props)
    return 1 + per_period * len(periods(year, granularity))


def file_refs(props) -> dict[int, str]:
    """{property id: what the resort_code column says}: the resort code, or the property code when another of
    these properties has the same resort."""
    counts = Counter((p.resort or '').upper() for p in props)
    return {p.pk: (p.resort if p.resort and counts[p.resort.upper()] == 1 else p.code) for p in props}


def build_template(props, year: int, granularity: str, rooms: dict | None = None, progress=None, actual: bool = False) -> bytes:
    """rooms: {resort: rooms} to pre-fill CAPACITY (rooms x days of the period). progress(i, n): called after
    each property's rows (the background job reports it). actual: an actual update's template (extra lines,
    started months, by month)."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation

    wb = Workbook()
    ws = wb.active
    ws.title = 'Actual update' if actual else 'Budget'
    if actual:
        granularity = G.MONTH
    from apps.core.common.excel_theme import PRIMARY, WHITE
    head_fill, head_font = PatternFill('solid', fgColor=PRIMARY), Font(bold=True, color=WHITE)
    ws.append(COLUMNS)
    for cell in ws[1]:
        cell.fill, cell.font = head_fill, head_font
    days = actual_periods(year) if actual else periods(year, granularity)
    seg_rows = []
    refs = file_refs(props)
    at_hand = {p.pk: [] for p in props} if actual else segments_at_hand_many(props)
    for i, p in enumerate(props, 1):
        rows = [(s.code, s.name) for s in at_hand[p.pk]]
        rows += [(code, EXTRA_LABELS[t]) for code, t in EXTRA_CODES.items()]
        seg_rows.append((p, rows))
        n_rooms = (rooms or {}).get((p.resort or '').upper())
        code_cur = cur.base_currency(p)
        for d in days:
            per = calendar.monthrange(d.year, d.month)[1] if granularity == G.MONTH else 1
            if not actual:
                ws.append([refs[p.pk], d, CAPACITY_CODE, 'Rooms available (room nights)', code_cur, n_rooms * per if n_rooms else None, None])
            for code, name in rows:
                ws.append([refs[p.pk], d, code, name, code_cur, None, None])
        if progress:
            progress(i, len(props))
    for row in ws.iter_rows(min_row=2, min_col=2, max_col=2):
        row[0].number_format = 'yyyy-mm-dd'
    for row in ws.iter_rows(min_row=2, min_col=6, max_col=7):
        for c in row:
            c.number_format = '#,##0.00'
    for col, width in zip('ABCDEFG', (12, 12, 18, 34, 10, 14, 16)):
        ws.column_dimensions[col].width = width
    ws.freeze_panes = 'A2'
    ws.auto_filter.ref = f'A1:G{ws.max_row}'
    dv = DataValidation(type='decimal', operator='greaterThanOrEqual', formula1='0', allow_blank=True,
                        error='Room nights cannot be negative.')
    ws.add_data_validation(dv)
    dv.add(f'F2:F{max(ws.max_row, 2)}')
    dvc = DataValidation(type='textLength', operator='equal', formula1='3', allow_blank=True,
                         error='A currency code has three letters, e.g. AED or USD.')
    ws.add_data_validation(dvc)
    dvc.add(f'E2:E{max(ws.max_row, 2)}')

    seg = wb.create_sheet('Segments')
    seg.append(['resort_code', 'segment_code', 'segment_name', 'category', 'group', 'room_nights', 'revenue'])
    for cell in seg[1]:
        cell.fill, cell.font = head_fill, head_font
    for p, _ in seg_rows:
        for s in at_hand[p.pk]:
            seg.append([refs[p.pk], s.code, s.name, getattr(s.category, 'name', ''),
                        getattr(getattr(s.category, 'group', None), 'name', ''), 'yes', 'room revenue, 0 or more'])
        for code, t in EXTRA_CODES.items():
            seg.append([refs[p.pk], code, EXTRA_LABELS[t], 'Extra line', 'Total revenue', 'leave empty', 'amount, + or -'])
        if not actual:
            seg.append([refs[p.pk], CAPACITY_CODE, 'Rooms available', 'Capacity', 'Occupancy and RevPAR', 'room nights available', 'leave empty'])
    for col, width in zip('ABCDEFG', (12, 18, 34, 24, 20, 12, 24)):
        seg.column_dimensions[col].width = width
    seg.freeze_panes = 'A2'

    info = wb.create_sheet('Read me')
    lines = [
        f'Actual update template {year}, by month: the months that have started ({len(days)}).',
        '',
        'Fill revenue on the first sheet with the adjustment to the actuals, + or -. Leave a row empty to skip it.',
        'segment_code: SERVICE_CHARGE, ADJUSTMENT, REBATE or HEDGE; room_nights stays empty.',
        'date: the 1st of the month (e.g. 2026-03-01). Months that have not started cannot be adjusted.',
        "currency: ISO code of the amount, pre-filled with each property's own currency (e.g. AED).",
        'One file may hold several properties of the version (its organization, cluster or property).',
        'The same property, line and month may appear once, and only if it is not in the version yet.',
        'Any error refuses the whole file; the page lists the rows to fix.',
    ] if actual else [
        f'Budget template {year}, {"by month" if granularity == G.MONTH else "by day"}.',
        '',
        'Fill room_nights and revenue on the Budget sheet. Leave a row empty to skip it; you may delete rows.',
        'date: the 1st of the month for a budget by month (e.g. 2027-01-01); every day for a budget by day.',
        "A property's rows are all by month or all by day, in the file and in the version.",
        'segment_code: one of the property\'s segments (Segments sheet) or SERVICE_CHARGE, ADJUSTMENT, REBATE, HEDGE.',
        'The four extra lines adjust total revenue: revenue only, + or -, room_nights empty.',
        'CAPACITY: rooms available in the period, in room nights (rooms x days), revenue empty. Pre-filled with the',
        'actual rooms; change it for renovations or openings, or delete the rows to use the actual rooms.',
        'One file may hold several properties of the version (its organization, cluster or property).',
        'The same property, segment and date may appear once, and only if it is not in the version yet.',
        "currency: ISO code of the revenue, pre-filled with each property's own currency (e.g. AED).",
        'For a budget in another currency too (e.g. USD), copy the rows and change the currency and revenue.',
        'Room nights and rooms available are the same in every currency: leave room_nights empty on the copies',
        'to take them from the other currency; different values are refused. Revenue is in the row\'s currency.',
        'Any error refuses the whole file; the page lists the rows to fix.',
    ]
    for line in lines:
        info.append([line])
    info.column_dimensions['A'].width = 110
    info['A1'].font = Font(bold=True, size=13, color=PRIMARY)
    for row in info.iter_rows():
        row[0].alignment = Alignment(wrap_text=True)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------------- parsing

def _read_rows(upload) -> list[tuple[int, dict]]:
    """[(row number, {column: value})] from an .xlsx (sheet Budget, else the first) or a .csv."""
    name = (upload.name or '').lower()
    data = upload.read()
    if name.endswith('.csv'):
        text = data.decode('utf-8-sig')
        reader = csv.reader(io.StringIO(text))
        raw = list(reader)
    elif name.endswith(('.xlsx', '.xlsm')):
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        ws = wb['Budget'] if 'Budget' in wb.sheetnames else wb.worksheets[0]
        raw = [list(r) for r in ws.iter_rows(values_only=True)]
    else:
        raise ValueError('Upload the template as .xlsx, or a .csv with the same columns.')
    if not raw:
        raise ValueError('The file is empty.')
    header = [str(h or '').strip().lower().replace(' ', '_') for h in raw[0]]
    missing = [c for c in REQUIRED if c not in header]
    if missing:
        raise ValueError(f'Missing column(s): {", ".join(missing)}. Use the template.')
    pos = {c: header.index(c) for c in COLUMNS if c in header}
    out = []
    for n, r in enumerate(raw[1:], start=2):
        if r is None or all(v in (None, '') for v in r):
            continue
        out.append((n, {c: (r[i] if i < len(r) else None) for c, i in pos.items()}))
    return out


def _date(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = str(v or '').strip()
    for fmt in ('%Y-%m-%d', '%d/%m/%Y', '%d-%b-%Y', '%d-%m-%Y', '%Y/%m/%d'):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


def _num(v):
    """None for empty, Decimal for a number, False for garbage."""
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    try:
        return Decimal(str(v).replace(',', '').strip())
    except InvalidOperation:
        return False


@dataclass
class Result:
    ok: bool = False
    errors: list = field(default_factory=list)   # [(row, message)]
    created: int = 0
    skipped: int = 0
    properties: list = field(default_factory=list)
    granularity: dict = field(default_factory=dict)
    upload: BudgetUpload | None = None

    def error(self, row, msg):
        if len(self.errors) < MAX_ERRORS:
            self.errors.append((row, msg))


def load_file(version, upload_file, user) -> Result:
    """Check every row, then save them all in one transaction, or none."""
    res = Result()
    if not version.is_editable:
        res.error(None, f'{version} is {version.get_status_display().lower()}: make a new version or copy it to change figures.')
        return res
    try:
        rows = _read_rows(upload_file)
    except Exception as exc:  # noqa: BLE001 - shown to the user as the reason
        res.error(None, str(exc) if isinstance(exc, ValueError) else f'The file could not be read ({exc.__class__.__name__}).')
        return res

    actual = actuals.is_actual(version)
    covered = list(get_accessible_properties(user).filter(pk__in=version.covered_properties().values('pk'))
                   .exclude(resort__isnull=True).exclude(resort=''))
    # resort_code may hold the property code, or the resort code when one property of the version has it
    by_resort = defaultdict(list)
    for p in covered:
        by_resort[p.resort.upper()].append(p)
    props = {r: ps[0] for r, ps in by_resort.items() if len(ps) == 1}
    shared = {r for r, ps in by_resort.items() if len(ps) > 1}
    props.update({p.code.upper(): p for p in covered})
    used = {r.get('resort_code') and str(r['resort_code']).strip().upper() for _, r in rows}
    seg_idx = segment_index(list({props[c].pk: props[c] for c in used if c in props}.values()))

    parsed, seen = [], {}
    for n, r in rows:
        nights, revenue = _num(r.get('room_nights')), _num(r.get('revenue'))
        if nights is None and revenue is None:
            res.skipped += 1
            continue
        resort = str(r.get('resort_code') or '').strip().upper()
        prop = props.get(resort)
        if not prop:
            if resort in shared:
                res.error(n, f'Resort code "{resort}" is used by several properties in this version '
                             f'({", ".join(sorted(p.code for p in by_resort[resort]))}): write the property code instead.')
            else:
                res.error(n, f'Resort code "{resort or "(empty)"}" is not one of your properties in this version ({version.scope_label}).')
            continue
        day = _date(r.get('date'))
        if not day:
            res.error(n, f'Date "{r.get("date")}" is not a date (use 2027-01-31).')
            continue
        if day.year != version.year:
            res.error(n, f'{day:%Y-%m-%d} is outside {version.year}, the year of this version.')
            continue
        code = str(r.get('segment_code') or '').strip().upper()
        segment, line_type = None, (L.CAPACITY if code == CAPACITY_CODE else EXTRA_CODES.get(code))
        if actual:
            reason = actuals.refusal(line_type, day) if line_type else actuals.refusal(L.SEGMENT)
            if not reason and day.day != 1:
                reason = 'An actual update is by month: date each row on the 1st of its month.'
            if reason:
                res.error(n, f'{code or "(empty)"} {day:%Y-%m-%d}: {reason}')
                continue
        if line_type is None:
            segment = seg_idx.get(prop.id, {}).get(code)
            if segment is None:
                res.error(n, f'Segment "{code or "(empty)"}" is not a segment of {resort} with mapped market codes '
                             f'(see the Segments sheet), nor SERVICE_CHARGE, ADJUSTMENT, REBATE, HEDGE or CAPACITY.')
                continue
            line_type = L.SEGMENT
        if nights is False or revenue is False:
            res.error(n, 'room_nights and revenue must be numbers.')
            continue
        try:
            code_cur = cur.clean(r.get('currency'), prop)
        except cur.CurrencyError as exc:
            res.error(n, str(exc))
            continue
        if line_type == L.SEGMENT:
            if (nights or 0) < 0 or (revenue or 0) < 0:
                res.error(n, 'Room nights and room revenue of a segment cannot be negative.')
                continue
        elif line_type == L.CAPACITY:
            if (nights is not None and nights < 0) or revenue:
                res.error(n, 'CAPACITY takes the rooms available (room nights, 0 or more) in room_nights; leave revenue empty.')
                continue
            revenue = Decimal(0)
        elif nights:
            res.error(n, f'{code} carries an amount only: leave room_nights empty.')
            continue
        else:
            nights = None
        key = (prop.id, code_cur, line_type, segment.id if segment else None, day)
        if key in seen:
            res.error(n, f'Duplicate of row {seen[key]}: {resort} {code} {day:%Y-%m-%d} {code_cur} appears twice.')
            continue
        seen[key] = n
        parsed.append([n, prop, line_type, segment, day, nights, revenue or Decimal(0), code_cur])

    # room nights and rooms available are the same in every currency (file and version)
    with_nights = [i for i in parsed if i[2] in (L.SEGMENT, L.CAPACITY)]
    pids = {i[1].id for i in with_nights}
    known = {}
    for pid, lt, sid, per, nts in BudgetLine.objects.filter(version=version, property_id__in=pids, line_type__in=[L.SEGMENT, L.CAPACITY]) \
            .values_list('property_id', 'line_type', 'segment_id', 'period', 'room_nights'):
        known[(pid, lt, sid, per)] = Decimal(nts or 0)
    given = {}
    for i in with_nights:
        if i[5] is not None:
            k = (i[1].id, i[2], i[3].id if i[3] else None, i[4])
            given.setdefault(k, []).append(i)
    for k, items in given.items():
        vals = {Decimal(i[5]) for i in items} | ({known[k]} if k in known else set())
        if len(vals) > 1:
            i = items[0]
            res.error(i[0], f'{i[1].resort} {i[3].code if i[3] else CAPACITY_CODE} {i[4]:%Y-%m-%d}: room nights differ between currencies '
                            f'({", ".join(f"{v:,.2f}" for v in sorted(vals))}). They must be the same in every currency.')
    for i in with_nights:
        if i[5] is None:
            k = (i[1].id, i[2], i[3].id if i[3] else None, i[4])
            src = known.get(k, given[k][0][5] if k in given else None)
            if src is None and i[2] == L.CAPACITY:
                res.error(i[0], 'CAPACITY takes the rooms available (room nights, 0 or more) in room_nights; leave revenue empty.')
            i[5] = Decimal(src or 0)

    # one granularity per property: by month when every date is the 1st
    by_prop: dict[int, list] = {}
    for item in parsed:
        by_prop.setdefault(item[1].id, []).append(item)
    existing_gran = dict(BudgetLine.objects.filter(version=version, property_id__in=by_prop)
                         .values_list('property_id', 'granularity').distinct())
    gran = {}
    for pid, items in by_prop.items():
        g = G.MONTH if all(i[4].day == 1 for i in items) else G.DAY
        prop = items[0][1]
        if existing_gran.get(pid) and existing_gran[pid] != g:
            res.error(None, f'{prop.resort} is {dict(G.choices)[existing_gran[pid]].lower()} in this version; '
                            f'this file has it {dict(G.choices)[g].lower()}. Keep one way per property.')
        gran[pid] = g

    # no duplicate transactions: nothing already in the version
    if parsed:
        have = set(BudgetLine.objects.filter(version=version, property_id__in=by_prop)
                   .values_list('property_id', 'currency', 'line_type', 'segment_id', 'period'))
        for n, prop, lt, seg, day, _, _, code_cur in parsed:
            if (prop.id, code_cur, lt, seg.id if seg else None, day) in have:
                res.error(n, f'{prop.resort} {seg.code if seg else CODE_OF_TYPE[lt]} {day:%Y-%m-%d} {code_cur} is already in '
                             f'{version.name}. Change it in the editor, or remove that property from the version first.')

    if res.errors:
        return res
    if not parsed:
        res.error(None, 'No figures found: fill room_nights and/or revenue on the Budget sheet.')
        return res

    with transaction.atomic():
        up = BudgetUpload.objects.create(
            version=version, file_name=upload_file.name[:255], uploaded_by=user, rows=len(parsed),
            properties=', '.join(sorted({i[1].resort for i in parsed}))[:500],
            granularity='/'.join(sorted(set(gran.values()))),
        )
        BudgetLine.objects.bulk_create([
            BudgetLine(version=version, property=prop, line_type=lt, segment=seg, granularity=gran[prop.id],
                       period=day, currency=code_cur, room_nights=nights, revenue=revenue, upload=up, updated_by=user)
            for n, prop, lt, seg, day, nights, revenue, code_cur in parsed
        ])
        # a line loaded in one currency appears in the property's other currencies too (same nights, no revenue yet)
        from apps.planning.budget.services import sync_nights
        for prop, code_cur in {(i[1], i[7]) for i in parsed}:
            sync_nights(version, prop, code_cur, user)
        version.updated_by = user
        version.save(update_fields=['updated_by', 'updated_at'])
        from apps.planning.budget import publish
        publish.publish(version, {i[1].id for i in parsed})
    res.ok, res.created, res.upload = True, len(parsed), up
    res.properties = sorted({i[1].resort for i in parsed})
    res.granularity = {props_r: gran[pid] for pid, items in by_prop.items() for props_r in [items[0][1].resort]}
    return res


def month_days(day: date) -> int:
    return calendar.monthrange(day.year, day.month)[1]
