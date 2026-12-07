"""
Background jobs: queue a long task, run it outside the web request, report progress, notify when done.

    job, created = submit('opera_sync', params, user=request.user, title='Sync codes', dedupe_key='...')

How jobs run (settings.JOBS_MODE):
  thread  (default)  the web server runs them in up to JOBS_THREADS background threads. Nothing extra to
                     start; a job that is running when the server restarts is marked failed ("interrupted").
  worker             a separate process runs them: `python manage.py run_jobs` (keep it running, e.g. as a
                     Windows service or scheduled task). Web requests only queue.
Both claim jobs with SELECT ... FOR UPDATE SKIP LOCKED, so a job never runs twice even if both are active.

A job function receives a JobContext: ctx.params, ctx.progress(done, total, message), ctx.cancelled().
Whatever it returns (a dict) is stored in job.result; its `summary` key becomes the message and the
notification text. An exception fails the job and is reported the same way.
"""

from __future__ import annotations

import logging
import threading
import traceback
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Callable

from django.conf import settings
from django.db import close_old_connections, connection, transaction
from django.utils import timezone

from .models import BackgroundJob

log = logging.getLogger(__name__)
S = BackgroundJob.Status


@dataclass
class JobKind:
    key: str
    func: Callable
    label: str


REGISTRY: dict[str, JobKind] = {}


def job_kind(key: str, label: str):
    """Decorator: register a job function under `key`."""
    def wrap(func):
        REGISTRY[key] = JobKind(key, func, label)
        return func
    return wrap


def mode() -> str:
    return getattr(settings, 'JOBS_MODE', 'thread')


# ---------------------------------------------------------------- submit

def submit(kind: str, params: dict, *, user=None, title: str = '', dedupe_key: str = '', link_url: str = ''):
    """Queue a job. Returns (job, created). With a dedupe_key, an active job of the same kind and key is
    returned instead of a second one (double clicks, two tabs)."""
    if kind not in REGISTRY:
        raise KeyError(f'Unknown job kind {kind!r}')
    mark_stale()
    if dedupe_key:
        existing = BackgroundJob.objects.filter(kind=kind, dedupe_key=dedupe_key, status__in=BackgroundJob.ACTIVE).first()
        if existing:
            return existing, False
    job = BackgroundJob.objects.create(
        kind=kind, title=title or REGISTRY[kind].label, params=params, dedupe_key=dedupe_key, link_url=link_url,
        created_by=user if getattr(user, 'pk', None) else None,
    )
    if mode() == 'thread':
        transaction.on_commit(start_threads)
    return job, True


# ---------------------------------------------------------------- run

class JobCancelled(Exception):
    pass


@dataclass
class JobContext:
    job: BackgroundJob
    _last_write: float = 0.0
    log_lines: list = field(default_factory=list)

    @property
    def params(self) -> dict:
        return self.job.params or {}

    def progress(self, done: int, total: int | None = None, message: str = '', force: bool = False):
        """Record progress (written at most once a second unless forced)."""
        import time
        self.job.progress_done = done
        if total is not None:
            self.job.progress_total = total
        if message:
            self.job.message = message[:2000]
        now = time.monotonic()
        if force or now - self._last_write >= 1:
            self._last_write = now
            BackgroundJob.objects.filter(pk=self.job.pk).update(
                progress_done=self.job.progress_done, progress_total=self.job.progress_total,
                message=self.job.message, heartbeat_at=timezone.now(),
            )

    def cancelled(self) -> bool:
        return BackgroundJob.objects.filter(pk=self.job.pk, cancel_requested=True).exists()

    def check_cancel(self):
        if self.cancelled():
            raise JobCancelled()


def claim(job_id: int | None = None) -> BackgroundJob | None:
    """Take the oldest queued job (or one given job) and mark it running. Safe across threads and processes."""
    with transaction.atomic():
        qs = BackgroundJob.objects.select_for_update(skip_locked=True).filter(status=S.QUEUED)
        if job_id:
            qs = qs.filter(pk=job_id)
        job = qs.order_by('created_at').first()
        if job is None:
            return None
        now = timezone.now()
        job.status, job.started_at, job.heartbeat_at = S.RUNNING, now, now
        job.save(update_fields=['status', 'started_at', 'heartbeat_at'])
    return job


