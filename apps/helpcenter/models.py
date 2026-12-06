"""
Help center: help content (guides, material guides, presentations, video tutorials, FAQs, release notes),
support tickets with a conversation, and the live-chat waiting list.

Files (article attachments, ticket attachments) are kept in a private folder (settings.PRIVATE_MEDIA_ROOT),
never under /media/: they are only served by views that check who is asking (views.ArticleFileView,
views.TicketFileView).
"""

import builtins

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.deconstruct import deconstructible

from apps.core.common.models import TimeStampedModel


@deconstructible
class PrivateStorage(FileSystemStorage):
    """Files outside MEDIA_ROOT, with no public URL."""

    def __init__(self, **kwargs):
        kwargs.setdefault('location', None)
        super().__init__(**kwargs)

    @property
    def base_location(self):
        return self._value_or_setting(self._location, settings.PRIVATE_MEDIA_ROOT)

    def url(self, name):
        raise ValueError('Private files have no public URL; serve them through a view.')


private_storage = PrivateStorage()


class HelpCategory(TimeStampedModel):
    name = models.CharField(max_length=80)
    slug = models.SlugField(max_length=90, unique=True)
    description = models.CharField(max_length=255, blank=True)
    icon = models.CharField(max_length=40, default='fa-book', help_text='Font Awesome icon, e.g. fa-chart-line')
    color = models.CharField(max_length=20, default='teal', help_text='Colour: teal, sky, amber, violet, rose, emerald or cyan')
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = 'help_categories'
        ordering = ['sort_order', 'name']
        verbose_name_plural = 'help categories'

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return f"{reverse('help:articles')}?category={self.slug}"


class HelpArticle(TimeStampedModel):
    class Kind(models.TextChoices):
        GUIDE = 'guide', 'Guide'
        TUTORIAL = 'tutorial', 'Video tutorial'
        MATERIAL = 'material', 'Material guide'
        PRESENTATION = 'presentation', 'Presentation'
        FAQ = 'faq', 'FAQ'
        RELEASE = 'release', 'Release notes'

    category = models.ForeignKey(HelpCategory, on_delete=models.SET_NULL, null=True, blank=True, related_name='articles')
    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.GUIDE)
    title = models.CharField(max_length=160)
    slug = models.SlugField(max_length=180, unique=True)
    summary = models.CharField(max_length=300, blank=True)
    body = models.TextField(blank=True, help_text='Markdown: # headings, **bold**, *italic*, `code`, lists, > notes, [links](https://…), ``` code blocks.')
    video_url = models.URLField(blank=True, help_text='YouTube link (watch, youtu.be, shorts or embed).')
    embed_url = models.URLField(blank=True, help_text='Presentation link to show in the page: Google Slides, OneDrive / SharePoint, Canva (published / embed link).')
    attachment = models.FileField(upload_to='help/articles/%Y/%m/', storage=private_storage, blank=True)
    attachment_name = models.CharField(max_length=200, blank=True)
    duration = models.CharField(max_length=20, blank=True, help_text='e.g. "6 min"')
    tags = models.CharField(max_length=255, blank=True, help_text='Comma separated, used by the search.')
    audience_roles = models.CharField(max_length=255, blank=True, help_text='Comma separated role names; empty = everyone.')
    is_featured = models.BooleanField(default=False)
    is_published = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)
    views = models.PositiveIntegerField(default=0)
    published_at = models.DateTimeField(default=timezone.now)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')

    class Meta:
        db_table = 'help_articles'
        ordering = ['sort_order', '-published_at']
        indexes = [models.Index(fields=['kind', 'is_published'], name='help_article_kind_pub')]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse('help:article', kwargs={'slug': self.slug})


class ArticleFeedback(TimeStampedModel):
    article = models.ForeignKey(HelpArticle, on_delete=models.CASCADE, related_name='feedback')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='+')
    helpful = models.BooleanField()
    comment = models.CharField(max_length=500, blank=True)

    class Meta:
        db_table = 'help_article_feedback'
        constraints = [models.UniqueConstraint(fields=['article', 'user'], name='help_feedback_once')]


class SupportTicket(TimeStampedModel):
    class Category(models.TextChoices):
        QUESTION = 'question', 'Question / how do I…'
        PROBLEM = 'problem', 'Something is not working'
        DATA = 'data', 'Data issue (missing or wrong figures)'
        ACCESS = 'access', 'Access and accounts'
        REPORT = 'report', 'Reports and Power BI'
        FEATURE = 'feature', 'Feature request'
        OTHER = 'other', 'Other'

    class Priority(models.TextChoices):
        LOW = 'low', 'Low'
        NORMAL = 'normal', 'Normal'
        HIGH = 'high', 'High'
        URGENT = 'urgent', 'Urgent: work is blocked'

    class Status(models.TextChoices):
        OPEN = 'open', 'Open'
        IN_PROGRESS = 'in_progress', 'In progress'
        WAITING = 'waiting', 'Waiting for you'
        RESOLVED = 'resolved', 'Resolved'
        CLOSED = 'closed', 'Closed'

    ACTIVE = (Status.OPEN, Status.IN_PROGRESS, Status.WAITING)

    subject = models.CharField(max_length=160)
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.QUESTION)
    priority = models.CharField(max_length=10, choices=Priority.choices, default=Priority.NORMAL)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    requester = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='support_tickets')
    organization = models.ForeignKey('propertycore.Organization', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    property = models.ForeignKey('propertycore.Property', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    assignee = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='assigned_tickets')
    page_url = models.CharField(max_length=300, blank=True, help_text='The portal page the request is about.')
    last_activity_at = models.DateTimeField(default=timezone.now)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'help_tickets'
        ordering = ['-last_activity_at']
        indexes = [models.Index(fields=['status', 'last_activity_at'], name='help_ticket_status')]

    def __str__(self):
        return f'{self.number} {self.subject}'

    @builtins.property   # the field "property" hides the built-in name in this class
    def number(self) -> str:
        return f'HC-{self.pk:05d}' if self.pk else 'HC-new'

    @builtins.property   # the field "property" hides the built-in name in this class
    def is_active(self) -> bool:
        return self.status in self.ACTIVE

    def get_absolute_url(self):
        return reverse('help:ticket', kwargs={'pk': self.pk})


class TicketMessage(TimeStampedModel):
    ticket = models.ForeignKey(SupportTicket, on_delete=models.CASCADE, related_name='messages')
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='+')
    body = models.TextField()
    is_internal = models.BooleanField(default=False, help_text='Note for the support team only.')
    is_event = models.BooleanField(default=False, help_text='A status or assignment change, written by the portal.')
    attachment = models.FileField(upload_to='help/tickets/%Y/%m/', storage=private_storage, blank=True)
    attachment_name = models.CharField(max_length=200, blank=True)

    class Meta:
        db_table = 'help_ticket_messages'
        ordering = ['created_at', 'pk']


class ChatWaitlist(TimeStampedModel):
    """Users who asked to be told when live chat with support opens."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='+')

    class Meta:
        db_table = 'help_chat_waitlist'
