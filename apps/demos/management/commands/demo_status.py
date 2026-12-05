"""What demo data exists, and the last demo runs."""

from django.core.management.base import BaseCommand

from apps.demos.models import DemoRun
from apps.demos.services.purge import demo_inventory
from apps.demos.services.seed import dashboard, relation_ready


class Command(BaseCommand):
    help = 'Show the demo data there is and the last seed, benchmark and purge runs.'

    def handle(self, *args, **o):
        inv = demo_inventory()
        self.stdout.write(f'Demo organizations {inv["organizations"].count()}, properties {inv["properties"].count()}, '
                          f'users {inv["users"].count()}.')
        feed = relation_ready(dashboard('demo_daily'))
        self.stdout.write('Dashboard demo feed: ' + ('installed.' if feed else 'not installed (apps/demos/sql/demo_feed.sql, as postgres).'))
        for run in DemoRun.objects.all()[:10]:
            self.stdout.write(f'  {run.started_at:%Y-%m-%d %H:%M}  {run.kind:9} {run.status:7} {run.seconds or "":>8} s  {run.message}')
