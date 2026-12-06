"""
Help center rules: who sees which article and ticket, video and presentation links, uploads, notifications.

Who:
* Help content: every signed-in user reads published articles (limited by `audience_roles` when set);
  the site owner writes, publishes and deletes them (`can_manage_content`).
* Tickets: a user sees the tickets they opened; an Owner or Admin also sees the tickets of their
  organizations; the support team (the site owner) sees and answers all, assigns them, changes the status
  and writes internal notes, which requesters never see.
"""

from __future__ import annotations

import mimetypes
import os
import re
from urllib.parse import parse_qs, urlparse

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from apps.core.common.access import get_accessible_properties, role_list_q, user_is_admin, user_is_site_owner
from apps.helpcenter.models import ChatWaitlist, HelpArticle, SupportTicket, TicketMessage

# --------------------------------------------------------------------------- who
def can_manage_content(user) -> bool:
    return user_is_site_owner(user)


def is_support(user) -> bool:
    """The support team: the site owner accounts."""
    return user_is_site_owner(user)


def support_team():
    return get_user_model().objects.filter(is_superuser=True, is_active=True)


def visible_articles(user):
    qs = HelpArticle.objects.select_related('category')
    if can_manage_content(user):
        return qs
    return qs.filter(is_published=True, published_at__lte=timezone.now()).filter(
        Q(category__isnull=True) | Q(category__is_active=True)).filter(role_list_q('audience_roles', user))


def user_org_ids(user) -> set[int]:
    return set(get_accessible_properties(user).values_list('organization_id', flat=True))


def visible_tickets(user):
    qs = SupportTicket.objects.select_related('requester', 'assignee', 'property', 'organization')
    if is_support(user):
        return qs
    if user_is_admin(user):
        return qs.filter(Q(requester=user) | Q(organization_id__in=user_org_ids(user)))
    return qs.filter(requester=user)


def visible_messages(ticket, user):
    qs = ticket.messages.select_related('author')
    return qs if is_support(user) else qs.filter(is_internal=False)


# --------------------------------------------------------------------------- links
YOUTUBE_ID = re.compile(r'^[A-Za-z0-9_-]{11}$')
EMBED_HOSTS = ('docs.google.com', 'onedrive.live.com', '1drv.ms', 'view.officeapps.live.com', 'www.canva.com',
               'canva.com', 'sharepoint.com')


def youtube_id(url: str) -> str | None:
    """The video id of a YouTube link (watch?v=, youtu.be/, /embed/, /shorts/, /live/), else None."""
    if not url:
        return None
    try:
        u = urlparse(url.strip())
    except ValueError:
        return None
    host = (u.hostname or '').lower().removeprefix('www.').removeprefix('m.')
    vid = None
    if host == 'youtu.be':
        vid = u.path.strip('/').split('/')[0]
    elif host in ('youtube.com', 'youtube-nocookie.com', 'music.youtube.com'):
        if u.path == '/watch':
            vid = (parse_qs(u.query).get('v') or [''])[0]
        else:
            parts = u.path.strip('/').split('/')
            if len(parts) >= 2 and parts[0] in ('embed', 'shorts', 'live', 'v'):
                vid = parts[1]
    return vid if vid and YOUTUBE_ID.match(vid) else None


def youtube_embed(url: str) -> str | None:
    vid = youtube_id(url)
    return f'https://www.youtube-nocookie.com/embed/{vid}?rel=0&modestbranding=1' if vid else None


def youtube_thumb(url: str) -> str | None:
    vid = youtube_id(url)
    return f'https://i.ytimg.com/vi/{vid}/hqdefault.jpg' if vid else None


def embed_allowed(url: str) -> bool:
    """Presentation links shown inside the page: https on a known slides host only."""
    try:
        u = urlparse((url or '').strip())
    except ValueError:
        return False
    host = (u.hostname or '').lower()
    return u.scheme == 'https' and any(host == h or host.endswith('.' + h) for h in EMBED_HOSTS)


