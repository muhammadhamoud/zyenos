from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.usage.models import PageView, SignIn


class Command(BaseCommand):
    help = 'Delete page views and sign-ins older than USAGE_RETENTION_DAYS (or --days).'

    def add_arguments(self, parser):
        parser.add_argument('--days', type=int, default=None)

    def handle(self, *args, days=None, **options):
        days = days or settings.USAGE_RETENTION_DAYS
        cut = timezone.now() - timedelta(days=days)
        pv = PageView.objects.filter(created_at__lt=cut).delete()[0]
        si = SignIn.objects.filter(created_at__lt=cut).delete()[0]
        self.stdout.write(f'Older than {days} days: {pv} page views and {si} sign-ins deleted.')
