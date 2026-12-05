"""
Run the system forecast (machine learning + pickup, see apps/planning/forecast/engine.py).

    python manage.py forecast_system                      # every property with booking history
    python manage.py forecast_system --resort DXBJV       # one (repeatable); still learns from all
    python manage.py forecast_system --changed            # only properties loaded since their last run
    python manage.py forecast_system --no-backtest        # faster: ML for every horizon, no method choice

run_load.bat runs it with --changed after the daily load.
"""

import time

from django.core.management.base import BaseCommand

from apps.planning.forecast import services


class Command(BaseCommand):
    help = 'Run the system forecast (LightGBM + pickup, 365 days, by market code and segment) and save it per property.'

    def add_arguments(self, parser):
        parser.add_argument('--resort', action='append', help='Only this resort code (repeatable)')
        parser.add_argument('--changed', action='store_true', help='Only properties whose data is newer than their latest run')
        parser.add_argument('--no-backtest', action='store_true', help='Skip the backtest (ML for every horizon)')

    def handle(self, *args, resort, changed, no_backtest, **options):
        props = services.training_properties()
        if resort:
            wanted = {r.upper() for r in resort}
            props = [p for p in props if p.resort.upper() in wanted]
        if changed:
            props = services.stale(props)
        if not props:
            self.stdout.write('Nothing to forecast: no property' + (' with newer data' if changed else '') + '.')
            return
        self.stdout.write(f'System forecast for {len(props)} properties: {", ".join(sorted(p.resort for p in props))}')
        t0 = time.monotonic()
        out = services.calculate(props, progress=lambda m, *a: self.stdout.write(f'  {round(time.monotonic() - t0)}s  {m}'),
                                 backtest=not no_backtest)
        for run in out['runs']:
            n = run.lines.count()
            self.stdout.write(f'{run.property.resort}: as of {run.as_of}, {n:,} lines, methods {run.methods}')
        if out['skipped']:
            self.stdout.write(self.style.WARNING(f'No booking history: {", ".join(out["skipped"])}'))
        self.stdout.write(self.style.SUCCESS(f'Done in {round(time.monotonic() - t0)}s.'))
