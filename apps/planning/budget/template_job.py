"""
Templates are built in the background (a BackgroundJob of kind `plan_template`): a daily template for many
properties takes a while, so the page shows the progress and downloads the file when it is ready. Whoever
left the page finds it in the bell notification, which links to the download.

Files are kept under MEDIA_ROOT/exports/templates/<job id>/ for KEEP_HOURS, then removed.
"""

from __future__ import annotations

import re
import shutil
import time
from pathlib import Path

from django.conf import settings
from django.urls import reverse

KIND = 'plan_template'
KEEP_HOURS = 24


def export_dir() -> Path:
    return Path(settings.MEDIA_ROOT) / 'exports' / 'templates'


def file_name(props, kind: str, year: int, granularity_is_month: bool) -> str:
    """Resort code(s) first, so the templates of several properties sort and read apart."""
    codes = sorted({(p.resort or '').upper() for p in props if p.resort})
    who = '-'.join(codes) if len(codes) <= 3 else f'{codes[0]}+{len(codes) - 1}'
    who = re.sub(r'[^A-Za-z0-9+-]', '', who) or 'properties'
    return f'{who}_{kind}_template_{year}_{"monthly" if granularity_is_month else "daily"}.xlsx'


def file_path(job) -> Path | None:
    """The finished file of a job, if it is still there."""
    name = (job.result or {}).get('filename')
    if not name or job.status != 'done':
        return None
    p = export_dir() / str(job.pk) / name
    return p if p.is_file() else None


def cleanup():
    """Remove template files older than KEEP_HOURS."""
    root = export_dir()
    if not root.is_dir():
        return
    cutoff = time.time() - KEEP_HOURS * 3600
    for d in root.iterdir():
        try:
            if d.is_dir() and d.stat().st_mtime < cutoff:
                shutil.rmtree(d, ignore_errors=True)
        except OSError:
            pass


def run(ctx, props) -> dict:
    """The job: build the workbook, save it, point the bell notification at the download."""
    from apps.jobs.models import BackgroundJob
    from apps.planning.budget.loading import build_template
    from apps.planning.budget.models import BudgetLine
    from apps.planning.budget.views import _rooms

    p = ctx.params
    G = BudgetLine.Granularity
    gran = G.DAY if p.get('granularity') == G.DAY else G.MONTH
    year, name = int(p['year']), p['filename']
    if not props:
        raise ValueError('None of the properties has a PMS resort code any more.')
    total = len(props) + 1
    ctx.progress(0, total, f'Reading segments and rooms of {len(props)} propert{"y" if len(props) == 1 else "ies"}', force=True)
    rooms = _rooms([x.resort for x in props])

    def progress(i, n):
        ctx.check_cancel()
        ctx.progress(i, total, f'{i} of {n} propert{"y" if n == 1 else "ies"} written')

    data = build_template(props, year, gran, rooms=rooms, progress=progress)
    ctx.progress(len(props), total, 'Saving the Excel file', force=True)
    cleanup()
    folder = export_dir() / str(ctx.job.pk)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(data)

    link = reverse(p['file_url_name'], args=[ctx.job.pk])
    ctx.job.link_url = link          # the bell notification (sent when the job ends) links to the download
    BackgroundJob.objects.filter(pk=ctx.job.pk).update(link_url=link)
    ctx.progress(total, total, 'Ready', force=True)
    return {'summary': f'{name} is ready: click to download (kept for {KEEP_HOURS} hours).',
            'filename': name, 'bytes': len(data)}
