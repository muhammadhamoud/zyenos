"""
Settings > Mappings: export the mappings to Excel, change them or add codes, import the file back.

Both run as background jobs (apps/jobs), followed by the progress card in the corner:
  mappings_export  builds the workbook (apps/properties/core/setup_workbook.py, mode='mappings': per mapping type a
                   standards sheet and a codes sheet, every row starting with the property code) into
                   MEDIA_ROOT/exports/mappings/<job>/; the card downloads it, the bell links to it (kept KEEP_HOURS).
  mappings_import  checks the whole file, then saves it property by property; the page that started it reloads and
                   shows the result once (or every problem with its sheet and row; nothing saved).
"""

from __future__ import annotations

import re
import shutil
import time
import uuid
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.urls import reverse
from django.utils import timezone
from django.utils.text import get_valid_filename

KIND_EXPORT = 'mappings_export'
KIND_IMPORT = 'mappings_import'
KEEP_HOURS = 24
SHOW_MINUTES = 30
MAX_LINES = 300


def _root(*parts) -> Path:
    return Path(settings.MEDIA_ROOT).joinpath(*parts)


def _cleanup(folder: Path):
    """Remove export folders older than KEEP_HOURS."""
    if not folder.is_dir():
        return
    cutoff = time.time() - KEEP_HOURS * 3600
    for d in folder.iterdir():
        try:
            if d.is_dir() and d.stat().st_mtime < cutoff:
                shutil.rmtree(d, ignore_errors=True)
        except OSError:
            pass


ONE_PROPERTY = 'Choose one property: exporting several at once is for the site owner only.'


def export_properties(request) -> list:
    """The properties an export may cover: the working scope's properties with a resort code. One at a time
    (bandwidth, build time); the site owner may also export them all in one file."""
    from apps.properties.core.scope import get_scope
    scope = get_scope(request)
    return sorted((p for p in (scope.properties if scope else []) if p.resort), key=lambda p: (p.name or '').lower())


def export_choice(request) -> dict:
    """What the export box offers: the properties to choose from and whether "all of them" is allowed."""
    from apps.core.common.access import user_is_site_owner
    props = export_properties(request)
    return {'properties': [{'id': p.pk, 'code': (p.resort or p.code or '').upper(), 'name': p.name} for p in props],
            'all': user_is_site_owner(request.user) and len(props) > 1}


ALL_PROPERTIES = 'all'


def pick_export_properties(request, wanted: str) -> tuple[list, str]:
    """(properties, refusal): `wanted` is a property id, or 'all' (site owner only). Empty is fine only when the
    scope has one property."""
    from apps.core.common.access import user_is_site_owner
    props = export_properties(request)
    if not props:
        return [], 'No property with a resort code in your working scope.'
    if wanted == ALL_PROPERTIES:
        return (props, '') if user_is_site_owner(request.user) or len(props) == 1 else ([], ONE_PROPERTY)
    if wanted:
        props = [p for p in props if str(p.pk) == str(wanted)]
        return props, '' if props else 'That property is not in your working scope.'
    return (props, '') if len(props) == 1 else ([], 'Choose the property to export.')


def export_name(props, domain_label: str | None, code_filter: dict | None = None) -> str:
    """Property code(s) first, like the budget templates: DXBJV_mappings_segmentation_20261205.xlsx
    (filtered: DXBJV_mappings_segmentation_review-active_20261205.xlsx)."""
    codes = sorted({(p.resort or p.code or '').upper() for p in props})
    who = '-'.join(codes) if len(codes) <= 3 else f'{codes[0]}+{len(codes) - 1}'
    what = re.sub(r'[^a-z0-9]+', '-', (domain_label or 'all').lower()).strip('-') or 'all'
    who = re.sub(r'[^A-Za-z0-9+-]', '', who) or 'properties'
    tags = '-'.join(k for k in ('review', 'active') if (code_filter or {}).get(k))
    return f'{who}_mappings_{what}{"_" + tags if tags else ""}_{timezone.localdate():%Y%m%d}.xlsx'


def run_export(ctx, props, user) -> dict:
    from apps.jobs.models import BackgroundJob
    from apps.properties.core.setup_workbook import SetupError, build_workbook

    p = ctx.params
    if not props:
        raise ValueError('No property to export.')

    def progress(done, total, message):
        ctx.check_cancel()
        ctx.progress(done, total, message)

    try:
        data = build_workbook(properties=props, domain_keys=p.get('domain_keys') or None, user=user,
                              mode='mappings', progress=progress, code_filter=p.get('code_filter') or None)
    except SetupError as exc:
        raise ValueError(str(exc)) from None
    name = p['filename']
    _cleanup(_root('exports', 'mappings'))
    folder = _root('exports', 'mappings', str(ctx.job.pk))
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(data)
    link = reverse('jobs:file', args=[ctx.job.pk])
    ctx.job.link_url = link            # the bell notification links to the download
    BackgroundJob.objects.filter(pk=ctx.job.pk).update(link_url=link)
    ctx.progress(ctx.job.progress_total or 1, ctx.job.progress_total or 1, 'Ready', force=True)
    from apps.properties.core.setup_workbook import code_filter_text
    only = code_filter_text(p.get('code_filter'))
    return {'summary': f'{name} is ready: {len(props)} propert{"y" if len(props) == 1 else "ies"}'
                       f'{", " + only if only else ""} (kept for {KEEP_HOURS} hours).',
            'file': str((folder / name).relative_to(settings.MEDIA_ROOT)), 'filename': name, 'bytes': len(data)}


