"""
Exchange rates: who sees and changes which table, the starter table, the grid, the Excel template and import,
and the lookup other features use (`rate_for`, `convert`).

Who:
* sees a table: the site owner (all); others the tables of the portfolios they can see (their own and shared
  ones of their organizations, `scope.visible_portfolios`) and the organization-wide tables of their
  organizations.
* changes a table: the site owner; the portfolio's owner; for a shared portfolio or an organization-wide
  table, an Owner or Admin of that organization.
* adds or changes currencies: the site owner only.
"""

from __future__ import annotations

import io
import re
from collections import defaultdict
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.core.common.access import get_accessible_properties, user_is_admin, user_is_site_owner
from apps.planning.exchange.iso_currencies import USD_PEGS
from apps.planning.exchange.models import Currency, Rate, RateTable

MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
CODE = re.compile(r'^[A-Z]{3}$')
MAX_RATE = Decimal('1e12')


class RateError(ValueError):
    """A refused value; the message is shown to the user."""


# --------------------------------------------------------------------------- access
def user_org_ids(user) -> set[int]:
    return set(get_accessible_properties(user).values_list('organization_id', flat=True))


def visible_tables(user):
    from apps.properties.core.scope import visible_portfolios
    qs = RateTable.objects.select_related('target', 'portfolio', 'organization')
    if user_is_site_owner(user):
        return qs
    orgs = user_org_ids(user)
    return qs.filter(Q(portfolio__in=visible_portfolios(user)) | Q(portfolio__isnull=True, organization_id__in=orgs))


def can_edit(user, table: RateTable) -> bool:
    if user_is_site_owner(user):
        return True
    if table.portfolio_id and table.portfolio.owner_id == user.pk:
        return True
    if not user_is_admin(user) or table.organization_id not in user_org_ids(user):
        return False
    return table.portfolio_id is None or table.portfolio.is_shared


def can_manage_currencies(user) -> bool:
    return user_is_site_owner(user)


def editable_owners(user):
    """Where the user may create a table: (value, label, organization_id) for their portfolios and, for an
    Owner/Admin, their organizations as a whole. Value: 'portfolio:<id>' or 'org:<id>'."""
    from apps.properties.core.models import Organization
    from apps.properties.core.scope import visible_portfolios
    out = []
    admin, site = user_is_admin(user), user_is_site_owner(user)
    for p in visible_portfolios(user).select_related('organization'):
        if site or p.owner_id == user.pk or (p.is_shared and admin):
            out.append((f'portfolio:{p.pk}', f'Portfolio: {p.name}', p.organization_id))
    if admin or site:
        orgs = Organization.objects.all() if site else Organization.objects.filter(pk__in=user_org_ids(user))
        for o in orgs.order_by('name'):
            out.append((f'org:{o.pk}', f'Organization: {o.name} (all properties)', o.pk))
    return out


def resolve_owner(user, value: str):
    """(organization_id, portfolio or None) for an owner choice the user may use, else RateError."""
    from apps.properties.core.models import Portfolio
    for v, _label, org_id in editable_owners(user):
        if v == value:
            if v.startswith('portfolio:'):
                return org_id, Portfolio.objects.get(pk=int(v.split(':')[1]))
            return org_id, None
    raise RateError('Choose a portfolio or organization you can change.')


# --------------------------------------------------------------------------- scope helpers
def property_currency(prop) -> str:
    code = (getattr(prop, 'currency', '') or '').strip().upper()[:3]
    return code if CODE.match(code) else ''


def currency_usage(properties) -> dict[str, dict]:
    """Per currency: how many of these properties report in it and in which countries (the "map all EU
    countries" view: every country using EUR shares the EUR row)."""
    use = defaultdict(lambda: {'count': 0, 'countries': set()})
    for p in properties:
        code = property_currency(p)
        if code:
            use[code]['count'] += 1
            if p.country:
                use[code]['countries'].add(p.country.strip())
    return {k: {'count': v['count'], 'countries': sorted(v['countries'])} for k, v in use.items()}


