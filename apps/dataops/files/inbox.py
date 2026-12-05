"""
Files and reload requests sent from the portal.

- save_upload(): an Owner/Admin sends a property's ROI_DAILY file. It is written into the loader inbox
  (ROI_LANDING_DIR/<YYYYMMDD>/) through a .part file, like the loader's own SFTP download, so the next
  scheduled load (`process_xml.py --sftp`, which also loads inbox files) picks it up. A file older
  than the loader's automatic window also opens a reload request for the site team.
- request_reload() / resolve_request(): the request goes to the site team as a notification and
  stays in the queue until they mark it done or declined; the requester is told the outcome.
"""

import datetime as dt
import hashlib
import os

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from apps.dataops.files.models import FileUpload, ReloadRequest
from apps.dataops.files.monitor import FILE_RE
from apps.notifications.inbox.models import Notification


def day_url(prop, business_date) -> str:
    return reverse('dataops:day', args=[prop.pk, business_date.isoformat()])


def expected_name(prop, business_date) -> str:
    return f'ROI_DAILY_{prop.resort.upper()}_{business_date:%Y%m%d}.XML'


def save_upload(prop, uploaded_file, user, note='') -> FileUpload:
    m = FILE_RE.match(os.path.basename(uploaded_file.name or ''))
    if not m:
        raise ValidationError('The file name must be ROI_DAILY_<RESORT>_<YYYYMMDD>.XML, as the PMS names it.')
    if m['resort'].upper() != (prop.resort or '').upper():
        raise ValidationError(f'This file is for resort {m["resort"].upper()}, not {prop.resort} ({prop.name}).')
    try:
        business_date = dt.datetime.strptime(m['date'], '%Y%m%d').date()
    except ValueError as exc:
        raise ValidationError('The date in the file name is not a valid date.') from exc
    if business_date >= timezone.localdate():
        raise ValidationError('The file is for today or a future day: the PMS sends a day the morning after.')
    if uploaded_file.size > settings.ROI_UPLOAD_MAX_MB * 1024 * 1024:
        raise ValidationError(f'The file is larger than {settings.ROI_UPLOAD_MAX_MB} MB.')

    name = expected_name(prop, business_date)
    folder = os.path.join(settings.ROI_LANDING_DIR, f'{business_date:%Y%m%d}')
    target = os.path.join(folder, name)
    if os.path.exists(target):
        raise ValidationError('A file for this day was already received. If its data is wrong or missing, '
                              'request a reload instead.')
    os.makedirs(folder, exist_ok=True)
    part, md5, first = target + '.part', hashlib.md5(), b''
    try:
        with open(part, 'wb') as out:
            for chunk in uploaded_file.chunks():
                if len(first) < 64:
                    first += chunk[:64]
                md5.update(chunk)
                out.write(chunk)
        if not first.lstrip(b'\xef\xbb\xbf \r\n\t').startswith(b'<'):
            raise ValidationError('This is not an XML file.')
        os.replace(part, target)
    finally:
        if os.path.exists(part):
            os.remove(part)

    upload = FileUpload.objects.create(
        property=prop, business_date=business_date, file_name=name, size_bytes=uploaded_file.size,
        md5=md5.hexdigest(), stored_path=target, uploaded_by=user, note=note[:255],
    )
    if business_date < timezone.localdate() - dt.timedelta(days=settings.ROI_LOADER_DAYS_BACK):
        request_reload(prop, business_date, user, f'File uploaded on {timezone.localdate():%d %b}; it is older than '
                                                  f'the {settings.ROI_LOADER_DAYS_BACK}-day automatic window. {note}'.strip())
    return upload


def visible_requests(user):
    """Reload requests the user may see: the site team sees all, others those of their properties."""
    from apps.core.common.access import get_accessible_properties, user_is_site_owner
    qs = ReloadRequest.objects.select_related('property', 'requested_by', 'resolved_by')
    if not user_is_site_owner(user):
        qs = qs.filter(property__in=get_accessible_properties(user))
    return qs


def site_team():
    return get_user_model().objects.filter(is_superuser=True, is_active=True)


@transaction.atomic
def request_reload(prop, business_date, user, message='') -> ReloadRequest:
    existing = ReloadRequest.objects.filter(property=prop, business_date=business_date, status=ReloadRequest.Status.OPEN).first()
    if existing:
        return existing
    req = ReloadRequest.objects.create(property=prop, business_date=business_date, message=message, requested_by=user)
    who = user.get_full_name() or user.email if user else 'A user'
    Notification.objects.bulk_create([
        Notification(recipient=member, level=Notification.Level.WARNING, link_url=day_url(prop, business_date),
                     title=f'Reload requested: {prop.name} {business_date:%d %b}',
                     message=f'{who} asks to load {prop.name} ({prop.resort}) for {business_date:%d %b %Y}. {message}'.strip())
        for member in site_team() if member != user
    ])
    return req


@transaction.atomic
def resolve_request(req: ReloadRequest, user, status, note='') -> ReloadRequest:
    req.status, req.resolved_by, req.resolved_at, req.resolution_note = status, user, timezone.now(), note[:255]
    req.save(update_fields=['status', 'resolved_by', 'resolved_at', 'resolution_note', 'updated_at'])
    if req.requested_by and req.requested_by != user:
        done = status == ReloadRequest.Status.DONE
        Notification.objects.create(
            recipient=req.requested_by, level=Notification.Level.SUCCESS if done else Notification.Level.INFO,
            link_url=day_url(req.property, req.business_date),
            title=f'Reload {"done" if done else "declined"}: {req.property.name} {req.business_date:%d %b}',
            message=note or ('The site team loaded the day.' if done else 'The site team declined the request.'),
        )
    return req
