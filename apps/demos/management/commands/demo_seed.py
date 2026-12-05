"""
Generate demo data at scale for load tests (see apps/demos/README.md).

    python manage.py demo_seed --properties 100                 # 100 properties, 2 organizations, 50 users
    python manage.py demo_seed --properties 1000 --users 600 --organizations 20
    python manage.py demo_seed --properties 1000 --skip-domain rate-codes   # lighter: no rate codes
    python manage.py demo_seed --properties 50 --template DXBJV --template DXBMT

Running it again adds more. Remove everything with demo_purge. Needs DEMOS_ALLOWED=True.
"""

from django.core.management.base import BaseCommand, CommandError

from apps.demos.services.seed import DemoError, SeedOptions, Seeder


class Command(BaseCommand):
    help = 'Generate demo organizations, properties, mappings, users and daily figures for load tests.'

    def add_arguments(self, parser):
        parser.add_argument('--properties', type=int, default=100)
        parser.add_argument('--organizations', type=int, default=0, help='Default: one per 50 properties.')
        parser.add_argument('--clusters', type=int, default=5, help='Clusters per organization.')
        parser.add_argument('--users', type=int, default=-1, help='Default: half the number of properties (at least 10).')
        parser.add_argument('--template', action='append', default=[],
                            help='Resort to clone mappings from (repeatable). Default: the 3 best-mapped.')
        parser.add_argument('--data-template', action='append', default=[],
                            help='Resort to scale daily figures from (repeatable). Default: all with data.')
        parser.add_argument('--skip-domain', action='append', default=[],
                            help='Mapping domain to leave out, e.g. rate-codes (repeatable).')
        parser.add_argument('--unmapped', type=float, default=0.05, help='Share of source codes left unmapped (0-1).')
        parser.add_argument('--batch', type=int, default=25, help='Properties per insert batch.')
        parser.add_argument('--seed', type=int, default=7, help='Random seed (same seed, same data).')
        parser.add_argument('--no-metrics', action='store_true', help='No analytics KPI rows.')
        parser.add_argument('--no-feed', action='store_true', help='No Dashboard demo feed rows.')

    def handle(self, *args, **o):
        if o['properties'] < 1:
            raise CommandError('--properties must be 1 or more.')
        options = SeedOptions(
            properties=o['properties'], organizations=o['organizations'], clusters=o['clusters'], users=o['users'],
            templates=o['template'], data_templates=o['data_template'], skip_domains=o['skip_domain'],
            unmapped=o['unmapped'], batch=o['batch'], seed=o['seed'], metrics=not o['no_metrics'], feed=not o['no_feed'],
        )
        seeder = Seeder(options, log=self.stdout.write)
        try:
            run = seeder.run()
        except DemoError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write('')
        self.stdout.write(self.style.SUCCESS(f'Done in {run.seconds} s: {run.message}.'))
        for key, value in sorted(run.counts.items()):
            self.stdout.write(f'  {key:34} {value:>12,}')
        self.stdout.write(f'Mapping templates: {", ".join(t.resort for t in seeder.templates)}')
        self.stdout.write(self.style.WARNING(
            'Demo users sign in with their e-mail (role.nnnnn@demo.invalid, e.g. owner.00001@demo.invalid) '
            f'and the password: {seeder.password}'))
        self.stdout.write('Next: python manage.py demo_benchmark   (demo_purge --yes removes it all)')