def tables_for_scope(user, scope):
    """Tables to list for the working scope: the portfolio's own and organization-wide ones when a portfolio
    is chosen; else everything the user can see in the scope's organizations."""
    qs = visible_tables(user)
    if scope is None:
        return qs.none()
    if scope.portfolio is not None:
        return qs.filter(Q(portfolio=scope.portfolio) | Q(portfolio__isnull=True, organization_id=scope.portfolio.organization_id))
    orgs = {p.organization_id for p in scope.properties}
    return qs.filter(organization_id__in=orgs) if orgs else qs.none()


@transaction.atomic
def ensure_starter(user, scope) -> RateTable | None:
    """A starter table when the scope has none: for the chosen portfolio (if the user may change it), else
    organization-wide (Owner/Admin). Target USD, monthly, listing the scope's currencies, with only the fixed
    USD pegs filled in; flagged as a sample until someone saves it."""
    if scope is None or not scope.properties or tables_for_scope(user, scope).exists():
        return None
    if scope.portfolio is not None:
        owner = f'portfolio:{scope.portfolio.pk}'
    else:
        owner = f'org:{scope.properties[0].organization_id}'
    try:
        org_id, portfolio = resolve_owner(user, owner)
    except RateError:
        return None
    from apps.properties.core.models import Organization
    usd = Currency.objects.filter(code='USD').first()
    if usd is None:
        return None
    codes = set(currency_usage(scope.properties)) | {'USD'}
    table = RateTable(organization_id=org_id, portfolio=portfolio, target=usd, kind=RateTable.Kind.MONTHLY,
                      name=f'{portfolio.name if portfolio else Organization.objects.get(pk=org_id).name} → USD (sample)',
                      basis='Sample: only the fixed USD pegs are filled in. Enter or import your rates.',
                      as_of=timezone.localdate(), is_sample=True, created_by=user, updated_by=user)
    table.set_sources(codes)
    table.save()
    year = timezone.localdate().year
    known = {c.code: c for c in Currency.objects.filter(code__in=codes)}
    Rate.objects.bulk_create([
        Rate(table=table, source=known[code], year=y, month=m, rate=Decimal(USD_PEGS[code]), updated_by=user)
        for code in codes if code in USD_PEGS and code in known for y in (year - 1, year) for m in range(1, 13)
    ])
    return table


# --------------------------------------------------------------------------- reading and writing rates
def parse_rate(value) -> Decimal | None:
    """A rate from a form or a sheet: empty → None; otherwise a positive number."""
    if value is None:
        return None
    if isinstance(value, (int, float, Decimal)):
        text = str(value)
    else:
        text = str(value).strip().replace(',', '')
    if text == '':
        return None
    try:
        d = Decimal(text)
    except InvalidOperation:
        raise RateError(f'"{value}" is not a number.')
    if not d.is_finite() or d <= 0 or d >= MAX_RATE:
        raise RateError(f'{value} is not a valid rate: use a number above 0.')
    return d.quantize(Decimal('1e-10'))


def fmt(value) -> str | None:
    """A rate for display and inputs: plain digits, no trailing zeros, never 1E+1."""
    if value is None:
        return None
    text = format(Decimal(value), 'f')
    return text.rstrip('0').rstrip('.') if '.' in text else text


def grid(table: RateTable, year: int) -> dict[str, dict[int, Decimal]]:
    """{source code: {month: rate}} for one year (constant tables: month 0)."""
    y = 0 if table.is_constant else year
    out = defaultdict(dict)
    for code, month, rate in table.rates.filter(year=y).values_list('source__code', 'month', 'rate'):
        out[code][month] = rate
    return out


def months_of(table: RateTable) -> list[int]:
    return [0] if table.is_constant else list(range(1, 13))


