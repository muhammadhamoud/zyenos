"""
Run background jobs in a separate process (JOBS_MODE=worker), or empty the queue once.

    python manage.py run_jobs            # keep running: check the queue every 3 seconds
    python manage.py run_jobs --once     # run what is queued, then stop
"""

import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from apps.jobs.runner import mark_stale, run_pending


from apps.jobs import files


class Command(BaseCommand):
    help = 'Run queued background jobs (sync codes, standard mappings, ...).'

    def add_arguments(self, parser):
        parser.add_argument('--once', action='store_true', help='Run what is queued, then stop.')
        parser.add_argument('--sleep', type=float, default=3.0, help='Seconds between queue checks.')

    def handle(self, *args, once, sleep, **o):
        stale = mark_stale()
        if stale:
            self.stdout.write(self.style.WARNING(f'{stale} interrupted job(s) marked failed.'))
        if once:
            self.stdout.write(f'Ran {run_pending()} job(s).')
            return
        self.stdout.write('Waiting for jobs (Ctrl+C to stop).')
        try:
            while True:
                close_old_connections()
                mark_stale()
                files.sweep()          # job files older than 24 hours (at most every 30 minutes)
                n = run_pending()
                if n:
                    self.stdout.write(f'Ran {n} job(s).')
                time.sleep(sleep)
        except KeyboardInterrupt:
            self.stdout.write('Stopped.')
