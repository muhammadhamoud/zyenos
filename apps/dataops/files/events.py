"""
Tell people when the loader has loaded what they asked for (bell notifications).

sync() looks at the loader's own records and:
- closes every open reload request whose day was loaded after the request was made (status done,
  resolved_by empty = done by the loader), which notifies the requester;
- marks every file sent from the portal as loaded once the loader loaded that exact file (same MD5;
  without access to etl.load_log: the day loaded after the upload) and notifies the person who sent it.

It is cheap and idempotent: the Data Management pages call it on every visit, and
`python manage.py dataops_sync` can run right after the scheduled loader.
"""

import logging

from django.db import transaction
from django.utils import timezone

from apps.dataops.files import monitor
from apps.dataops.files.inbox import day_url, resolve_request
from apps.dataops.files.models import FileUpload, ReloadRequest
from apps.notifications.inbox.models import Notification

log = logging.getLogger(__name__)


def _loads(keys, has_etl):
    """{(resort, date): [{'finished_at', 'file_name', 'file_md5'}]} successful loads of those days."""
    if not keys:
        return {}
    resorts = sorted({k[0] for k in keys})
    dates = sorted({k[1] for k in keys})
    if has_etl:
        rows = monitor._rows(
            "select upper(resort) as resort, business_date, file_name, file_md5, finished_at from etl.load_log "
            "where process = 'config' and status = 'SUCCESS' and upper(resort) = any(%s) and business_date = any(%s) "
            "and file_name not ilike 'ROI_SETUP_ONETIME%%'",
            [resorts, dates],
        )
    else:
        rows = monitor._rows(
            f'select upper(resort) as resort, business_date, source_file as file_name, null as file_md5, '
            f'greatest(created_at, coalesce(updated_at, created_at)) as finished_at '
            f'from {monitor._config_table("extract_runs")} where upper(resort) = any(%s) and business_date = any(%s)',
            [resorts, dates],
        )
    out = {}
    for r in rows:
        if r['finished_at']:
            out.setdefault((r['resort'], r['business_date']), []).append(r)
    return out


def sync() -> dict:
    """Close loaded reload requests and mark loaded uploads. Returns counts."""
    done = {'requests_closed': 0, 'uploads_loaded': 0}
    requests = list(ReloadRequest.objects.filter(status=ReloadRequest.Status.OPEN).select_related('property', 'requested_by'))
    uploads = list(FileUpload.objects.filter(loaded_at__isnull=True).select_related('property', 'uploaded_by'))
    if not requests and not uploads:
        return done
    has_etl = monitor.etl_readable()
    keys = {((o.property.resort or '').upper(), o.business_date) for o in requests + uploads}
    loads = _loads(keys, has_etl)

    for req in requests:
        later = [l for l in loads.get(((req.property.resort or '').upper(), req.business_date), [])
                 if l['finished_at'] > req.created_at]
        if later:
            first = min(later, key=lambda l: l['finished_at'])
            at = timezone.localtime(first['finished_at'])
            resolve_request(req, None, ReloadRequest.Status.DONE,
                            f'Loaded from {first["file_name"]} on {at:%d %b %H:%M}.')
            done['requests_closed'] += 1

    for up in uploads:
        candidates = loads.get(((up.property.resort or '').upper(), up.business_date), [])
        if has_etl:
            match = [l for l in candidates if l['file_md5'] == up.md5]
        else:
            match = [l for l in candidates if l['finished_at'] > up.created_at]
        if not match:
            continue
        loaded_at = min(l['finished_at'] for l in match)
        with transaction.atomic():
            updated = FileUpload.objects.filter(pk=up.pk, loaded_at__isnull=True).update(loaded_at=loaded_at)
            if updated and up.uploaded_by_id:
                Notification.objects.create(
                    recipient=up.uploaded_by, level=Notification.Level.SUCCESS,
                    link_url=day_url(up.property, up.business_date),
                    title=f'File loaded: {up.property.name} {up.business_date:%d %b}',
                    message=f'{up.file_name}, which you sent on {timezone.localtime(up.created_at):%d %b %H:%M}, '
                            f'was loaded on {timezone.localtime(loaded_at):%d %b %H:%M}.',
                )
        done['uploads_loaded'] += updated
    return done


def safe_sync():
    """sync() for page views: never breaks the page."""
    try:
        return sync()
    except Exception:  # noqa: BLE001 - a failed check must not stop the dashboard
        log.exception('dataops sync failed')
        return None
