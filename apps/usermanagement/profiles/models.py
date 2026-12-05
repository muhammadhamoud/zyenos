from django.conf import settings
from django.db import models

from apps.core.common.models import TimeStampedModel


class Profile(TimeStampedModel):
    class ThemePreference(models.TextChoices):
        SYSTEM = 'system', 'System'
        LIGHT = 'light', 'Light'
        DARK = 'dark', 'Dark'

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='profile')
    avatar = models.ImageField(upload_to='avatars/', null=True, blank=True)
    timezone = models.CharField(max_length=80, default='Asia/Dubai')
    theme_preference = models.CharField(max_length=20, choices=ThemePreference.choices, default=ThemePreference.SYSTEM)
    locale = models.CharField(max_length=20, default='en')
    bio = models.TextField(blank=True)
    receive_email_notifications = models.BooleanField(default=True)
    receive_product_announcements = models.BooleanField(default=True)

    class Meta:
        db_table = 'profiles'

    def __str__(self):
        return f'Profile<{self.user.email}>'


class JobTitle(TimeStampedModel):
    """Predefined job titles for the job-title dropdowns (profile and user management)."""

    name = models.CharField(max_length=120, unique=True)
    department = models.CharField(max_length=80, blank=True, help_text='Groups the dropdown, e.g. Front Office.')
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = 'job_titles'
        ordering = ['department', 'sort_order', 'name']

    def __str__(self):
        return self.name