def run(job: BackgroundJob) -> BackgroundJob:
    """Run a claimed job to the end and notify whoever started it."""
    ctx = JobContext(job)
    kind = REGISTRY.get(job.kind)
    try:
        if kind is None:
            raise KeyError(f'Unknown job kind {job.kind!r}')
        result = kind.func(ctx) or {}
        job.status = S.DONE
        job.result = result
        job.message = (result.get('summary') or job.message or 'Done.')[:2000]
    except JobCancelled:
        job.status = S.CANCELLED
        job.message = f'Cancelled after {job.progress_done} of {job.progress_total}.'
    except Exception as exc:  # the job fails, the runner goes on
        log.exception('Background job %s failed', job.pk)
        job.status = S.FAILED
        job.message = f'{exc.__class__.__name__}: {exc}'[:2000]
        job.result = {**(job.result or {}), 'traceback': traceback.format_exc()[-4000:]}
    job.finished_at = timezone.now()
    job.save(update_fields=['status', 'result', 'message', 'finished_at', 'progress_done', 'progress_total'])
    notify(job)
    return job


def run_pending(limit: int | None = None) -> int:
    """Claim and run queued jobs until none is left (or `limit` ran). Returns how many ran."""
    from apps.jobs import files
    files.sweep()                      # job files older than 24 hours (at most every 30 minutes)
    n = 0
    while limit is None or n < limit:
        job = claim()
        if job is None:
            break
        run(job)
        n += 1
    return n


# ---------------------------------------------------------------- threads (JOBS_MODE=thread)

_lock = threading.Lock()
_threads: list[threading.Thread] = []


def _thread_main():
    try:
        run_pending()
    finally:
        close_old_connections()
        connection.close()


def start_threads():
    """Start a runner thread if fewer than JOBS_THREADS are alive. Each runs queued jobs until none is left."""
    limit = max(1, int(getattr(settings, 'JOBS_THREADS', 2)))
    with _lock:
        _threads[:] = [t for t in _threads if t.is_alive()]
        if len(_threads) >= limit:
            return
        t = threading.Thread(target=_thread_main, name='background-jobs', daemon=True)
        _threads.append(t)
        t.start()


# ---------------------------------------------------------------- housekeeping

def mark_stale() -> int:
    """Running jobs with no sign of life for JOBS_STALE_MINUTES: the process running them stopped."""
    minutes = int(getattr(settings, 'JOBS_STALE_MINUTES', 15))
    cutoff = timezone.now() - timedelta(minutes=minutes)
    stale = list(BackgroundJob.objects.filter(status=S.RUNNING, heartbeat_at__lt=cutoff))
    for job in stale:
        job.status = S.FAILED
        job.finished_at = timezone.now()
        job.message = (f'Interrupted after {job.progress_done} of {job.progress_total} (the server stopped). '
                       'Start it again; finished parts are kept.')
        job.save(update_fields=['status', 'finished_at', 'message'])
        notify(job)
    return len(stale)


def notify(job: BackgroundJob):
    if not job.created_by_id:
        return
    from apps.notifications.inbox.models import Notification
    L = Notification.Level
    level, verb = {
        S.DONE: (L.SUCCESS, 'finished'), S.FAILED: (L.ERROR, 'failed'), S.CANCELLED: (L.WARNING, 'was cancelled'),
    }.get(job.status, (L.INFO, job.status))
    link = job.link_url or f'/jobs/{job.pk}/'
    try:
        Notification.objects.create(recipient_id=job.created_by_id, level=level, link_url=link[:255],
                                    title=f'{job.title} {verb}'[:140], message=job.message or '')
    except Exception:  # a notification must never fail the job
        log.exception('Could not notify about job %s', job.pk)
