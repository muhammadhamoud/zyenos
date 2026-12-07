"""
Scheduling the billing run. Today: `python manage.py run_billing` once a day (Windows task or cron), or
*Run billing now* on Finance (a background job, apps/jobs). Later, with Celery (not installed yet), this module is
already the task: install celery, add `config/celery.py`, and schedule it with beat, e.g.

    CELERY_BEAT_SCHEDULE = {'daily-billing': {'task': 'apps.finance.tasks.run_daily_billing',
                                              'schedule': crontab(hour=6, minute=30)}}

The run is idempotent (engine.py), so a retry or a second worker never bills twice.
"""

from __future__ import annotations

try:   # Celery when it is installed, a plain function until then
    from celery import shared_task
except ImportError:   # pragma: no cover
    def shared_task(*dargs, **dkwargs):
        def wrap(fn):
            return fn
        return dargs[0] if dargs and callable(dargs[0]) else wrap


@shared_task(name='apps.finance.tasks.run_daily_billing')
def run_daily_billing(day: str | None = None, dry_run: bool = False) -> dict:
    from datetime import date

    from .engine import run_billing
    return run_billing(date.fromisoformat(day) if day else None, dry_run=dry_run).as_dict()
