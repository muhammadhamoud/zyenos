"""
Show (and with --move, fix) which schema each app's tables are in. See apps/core/common/schemas.py.

    python manage.py app_schemas            # where the tables are, what would move
    python manage.py app_schemas --move     # move them now (also happens on every `migrate`)
"""

from collections import Counter

from django.conf import settings
from django.core.management.base import BaseCommand

from apps.core.common import schemas

NEXT = {
    'no schema': 'run scripts/app_schemas.sql as postgres (creates the schema for portal_app)',
    'no rights': 'run scripts/app_schemas.sql as postgres (makes portal_app the owner of the schema)',
}


class Command(BaseCommand):
    help = "Show which schema each app's tables are in (settings.DB_APP_SCHEMAS); --move puts them there."

    def add_arguments(self, parser):
        parser.add_argument('--move', action='store_true', help='Move the tables now.')
        parser.add_argument('--verbose', action='store_true', help='List every table.')

    def handle(self, *args, move, verbose, **o):
        self.stdout.write('Search path: ' + ', '.join(settings.DB_SEARCH_PATH))
        rows = schemas.move(log=self.stdout.write) if move else schemas.plan()
        by_app: dict[str, list] = {}
        for r in rows:
            by_app.setdefault(r.app, []).append(r)
        for app, items in by_app.items():
            counts = Counter(r.status for r in items)
            now = Counter(r.schema for r in items if r.schema)
            self.stdout.write(f'{app:18} -> {items[0].target:10} {len(items):3} tables, now in '
                              + ', '.join(f'{s} {n}' for s, n in now.items())
                              + '   [' + ', '.join(f'{k} {v}' for k, v in sorted(counts.items())) + ']')
            for status, hint in NEXT.items():
                if counts.get(status):
                    self.stdout.write(self.style.WARNING(f'    {status}: {hint}'))
            if verbose:
                for r in items:
                    self.stdout.write(f'    {r.table:50} {r.schema or "-":10} {r.status}')
        if not move and any(r.status == 'move' for r in rows):
            self.stdout.write('Run with --move (or python manage.py migrate) to move them.')
