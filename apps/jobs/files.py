"""
Files that background jobs leave for download: mapping exports (MEDIA_ROOT/exports/mappings/<job id>/) and budget /
forecast templates (MEDIA_ROOT/exports/templates/<job id>/). The notification sent when the job ends links to them.

How long they stay:
- **Marked as read** (the tick on a notification, or Mark all as read): deleted at once.
- **Open** on the notification: marks it read and downloads the file, which is deleted once it is sent.
- **At the latest after KEEP_HOURS**: `sweep()` removes older folders. It runs when a job runs, when notifications
  are listed or read, and in `run_jobs`, at most every SWEEP_MINUTES, so files go even if nobody exports again.

Uploaded files (mapping import, budget upload) are not here: their job deletes them as soon as it has read them.
"""

from __future__ import annotations

import logging
import shutil
import time
from pathlib import Path

from django.conf import settings
from django.core.cache import cache
from django.urls import Resolver404, resolve

log = logging.getLogger(__name__)

KEEP_HOURS = 24
SWEEP_MINUTES = 30
# The download URLs a job's notification links to (url name -> the job id is its `pk`).
FILE_URL_NAMES = {'jobs:file', 'budget:template-file', 'forecast:template-file'}


def exports_root() -> Path:
    return Path(settings.MEDIA_ROOT) / 'exports'


def _folders(job_id: int):
    """The job's folders under every exports/<kind>/ directory."""
    root = exports_root()
    if not root.is_dir():
        return
    for kind in root.iterdir():
        folder = kind / str(job_id)
        if kind.is_dir() and folder.is_dir():
            yield folder


def discard(job_ids) -> int:
    """Delete the files the given jobs left. Returns how many folders went."""
    n = 0
    for job_id in {int(j) for j in job_ids if j}:
        for folder in _folders(job_id):
            shutil.rmtree(folder, ignore_errors=True)
            n += 1
    return n


def job_id_for_link(link_url: str | None) -> int | None:
    """The job behind a notification that links to a job's download, else None."""
    if not link_url:
        return None
    try:
        match = resolve(link_url.split('?', 1)[0])
    except Resolver404:
        return None
    if match.view_name in FILE_URL_NAMES and match.kwargs.get('pk'):
        return int(match.kwargs['pk'])
    return None


def discard_for_notifications(notifications) -> int:
    """Notifications marked as read: delete the files they link to."""
    return discard(job_id_for_link(n.link_url) for n in notifications)


def notification_read(job_id: int, user) -> bool:
    """Whether the notification about this job's file is read (then the file goes once it is downloaded)."""
    from apps.notifications.inbox.models import Notification
    for n in Notification.objects.filter(recipient=user, read_at__isnull=False, link_url__contains=f'/{job_id}/'):
        if job_id_for_link(n.link_url) == job_id:
            return True
    return False


def sweep(force: bool = False) -> int:
    """Remove export folders older than KEEP_HOURS (at most every SWEEP_MINUTES unless forced)."""
    if not force and not cache.add('jobs:files:sweep', 1, SWEEP_MINUTES * 60):
        return 0
    root = exports_root()
    if not root.is_dir():
        return 0
    cutoff = time.time() - KEEP_HOURS * 3600
    n = 0
    for kind in root.iterdir():
        if not kind.is_dir():
            continue
        for folder in kind.iterdir():
            try:
                if folder.is_dir() and folder.stat().st_mtime < cutoff:
                    shutil.rmtree(folder, ignore_errors=True)
                    n += 1
            except OSError:
                pass
    if n:
        log.info('Removed %s job export folder(s) older than %s hours', n, KEEP_HOURS)
    return n


def serve_once(path: Path, filename: str, job_id: int, user):
    """The download response. If the job's notification is already read (Open marks it read before it comes here),
    the file is read into memory and its folder deleted, so it is gone once sent. Exports are a few MB at most."""
    from django.http import FileResponse, HttpResponse
    if not notification_read(job_id, user):
        return FileResponse(open(path, 'rb'), as_attachment=True, filename=filename)
    data = path.read_bytes()
    discard([job_id])
    response = HttpResponse(data, content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    from django.utils.http import content_disposition_header
    response['Content-Disposition'] = content_disposition_header(True, filename)
    return response
