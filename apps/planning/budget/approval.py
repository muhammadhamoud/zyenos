"""
Asking for a budget's approval, with bell notifications.

- submit: a draft with figures is sent for approval. Every approver is notified (bell, with a link to the
  version page's approval panel): the active Owners and Admins who have access to at least one property
  the version covers (property, cluster or organization; a portfolio is a view over properties, so its
  properties' approvers are notified). Nobody? the site owner (superuser) is notified instead.
- withdraw: the submitter (or anyone who may edit budgets) takes the request back.
- send back: an approver returns it to the submitter with a note.
- approved (from services.approve): the submitter is told.
When a request ends (approved, sent back, withdrawn) the approvers' unread notifications for it are
marked read, so the bell only shows requests still waiting.
"""

from __future__ import annotations

from django.contrib.auth import get_user_model
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from apps.notifications.inbox.models import Notification
from apps.planning.budget.plan import plan_of
from apps.usermanagement.roles.services import PROPERTY_ADMIN_ROLES


class ApprovalError(Exception):
    """A refused request; the message is shown to the user."""


def link(version) -> str:
    return reverse(plan_of(version).u['version'], kwargs={'pk': version.pk}) + '?review=1#approval'


def _name(user) -> str:
    return (user.get_full_name() or user.email) if user else 'Someone'


def approvers(version, exclude=None) -> list:
    """Active Owners and Admins with access to a property of the version; else the site owner(s)."""
    User = get_user_model()
    covered = version.covered_properties().values('pk')
    qs = (User.objects.filter(is_active=True, groups__name__in=PROPERTY_ADMIN_ROLES,
                              property_assignments__property__in=covered, property_assignments__is_active=True)
          .distinct().order_by('email'))
    people = list(qs)
    if not people:
        people = list(User.objects.filter(is_active=True, is_superuser=True).order_by('email'))
    return [u for u in people if not exclude or u.pk != exclude.pk]


def _close(version):
    Notification.objects.filter(link_url=link(version), read_at__isnull=True).update(read_at=timezone.now())


def _summary(version) -> str:
    from django.db.models import Count
    a = version.lines.aggregate(props=Count('property', distinct=True))
    return f'{a["props"] or 0} propert{"y" if a["props"] == 1 else "ies"}'


@transaction.atomic
def submit(version, user, note='') -> list:
    """Ask for approval. Returns the users notified."""
    if version.status != version.Status.DRAFT:
        raise ApprovalError('Only a draft can be sent for approval.')
    if version.awaiting_approval:
        raise ApprovalError(f'Already waiting for approval since {timezone.localtime(version.submitted_at):%d %b %H:%M}.')
    if not version.lines.exists():
        raise ApprovalError('This version has no figures yet.')
    people = approvers(version, exclude=user)
    if not people:
        raise ApprovalError('Nobody can approve this version: there is no Owner or Admin for its properties.')
    version.submitted_at, version.submitted_by, version.submit_note = timezone.now(), user, (note or '').strip()[:500]
    version.review_note, version.reviewed_by = '', None
    version.save(update_fields=['submitted_at', 'submitted_by', 'submit_note', 'review_note', 'reviewed_by', 'updated_at'])
    _close(version)                     # an earlier request for the same version, if any
    msg = (f'{_name(user)} asks you to approve the {version.year} {plan_of(version).noun} "{version.name}" for {version.scope_label} '
           f'({_summary(version)}).') + (f' Note: {version.submit_note}' if version.submit_note else '')
    Notification.objects.bulk_create([
        Notification(recipient=u, level=Notification.Level.WARNING, link_url=link(version),
                     title=f'{plan_of(version).Label} to approve: {version.name} ({version.year})'[:140], message=msg)
        for u in people])
    return people


@transaction.atomic
def withdraw(version, user):
    if not version.awaiting_approval:
        raise ApprovalError('This version is not waiting for approval.')
    version.submitted_at, version.submitted_by, version.submit_note = None, None, ''
    version.save(update_fields=['submitted_at', 'submitted_by', 'submit_note', 'updated_at'])
    _close(version)


@transaction.atomic
def send_back(version, user, note):
    if not version.awaiting_approval:
        raise ApprovalError('This version is not waiting for approval.')
    note = (note or '').strip()
    if not note:
        raise ApprovalError('Say what should change before sending it back.')
    submitter = version.submitted_by
    version.submitted_at, version.submitted_by, version.submit_note = None, None, ''
    version.review_note, version.reviewed_by = note[:500], user
    version.save(update_fields=['submitted_at', 'submitted_by', 'submit_note', 'review_note', 'reviewed_by', 'updated_at'])
    _close(version)
    if submitter and submitter != user:
        Notification.objects.create(
            recipient=submitter, level=Notification.Level.INFO,
            link_url=reverse(plan_of(version).u['version'], kwargs={'pk': version.pk}) + '#approval',
            title=f'{plan_of(version).Label} sent back: {version.name} ({version.year})'[:140],
            message=f'{_name(user)} sent "{version.name}" back for changes: {note}'[:2000])


def approved(version, user, submitter):
    """Called by services.approve: tell the submitter, clear the waiting notifications."""
    _close(version)
    if submitter and submitter != user:
        Notification.objects.create(
            recipient=submitter, level=Notification.Level.SUCCESS,
            link_url=reverse(plan_of(version).u['version'], kwargs={'pk': version.pk}),
            title=f'{plan_of(version).Label} approved: {version.name} ({version.year})'[:140],
            message=f'{_name(user)} approved the {version.year} {plan_of(version).noun} "{version.name}" for {version.scope_label}.')