@transaction.atomic
def save_cells(table: RateTable, user, cells: dict[tuple[str, int, int], Decimal | None]) -> dict:
    """Write {(code, year, month): rate or None}. None deletes the cell. Codes are added to the table's list.
    Returns counts. Constant tables store year 0 / month 0."""
    codes = {c for c, _y, _m in cells}
    known = {c.code: c for c in Currency.objects.filter(code__in=codes)}
    unknown = sorted(codes - set(known))
    if unknown:
        raise RateError(f'Unknown currency code{"s" if len(unknown) > 1 else ""}: {", ".join(unknown)}.')
    existing = {(r.source.code, r.year, r.month): r for r in
                table.rates.select_related('source').filter(source__code__in=codes)}
    new, changed, removed = [], [], []
    for (code, year, month), value in cells.items():
        if table.is_constant:
            year, month = 0, 0
        key = (code, year, month)
        row = existing.get(key)
        if value is None:
            if row is not None:
                removed.append(row.pk)
        elif row is None:
            new.append(Rate(table=table, source=known[code], year=year, month=month, rate=value, updated_by=user))
        elif row.rate != value:
            row.rate, row.updated_by = value, user
            changed.append(row)
    Rate.objects.bulk_create(new)
    if changed:
        Rate.objects.bulk_update(changed, ['rate', 'updated_by', 'updated_at'])
    if removed:
        Rate.objects.filter(pk__in=removed).delete()
    if new or changed or removed or codes - set(table.source_codes):
        table.set_sources(set(table.source_codes) | codes)
        table.updated_by = user
        table.is_sample = False
        table.save(update_fields=['sources', 'updated_by', 'is_sample', 'updated_at'])
    return {'added': len(new), 'changed': len(changed), 'removed': len(removed)}


@transaction.atomic
def copy_table(table: RateTable, user, *, name: str, as_of, kind: str | None = None, freeze: tuple[int, int] | None = None,
               owner: str | None = None) -> RateTable:
    """A new table from an existing one: a new as-of version (all rates copied), or with `freeze=(year, month)`
    a constant table holding that month's rates (e.g. Constant USD from last December)."""
    org_id, portfolio = (table.organization_id, table.portfolio) if owner is None else resolve_owner(user, owner)
    kind = RateTable.Kind.CONSTANT if freeze else (kind or table.kind)
    new = RateTable.objects.create(
        organization_id=org_id, portfolio=portfolio, name=name, target=table.target, kind=kind,
        basis=(f'Rates of {MONTHS[freeze[1] - 1]} {freeze[0]} from "{table.name}"' if freeze else table.basis),
        as_of=as_of, sources=table.sources, created_by=user, updated_by=user)
    if freeze:
        y, m = (0, 0) if table.is_constant else freeze
        src = table.rates.filter(year=y, month=m)
        Rate.objects.bulk_create([Rate(table=new, source_id=r.source_id, year=0, month=0, rate=r.rate, updated_by=user) for r in src])
    else:
        Rate.objects.bulk_create([Rate(table=new, source_id=r.source_id, year=r.year, month=r.month, rate=r.rate, updated_by=user)
                                  for r in table.rates.all()])
    return new


# --------------------------------------------------------------------------- lookup for other features
def rate_for(table: RateTable, source: str, year: int, month: int) -> Decimal | None:
    """1 unit of `source` in the table's target currency for that month (1 for the target itself)."""
    source = (source or '').upper()
    if source == table.target.code:
        return Decimal(1)
    y, m = (0, 0) if table.is_constant else (year, month)
    return table.rates.filter(source__code=source, year=y, month=m).values_list('rate', flat=True).first()


def convert(amount, table: RateTable, source: str, year: int, month: int) -> Decimal | None:
    r = rate_for(table, source, year, month)
    return None if r is None or amount is None else Decimal(str(amount)) * r


# --------------------------------------------------------------------------- Excel
HEADER = re.compile(r'^(\d{4})-(\d{2})$')


def template_years(table: RateTable, years: list[int]) -> list[int]:
    return [0] if table.is_constant else years


