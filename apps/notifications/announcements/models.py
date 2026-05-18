from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.core.common.models import ActivatableModel, AuditUserModel, TimeStampedModel
from apps.core.common.access import get_user_property_ids, user_group_name_set, user_is_admin


class AnnouncementQuerySet(models.QuerySet):
    def filter_active(self, now=None):
        now = now or timezone.now()
        return self.filter(is_active=True, is_published=True).filter(
            Q(starts_at__isnull=True) | Q(starts_at__lte=now),
            Q(ends_at__isnull=True) | Q(ends_at__gte=now),
        )


class Announcement(TimeStampedModel, ActivatableModel, AuditUserModel):
    class Level(models.TextChoices):
        INFO = 'info', 'Info'
        WARNING = 'warning', 'Warning'
        CRITICAL = 'critical', 'Critical'

    title = models.CharField(max_length=160)
    body = models.TextField()
    level = models.CharField(max_length=20, choices=Level.choices, default=Level.INFO)
    is_published = models.BooleanField(default=False)
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    target_roles = models.CharField(max_length=255, blank=True, help_text='Comma separated role names')
    properties = models.ManyToManyField('propertycore.Property', blank=True, related_name='announcements')

    objects = AnnouncementQuerySet.as_manager()

    class Meta:
        db_table = 'announcements'
        ordering = ['-created_at']

    def __str__(self):
        return self.title

    @property
    def target_role_list(self):
        return [role.strip() for role in self.target_roles.split(',') if role.strip()]

    def visible_property_ids(self) -> set[int]:
        prefetched = getattr(self, '_prefetched_objects_cache', {}).get('properties')
        if prefetched is not None:
            return {property_obj.id for property_obj in prefetched}
        return set(self.properties.values_list('id', flat=True))

    def is_visible_to_user(self, user, *, user_role_names=None, user_property_ids=None):
        if not getattr(user, 'is_authenticated', False):
            return False
        is_admin_user = user.is_superuser or user_is_admin(user)
        if self.target_role_list and not is_admin_user:
            user_role_names = user_role_names if user_role_names is not None else user_group_name_set(user)
            if not any(role_name in user_role_names for role_name in self.target_role_list):
                return False
        if is_admin_user:
            return True
        property_ids = self.visible_property_ids()
        if not property_ids:
            return True
        if user_property_ids is None:
            user_property_ids = set(get_user_property_ids(user))
        elif not isinstance(user_property_ids, set):
            user_property_ids = set(user_property_ids)
        if not user_property_ids:
            return False
        return bool(property_ids.intersection(user_property_ids))


class AnnouncementAcknowledgement(TimeStampedModel):
    announcement = models.ForeignKey(Announcement, on_delete=models.CASCADE, related_name='acknowledgements')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='announcement_acknowledgements')
    read_at = models.DateTimeField(null=True, blank=True)
    dismissed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'announcement_acknowledgements'
        unique_together = ('announcement', 'user')
