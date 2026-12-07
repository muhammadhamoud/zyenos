"""
Notifications and announcements for the Angular app (the Django pages notifications:list and announcements:list).
The same querysets and rules as those views; creating and editing stays on the Django pages (site owner only).

    GET  /api/app/notifications/?page=          the user's notifications (every one for the site owner)
    POST /api/app/notifications/<id>/read/      mark one read
    POST /api/app/notifications/read-all/       mark all read
    GET  /api/app/announcements/?page=          announcements the user can see
    POST /api/app/announcements/<id>/dismiss/   dismiss one for this user
Each change answers with the new header counts, so the badges update without reloading anything.
"""

from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import timezone
from rest_framework.response import Response

from apps.api.app import navigation
from apps.api.app.paging import page_of
from apps.api.app.views import AppAPIView, _counts
from apps.core.common.access import user_is_site_owner


class NotificationsView(AppAPIView):
    def get(self, request):
        from apps.jobs import files
        files.sweep()                  # job files older than 24 hours (at most every 30 minutes)
        from apps.notifications.inbox.models import Notification
        manage = user_is_site_owner(request.user)
        qs = Notification.objects.select_related('recipient').order_by('-created_at')
        if not manage:
            qs = qs.filter(recipient=request.user)
        rows, page = page_of(qs, request, 25)
        return Response({
            'can_manage': manage,
            'page': page,
            'create_url': reverse('notifications:create') if manage else None,
            'items': [{
                'id': n.pk, 'title': n.title, 'message': n.message, 'level': n.level, 'is_read': bool(n.read_at),
                'created_at': n.created_at, 'mine': n.recipient_id == request.user.pk,
                'recipient': n.recipient.email if manage else None,
                # Opening marks it read and goes to its page (Django notifications:open), or its Angular page.
                'open': ({**navigation.link_for_url(n.link_url), 'open_url': reverse('notifications:open', args=[n.pk])}
                         if n.link_url else None),
                'edit_url': reverse('notifications:update', args=[n.pk]) if manage else None,
            } for n in rows],
        })


class NotificationReadView(AppAPIView):
    def post(self, request, pk):
        from apps.notifications.inbox.models import Notification
        n = get_object_or_404(Notification, recipient=request.user, pk=pk)
        if not n.read_at:
            n.read_at = timezone.now()
            n.save(update_fields=['read_at'])
        from apps.jobs import files
        files.discard_for_notifications([n])          # an export or template it links to is no longer needed
        return Response({'counts': _counts(request.user)})


class NotificationReadAllView(AppAPIView):
    def post(self, request):
        from apps.notifications.inbox.models import Notification
        from apps.jobs import files
        unread = Notification.objects.filter(recipient=request.user, read_at__isnull=True)
        files.discard_for_notifications(unread.exclude(link_url='').only('link_url'))
        unread.update(read_at=timezone.now())
        return Response({'counts': _counts(request.user)})


class AnnouncementsView(AppAPIView):
    def get(self, request):
        from apps.notifications.announcements.models import Announcement, AnnouncementAcknowledgement
        manage = user_is_site_owner(request.user)
        qs = (Announcement.objects.select_related('created_by').prefetch_related('properties', 'organizations', 'clusters')
              .order_by('-created_at'))
        if not manage:
            qs = qs.visible_to(request.user)
        rows, page = page_of(qs, request, 20)
        dismissed = set(AnnouncementAcknowledgement.objects.filter(user=request.user, dismissed_at__isnull=False)
                        .values_list('announcement_id', flat=True))
        visible = set(Announcement.objects.visible_to(request.user).filter(pk__in=[a.pk for a in rows]).values_list('pk', flat=True))
        return Response({
            'can_manage': manage,
            'page': page,
            'create_url': reverse('announcements:create') if manage else None,
            'items': [{
                'id': a.pk, 'title': a.title, 'body': a.body, 'level': a.level, 'level_label': a.get_level_display(),
                'starts_at': a.starts_at, 'ends_at': a.ends_at, 'is_published': a.is_published,
                'dismissed': a.pk in dismissed, 'can_dismiss': a.pk in visible and a.pk not in dismissed,
                'audience': ({'label': a.get_audience_display(), 'names': a.audience_names,
                              'roles': a.target_role_list} if manage else None),
                'edit_url': reverse('announcements:update', args=[a.pk]) if manage else None,
            } for a in rows],
        })


class AnnouncementDismissView(AppAPIView):
    def post(self, request, pk):
        from apps.notifications.announcements.models import Announcement, AnnouncementAcknowledgement
        a = get_object_or_404(Announcement.objects.visible_to(request.user), pk=pk)
        ack, _ = AnnouncementAcknowledgement.objects.get_or_create(announcement=a, user=request.user)
        ack.dismissed_at = timezone.now()
        ack.save(update_fields=['dismissed_at'])
        return Response({'counts': _counts(request.user)})
