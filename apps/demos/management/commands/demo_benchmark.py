"""
Time the main pages as the site owner and demo users of each reach (see apps/demos/README.md).

    python manage.py demo_benchmark
    python manage.py demo_benchmark --repeat 5 --page /analytics/metrics/ --page /settings/mappings/audit/
    python manage.py demo_benchmark --json var/benchmark.json
"""

import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.demos.services.benchmark import MANY_QUERIES, PAGES, SLOW_MS, run_benchmark, table_sizes
from apps.demos.services.seed import DemoError


class Command(BaseCommand):
    help = 'Time the main pages for users with different reach (cold, warm, SQL queries, size).'

    def add_arguments(self, parser):
        parser.add_argument('--repeat', type=int, default=3, help='Warm requests per page (the median is reported).')
        parser.add_argument('--page', action='append', default=[], help='Only these URLs (repeatable).')
        parser.add_argument('--json', help='Also write the results to this file.')

    def handle(self, *args, **o):
        pages = [(url, url) for url in o['page']] or PAGES
        try:
            run = run_benchmark(pages=pages, repeat=o['repeat'], log=self.stdout.write)
        except DemoError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write('')
        self.stdout.write(self.style.SUCCESS(
            f'Done in {run.seconds} s: {run.message} (SLOW = warm {SLOW_MS} ms or more, QUERIES = {MANY_QUERIES} or more).'))
        for r in run.results:
            if r['flag']:
                self.stdout.write(self.style.WARNING(
                    f'  {r["flag"]:14} {r["user"]:22} {r["page"]:24} warm {r["warm_ms"]} ms, {r["queries"]} queries'))
        self.stdout.write('Largest tables:')
        for name, rows, size in table_sizes():
            self.stdout.write(f'  {name:44} {rows:>12,} rows  {size / 1048576:>9,.1f} MB')
        if o['json']:
            Path(o['json']).parent.mkdir(parents=True, exist_ok=True)
            Path(o['json']).write_text(json.dumps(run.results, indent=2), encoding='utf-8')
            self.stdout.write(f'Results written to {o["json"]}')
