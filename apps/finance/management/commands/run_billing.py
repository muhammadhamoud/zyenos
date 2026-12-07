"""The daily billing run (apps/finance/engine.py): renewals, upcoming notices, invoices due, reminders, suspension.

    python manage.py run_billing                    today
    python manage.py run_billing --date 2027-01-01  as if it were that day (catch-up, tests)
    python manage.py run_billing --dry-run          what it would do, nothing saved or sent
"""

from datetime import date

from django.core.management.base import BaseCommand

from apps.finance.engine import run_billing


class Command(BaseCommand):
    help = 'Daily billing: invoices due, upcoming notices, reminders, renewals.'

    def add_arguments(self, parser):
        parser.add_argument('--date', help='YYYY-MM-DD (default today)')
        parser.add_argument('--dry-run', action='store_true')

    def handle(self, *args, **opts):
        day = date.fromisoformat(opts['date']) if opts['date'] else None
        result = run_billing(day, dry_run=opts['dry_run'])
        self.stdout.write(result.summary())
        for label, items in (('Invoices', result.invoices), ('Notices', result.notices), ('Reminders', result.reminders),
                             ('Renewed', result.renewed), ('Ended', result.ended), ('Suspended', result.suspended),
                             ('Errors', result.errors)):
            for item in items:
                self.stdout.write(f'  {label}: {item}')
        if result.errors:
            raise SystemExit(1)