def presentation_embed(url: str) -> str | None:
    """The address to put in an iframe: Google Slides /edit or /pub links become /embed."""
    if not embed_allowed(url):
        return None
    u = urlparse(url.strip())
    if u.hostname == 'docs.google.com' and '/presentation/' in u.path:
        path = re.sub(r'/(edit|pub|preview|view)(/.*)?$', '', u.path.rstrip('/'))
        return f'https://docs.google.com{path}/embed?start=false&loop=false'
    if 'canva.com' in (u.hostname or '') and 'embed' not in (u.query or ''):
        return url.strip() + ('&' if u.query else '?') + 'embed'
    return url.strip()


# --------------------------------------------------------------------------- files
ALLOWED_EXT = {'.pdf', '.png', '.jpg', '.jpeg', '.gif', '.webp', '.txt', '.csv', '.xlsx', '.xls', '.docx', '.doc',
               '.pptx', '.ppt', '.zip', '.mp4'}
INLINE_EXT = {'.pdf', '.png', '.jpg', '.jpeg', '.gif', '.webp', '.txt', '.mp4'}


def check_upload(upload, max_mb: int | None = None):
    """Refuse files that are too large or of a type we do not serve."""
    if not upload:
        return
    max_mb = max_mb or settings.HELP_MAX_UPLOAD_MB
    ext = os.path.splitext(upload.name)[1].lower()
    if ext not in ALLOWED_EXT:
        raise ValidationError(f'{ext or "This"} files are not accepted. Use PDF, images, Office files, CSV, TXT, ZIP or MP4.')
    if upload.size > max_mb * 1024 * 1024:
        raise ValidationError(f'The file is larger than {max_mb} MB.')


def file_disposition(name: str) -> tuple[str, bool]:
    """(content type, show inline) for a stored file name."""
    ext = os.path.splitext(name)[1].lower()
    ctype = mimetypes.guess_type(name)[0] or 'application/octet-stream'
    return ctype, ext in INLINE_EXT


# --------------------------------------------------------------------------- tickets
def notify(users, *, title: str, message: str, link: str, level: str = 'info'):
    from apps.notifications.inbox.models import Notification
    Notification.objects.bulk_create([
        Notification(recipient=u, title=title[:140], message=message, link_url=link[:255], level=level)
        for u in {u.pk: u for u in users if u is not None and u.is_active}.values()
    ])


def add_message(ticket: SupportTicket, author, body: str, *, internal=False, event=False, upload=None) -> TicketMessage:
    msg = TicketMessage(ticket=ticket, author=author, body=body, is_internal=internal, is_event=event)
    if upload:
        msg.attachment = upload
        msg.attachment_name = os.path.basename(upload.name)[:200]
    msg.save()
    ticket.last_activity_at = timezone.now()
    ticket.save(update_fields=['last_activity_at', 'updated_at'])
    return msg


def after_create(ticket: SupportTicket):
    link = reverse('help:ticket', kwargs={'pk': ticket.pk})
    who = ticket.requester.get_full_name() or ticket.requester.email
    notify(support_team().exclude(pk=ticket.requester_id), title=f'New ticket {ticket.number}: {ticket.subject}',
           message=f'{who} · {ticket.get_category_display()} · {ticket.get_priority_display()}', link=link,
           level='warning' if ticket.priority in ('high', 'urgent') else 'info')


def after_reply(ticket: SupportTicket, author, internal: bool):
    """Tell the other side: support replied → requester; requester replied → assignee or the team."""
    link = reverse('help:ticket', kwargs={'pk': ticket.pk})
    if internal:
        return
    if is_support(author) and author.pk != ticket.requester_id:
        notify([ticket.requester], title=f'Support replied on {ticket.number}', message=ticket.subject, link=link, level='success')
    else:
        targets = [ticket.assignee] if ticket.assignee_id else list(support_team())
        notify([u for u in targets if u and u.pk != author.pk], title=f'Reply on {ticket.number}', message=ticket.subject, link=link)