def build_workbook(table: RateTable, years: list[int], usage: dict[str, dict]) -> bytes:
    """Sheet "Rates": one row per source currency, one column per month of the chosen years (YYYY-MM), filled
    with the current rates; constant tables have one "Rate" column. Sheet "Read me" explains the import."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = 'Rates'
    from apps.core.common.excel_theme import PRIMARY, WHITE
    head_fill = PatternFill('solid', fgColor=PRIMARY)
    head_font = Font(bold=True, color=WHITE)
    cols = ['Source currency', 'Name', 'Used by']
    periods = [(0, 0)] if table.is_constant else [(y, m) for y in years for m in range(1, 13)]
    cols += ['Rate' if table.is_constant else f'{y}-{m:02d}' for y, m in periods]
    ws.append(cols)
    for i, _ in enumerate(cols, start=1):
        c = ws.cell(row=1, column=i)
        c.fill, c.font, c.alignment = head_fill, head_font, Alignment(horizontal='center')
    names = dict(Currency.objects.values_list('code', 'name'))
    values = defaultdict(dict)
    ys = {y for y, _m in periods}
    for code, y, m, rate in table.rates.filter(year__in=ys).values_list('source__code', 'year', 'month', 'rate'):
        values[code][(y, m)] = float(rate)
    for code in sorted(set(table.source_codes) | set(values)):
        if code == table.target.code:
            continue
        u = usage.get(code)
        used = f'{u["count"]} propert{"y" if u["count"] == 1 else "ies"}: {", ".join(u["countries"][:8])}' if u else ''
        ws.append([code, names.get(code, ''), used] + [values[code].get(p) for p in periods])
    ws.freeze_panes = 'D2'
    ws.column_dimensions['A'].width = 16
    ws.column_dimensions['B'].width = 28
    ws.column_dimensions['C'].width = 34
    for i in range(4, len(cols) + 1):
        ws.column_dimensions[get_column_letter(i)].width = 12
        for row in ws.iter_rows(min_row=2, min_col=i, max_col=i):
            row[0].number_format = '0.0000######'

    info = wb.create_sheet('Read me')
    for line in [
        [f'Exchange rates: {table.name}'],
        [f'Target currency: {table.target.code} ({table.target.name}). Each value is how many {table.target.code} one unit of the source currency is worth.'],
        [f'Type: {table.get_kind_display()}' + (' (one rate per currency, used for every month).' if table.is_constant else ' (one rate per currency and month).')],
        [f'As of: {table.as_of:%d %b %Y}'],
        [''],
        ['How to import'],
        ['1. Fill in or change rates on the "Rates" sheet. Keep the column headers as they are (YYYY-MM).'],
        ['2. Add a row for another currency by typing its three-letter code in column A.'],
        ['3. An empty cell leaves the current rate unchanged; type 0 or delete the rate in the portal to remove one.'],
        ['4. In the portal, open the table and use Import Excel.'],
    ]:
        info.append(line)
    info['A1'].font = Font(bold=True, size=13, color=PRIMARY)
    info['A6'].font = Font(bold=True)
    info.column_dimensions['A'].width = 110
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def read_workbook(table: RateTable, upload) -> tuple[dict, list[str]]:
    """Cells to save from an uploaded template, and the problems found (row-level; nothing is saved when any)."""
    from openpyxl import load_workbook
    try:
        wb = load_workbook(upload, read_only=True, data_only=True)
    except Exception:
        raise RateError('The file is not an Excel workbook (.xlsx).')
    ws = wb['Rates'] if 'Rates' in wb.sheetnames else wb.worksheets[0]
    rows = ws.iter_rows(values_only=True)
    header = [str(h).strip() if h is not None else '' for h in next(rows, [])]
    periods = {}
    for i, h in enumerate(header):
        if table.is_constant and h.lower() == 'rate':
            periods[i] = (0, 0)
        m = HEADER.match(h)
        if m and not table.is_constant and 1 <= int(m.group(2)) <= 12:
            periods[i] = (int(m.group(1)), int(m.group(2)))
    if not periods:
        raise RateError('No rate columns found: the header must have "Rate" (constant table) or months as YYYY-MM.')
    known = set(Currency.objects.filter(is_active=True).values_list('code', flat=True))
    cells, problems = {}, []
    for n, row in enumerate(rows, start=2):
        if not row or row[0] is None or str(row[0]).strip() == '':
            continue
        code = str(row[0]).strip().upper()
        if code not in known:
            problems.append(f'Row {n}: {code} is not a currency code in the portal.')
            continue
        if code == table.target.code:
            continue
        for i, (y, m) in periods.items():
            raw = row[i] if i < len(row) else None
            if raw is None or str(raw).strip() == '':
                continue
            if str(raw).strip() in ('0', '0.0'):
                cells[(code, y, m)] = None
                continue
            try:
                cells[(code, y, m)] = parse_rate(raw)
            except RateError as exc:
                problems.append(f'Row {n} ({code}), {header[i]}: {exc}')
    return cells, problems


# ---------------------------------------------------------------------------------------------- page actions
# The actions of the exchange rate pages, shared by the Django views and the Angular app's API (apps/api/app).

def create_table(user, scope, *, name: str, target_code: str, kind: str, owner: str, basis: str = '', as_of=None) -> RateTable:
    """A new table for one of the user's portfolios or organizations, listing the scope's currencies."""
    import datetime as dt
    name = (name or '').strip()[:120]
    target = Currency.objects.filter(code=(target_code or '').upper(), is_active=True).first()
    if not name or target is None:
        raise RateError('Give the table a name and a target currency.')
    org_id, portfolio = resolve_owner(user, owner or '')
    table = RateTable(organization_id=org_id, portfolio=portfolio, name=name, target=target,
                      kind=kind if kind in RateTable.Kind.values else RateTable.Kind.MONTHLY,
                      basis=(basis or '').strip()[:160], as_of=as_of or dt.date.today(), created_by=user, updated_by=user)
    table.set_sources(currency_usage(scope.properties if scope else []).keys())
    table.save()
    return table


def save_grid(table: RateTable, user, year: int, values: dict[str, dict[int, str]], add: str = '') -> dict:
    """Save the grid of one year: values[CODE][month] = the text typed (empty = remove that rate). Only cells that
    changed are written, so an untouched empty cell never deletes anything. `add`: a currency to add to the table.
    Returns {'added', 'changed', 'removed', 'currency_added'}; raises RateError (nothing saved) on a bad value."""
    months = months_of(table)
    cells, problems = {}, []
    for code, row in values.items():
        code = (code or '').strip().upper()
        if not CODE.match(code):
            continue
        for m in months:
            if m not in row:
                continue
            try:
                cells[(code, year, m)] = parse_rate(row[m])
            except RateError as exc:
                problems.append(f'{code} {"" if table.is_constant else MONTHS[m - 1]}: {exc}')
    if problems:
        raise RateError('Nothing saved. ' + ' '.join(problems[:6]) + (' …' if len(problems) > 6 else ''))
    current = grid(table, year)
    cells = {k: v for k, v in cells.items() if current.get(k[0], {}).get(0 if table.is_constant else k[2]) != v}
    result = save_cells(table, user, cells)
    add = (add or '').strip().upper()
    result['currency_added'] = ''
    if add and Currency.objects.filter(code=add, is_active=True).exists() and add not in table.source_codes:
        table.set_sources([*table.source_codes, add])
        table.save(update_fields=['sources', 'updated_at'])
        result['currency_added'] = add
    return result


def update_details(table: RateTable, user, *, name=None, basis=None, as_of=None, target_code: str = '') -> str:
    """Rename, change the source text, as-of date or target. Returns a warning when the target changed."""
    if name is not None:
        table.name = name.strip()[:120] or table.name
    if basis is not None:
        table.basis = basis.strip()[:160]
    if as_of:
        table.as_of = as_of
    warning = ''
    target = Currency.objects.filter(code=(target_code or '').upper(), is_active=True).first()
    if target and target != table.target:
        table.target = target
        warning = f'Target changed to {target.code}: check that every rate is now in {target.code}.'
    table.updated_by = user
    table.save()
    return warning


def remove_currency(table: RateTable, code: str) -> None:
    """Take a source currency and all its rates (every year) out of the table."""
    code = (code or '').upper()
    table.rates.filter(source__code=code).delete()
    table.set_sources([c for c in table.source_codes if c != code])
    table.save(update_fields=['sources', 'updated_at'])


def import_workbook(table: RateTable, user, upload) -> dict:
    """An Excel template back, all or nothing. Raises RateError with the problems (nothing saved)."""
    if upload.size > 10 * 1024 * 1024:
        raise RateError('The file is larger than 10 MB: use the template from this page.')
    cells, problems = read_workbook(table, upload)
    if problems:
        raise RateError('Nothing imported. ' + ' '.join(problems[:8]) + (f' … and {len(problems) - 8} more.' if len(problems) > 8 else ''))
    return save_cells(table, user, cells)