def save_upload(upload) -> tuple[str, str]:
    name = (upload.name or 'mappings.xlsx').replace('\\', '/').rsplit('/', 1)[-1]
    folder = _root('uploads', 'mappings', uuid.uuid4().hex)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (get_valid_filename(name) or 'mappings.xlsx')
    with open(path, 'wb') as out:
        for chunk in upload.chunks():
            out.write(chunk)
    return str(path.relative_to(settings.MEDIA_ROOT)), name


def run_import(ctx, user) -> dict:
    from apps.core.common.access import can_manage_mappings
    from apps.properties.core.selectors import get_accessible_properties
    from apps.properties.core.setup_workbook import SetupError, load_workbook_file

    p = ctx.params
    path, name, check_only = _root(p['path']), p['filename'], bool(p.get('check_only'))
    out = {'file': name, 'check_only': check_only, 'ok': False, 'errors': [], 'error_count': 0, 'lines': [],
           'updated': 0, 'unchanged': 0, 'saved': False}
    try:
        if not can_manage_mappings(user):
            raise SetupError('Only an Owner or Admin can import mappings.')
        allowed = set(get_accessible_properties(user).values_list('pk', flat=True))
        report = load_workbook_file(str(path), user, check_only=check_only, fill_gaps=False, expect='mappings',
                                    allowed_ids=allowed, progress=lambda d, t, m: ctx.progress(d, t, m))
    except SetupError as exc:
        out.update(errors=[str(exc)], error_count=1)
        ctx.job.result = {'import': out}
        raise ValueError(f'{name}: {exc}') from None
    finally:
        shutil.rmtree(path.parent, ignore_errors=True)
    changed = [line for line in report.lines if not line.endswith(': unchanged')]
    out.update(ok=not report.errors, errors=report.errors[:MAX_LINES], error_count=len(report.errors),
               lines=changed[:MAX_LINES], updated=report.updated, unchanged=report.unchanged, saved=report.saved)
    ctx.job.result = {'import': out}      # kept when the job fails below
    if report.errors:
        raise ValueError(f'{name}: {len(report.errors)} problem(s) to fix. Nothing was saved.')
    n = report.updated
    if check_only:
        summary = f'{name} checked: {n} propert{"y" if n == 1 else "ies"} would change, {report.unchanged} unchanged. Nothing was saved.'
    else:
        summary = f'{name} imported: {n} propert{"y" if n == 1 else "ies"} changed, {report.unchanged} unchanged.'
    return {'import': out, 'summary': summary}


def latest_result(user):
    """The user's last finished import, once (then marked shown)."""
    from apps.jobs.models import BackgroundJob
    job = (BackgroundJob.objects.filter(kind=KIND_IMPORT, created_by=user, status__in=['done', 'failed'],
                                        finished_at__gte=timezone.now() - timedelta(minutes=SHOW_MINUTES))
           .order_by('-finished_at').first())
    res = (job.result or {}) if job else {}
    if not res.get('import') or res.get('shown'):
        return None
    BackgroundJob.objects.filter(pk=job.pk).update(result={**res, 'shown': True})
    return res['import']


def running_imports(user) -> list[int]:
    from apps.jobs.models import BackgroundJob
    return list(BackgroundJob.objects.filter(kind=KIND_IMPORT, created_by=user, status__in=BackgroundJob.ACTIVE)
                .values_list('pk', flat=True))


def start_import(user, upload, check_only: bool, link_url: str) -> tuple[str, str]:
    """Check and queue an uploaded mappings file (the Django page and the Angular API). ('success' | 'info' | 'error',
    message); the import itself runs as a background job and its result comes from latest_result()."""
    from apps.jobs.models import BackgroundJob
    from apps.jobs.runner import submit
    if not upload:
        return 'error', 'Choose the mappings file (.xlsx) first.'
    if not (upload.name or '').lower().endswith('.xlsx'):
        return 'error', 'Import the mappings file as .xlsx (export one, fill it in, import it).'
    if BackgroundJob.objects.filter(kind=KIND_IMPORT, created_by=user, status__in=BackgroundJob.ACTIVE).exists():
        return 'info', 'An import is already running: wait for it to finish, then import the next file.'
    rel, name = save_upload(upload)
    submit(KIND_IMPORT, {'path': rel, 'filename': name, 'check_only': check_only, 'user_id': user.pk},
           user=user, title=f'{"Check" if check_only else "Import"} mappings {name}', link_url=link_url)
    return 'success', f'{name} is being {"checked" if check_only else "imported"}: the result shows here when it is done.'