def change_status(ticket: SupportTicket, user, status: str, quiet: bool = False) -> bool:
    if status not in SupportTicket.Status.values or status == ticket.status:
        return False
    old = ticket.get_status_display()
    ticket.status = status
    ticket.resolved_at = timezone.now() if status in ('resolved', 'closed') else None
    ticket.save(update_fields=['status', 'resolved_at', 'updated_at'])
    add_message(ticket, user, f'Status: {old} → {ticket.get_status_display()}', event=True)
    if not quiet and user.pk != ticket.requester_id:
        notify([ticket.requester], title=f'{ticket.number} is now {ticket.get_status_display().lower()}',
               message=ticket.subject, link=reverse('help:ticket', kwargs={'pk': ticket.pk}),
               level='success' if status == 'resolved' else 'info')
    return True


# ---------------------------------------------------------------------------------------------- ticket actions
# The rules of a ticket page, shared by the Django page (views.TicketView) and the Angular app's API, so both
# behave the same. Each returns an error message for the user, or '' when done.

def requester_may_set(status: str) -> bool:
    """A requester (not support) may only mark the ticket solved or reopen it."""
    return status in ('resolved', 'open')


def set_status(ticket: SupportTicket, user, status: str) -> str:
    if not is_support(user) and not requester_may_set(status):
        return 'Only the support team can set that status.'
    change_status(ticket, user, status)
    return ''


def assign_and_prioritise(ticket: SupportTicket, user, assignee_id, priority: str) -> str:
    """Support only. Writes one event line with what changed and tells a new assignee."""
    if not is_support(user):
        return 'Only the support team can assign tickets.'
    changes = []
    assignee = support_team().filter(pk=assignee_id or 0).first()
    if (assignee.pk if assignee else None) != ticket.assignee_id:
        ticket.assignee = assignee
        changes.append(f'Assigned to {assignee.get_full_name() or assignee.email}' if assignee else 'Unassigned')
    if priority in SupportTicket.Priority.values and priority != ticket.priority:
        ticket.priority = priority
        changes.append(f'Priority: {ticket.get_priority_display()}')
    if changes:
        ticket.save(update_fields=['assignee', 'priority', 'updated_at'])
        add_message(ticket, user, ' · '.join(changes), event=True)
        if assignee and assignee.pk != user.pk and 'Assigned' in changes[0]:
            notify([assignee], title=f'{ticket.number} assigned to you', message=ticket.subject, link=ticket.get_absolute_url())
    return ''


def reply(ticket: SupportTicket, user, body: str, *, internal: bool = False, upload=None) -> str:
    """A reply (or, for support, an internal note). Moves the status like a help desk: support answers → waiting
    for the requester; the requester answers a waiting or resolved ticket → open again."""
    support = is_support(user)
    if ticket.status == SupportTicket.Status.CLOSED and not support:
        return 'This ticket is closed: open a new one.'
    internal = bool(support and internal)
    add_message(ticket, user, body, internal=internal, upload=upload)
    if not internal:
        if support and user.pk != ticket.requester_id and ticket.status in ('open', 'in_progress'):
            change_status(ticket, user, 'waiting', quiet=True)
        elif not support and ticket.status in ('waiting', 'resolved'):
            change_status(ticket, user, 'open', quiet=True)
    after_reply(ticket, user, internal)
    return ''


def create_ticket(form, user) -> SupportTicket:
    """Save a valid TicketForm: the ticket, its first message, and the team's notice."""
    t = form.save(commit=False)
    t.requester = user
    t.organization_id = t.property.organization_id if t.property_id else next(iter(user_org_ids(user)), None)
    t.save()
    add_message(t, user, form.cleaned_data['body'], upload=form.cleaned_data.get('attachment'))
    after_create(t)
    return t


def toggle_chat_waitlist(user) -> bool:
    """On or off the live-chat waiting list. Returns True when the user is now on it."""
    row = ChatWaitlist.objects.filter(user=user).first()
    if row:
        row.delete()
        return False
    ChatWaitlist.objects.create(user=user)
    return True
