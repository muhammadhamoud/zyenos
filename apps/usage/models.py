from django.conf import settings
from django.db import models


class PageView(models.Model):
    """One page a signed-in user opened: a full HTML page, not a file, an API call or a background request.

    Written by apps.usage.middleware.PageViewMiddleware; kept USAGE_RETENTION_DAYS (manage.py prune_usage)."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='page_views')
    path = models.CharField(max_length=300)
    view_name = models.CharField(max_length=120, blank=True, help_text='Django view, e.g. help:home')
    duration_ms = models.PositiveIntegerField(default=0, help_text='Time the server took to build the page')
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = 'usage_page_views'
        ordering = ['-created_at']
        indexes = [models.Index(fields=['user', 'created_at'], name='usage_pv_user_time')]

    def __str__(self):
        return f'{self.user_id} {self.path}'


class SignIn(models.Model):
    """A sign-in, successful or not. A failed attempt keeps the name typed and, for a known account, the user."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True, related_name='sign_ins')
    username = models.CharField(max_length=254, blank=True, help_text='As typed on the sign-in page')
    success = models.BooleanField(default=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = 'usage_sign_ins'
        ordering = ['-created_at']
        indexes = [models.Index(fields=['user', 'created_at'], name='usage_si_user_time')]

    def __str__(self):
        return f'{self.username} {"ok" if self.success else "failed"}'
