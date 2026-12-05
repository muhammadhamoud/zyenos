"""Remove every demo row (organizations ZDEMO-*, resorts ZD*, users @demo.invalid). Needs DEMOS_ALLOWED=True."""

from django.core.management.base import BaseCommand, CommandError

from apps.demos.services.purge import demo_inventory, purge_demo_data
from apps.demos.services.seed import DemoError, assert_allowed


class Command(BaseCommand):
    help = 'Remove all demo data made by demo_seed (without --yes: show what would be removed).'

    def add_arguments(self, parser):
        parser.add_argument('--yes', action='store_true', help='Do it (without: show what would be removed).')
        parser.add_argument('--batch', type=int, default=50, help='Properties per transaction.')

    def handle(self, *args, **o):
        try:
            assert_allowed()
        except DemoError as exc:
            raise CommandError(str(exc)) from exc
        inv = demo_inventory()
        self.stdout.write(f'Demo data: {inv["organizations"].count()} organizations, {inv["properties"].count()} properties, '
                          f'{inv["users"].count()} users.')
        if inv['foreign'].exists():
            names = ', '.join(inv['foreign'].values_list('resort', flat=True)[:10])
            self.stdout.write(self.style.WARNING(
                f'{inv["foreign"].count()} non-demo properties sit in demo organizations; they and those organizations are kept: {names}'))
        if not o['yes']:
            self.stdout.write(self.style.WARNING('Nothing removed. Add --yes to remove it.'))
            return
        run = purge_demo_data(log=self.stdout.write, batch=o['batch'])
        self.stdout.write(self.style.SUCCESS(f'Done in {run.seconds} s: {run.message}.'))
        for key, value in sorted(run.counts.items(), key=lambda kv: -kv[1])[:20]:
            self.stdout.write(f'  {key:34} {value:>12,}')
