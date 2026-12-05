"""
A filled template is loaded in the background (a BackgroundJob of kind `plan_upload`): the request only saves
the file under MEDIA_ROOT/uploads/plan/<random>/ and queues the job. The job checks and saves the rows (all or
none), deletes the file, and keeps the result in job.result['upload'], which the version page shows once.
"""

from __future__ import annotations

import shutil
import uuid
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.utils import timezone
from django.utils.text import get_valid_filename

KIND = 'plan_upload'
SHOW_MINUTES = 30


def upload_dir() -> Path:
    return Path(settings.MEDIA_ROOT) / 'uploads' / 'plan'


def save(upload) -> tuple[str, str]:
    """Keep the uploaded file until the job reads it. Returns (relative path, original name)."""
    name = (upload.name or 'file').rsplit('/', 1)[-1].rsplit('\\', 1)[-1]
    folder = upload_dir() / uuid.uuid4().hex
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (get_valid_filename(name) or 'file')
    with open(path, 'wb') as out:
        for chunk in upload.chunks():
            out.write(chunk)
    return str(path.relative_to(settings.MEDIA_ROOT)), name


def run(ctx, user) -> dict:
    from apps.planning.budget.loading import load_file
    from apps.planning.budget.models import BudgetLine, BudgetVersion

    p = ctx.params
    v = BudgetVersion.objects.get(pk=p['version_id'])
    path = Path(settings.MEDIA_ROOT) / p['path']
    name = p['filename']
    ctx.progress(0, 2, f'Reading {name}', force=True)
    try:
        with open(path, 'rb') as fh:
            res = load_file(v, File(fh, name=name), user)
    finally:
        shutil.rmtree(path.parent, ignore_errors=True)
    G = dict(BudgetLine.Granularity.choices)
    out = {'ok': res.ok, 'file': name, 'created': res.created, 'skipped': res.skipped,
           'properties': res.properties, 'errors': [[r, m] for r, m in res.errors][:500], 'error_count': len(res.errors),
           'granularity': {k: G[g] for k, g in res.granularity.items()}}
    ctx.job.result = {'upload': out}      # kept when the job fails below, for the version page
    if not res.ok:
        raise ValueError(f'{name} was not loaded into {v.name}: {len(res.errors)} problem(s) to fix. Nothing was saved.')
    ctx.progress(2, 2, 'Done', force=True)
    return {'upload': out, 'summary': f'{name}: {res.created:,} rows loaded into {v.name}.'}


def latest_result(user, version):
    """The result of the user's last file load into this version, once (then it is marked shown)."""
    from apps.jobs.models import BackgroundJob
    job = (BackgroundJob.objects.filter(kind=KIND, created_by=user, params__version_id=version.pk,
                                        status__in=['done', 'failed'], finished_at__gte=timezone.now() - timedelta(minutes=SHOW_MINUTES))
           .order_by('-finished_at').first())
    res = (job.result or {}) if job else {}
    if not res.get('upload') or res.get('shown'):
        return None
    BackgroundJob.objects.filter(pk=job.pk).update(result={**res, 'shown': True})
    return res['upload']


def running(version, kinds=(KIND, 'plan_publish')) -> dict:
    """{kind: job} of this version's jobs still queued or running."""
    from apps.jobs.models import BackgroundJob
    out = {}
    for j in BackgroundJob.objects.filter(kind__in=kinds, params__version_id=version.pk, status__in=BackgroundJob.ACTIVE).order_by('created_at'):
        out.setdefault(j.kind, j)
    return out
