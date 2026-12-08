from django.core.cache import cache
from django.core.management.base import BaseCommand
from django.db.models import Count, Sum

from apps.planning.budget.models import BudgetLine, BudgetVersion
from apps.planning.budget.segments import segments_at_hand


class Command(BaseCommand):
    help = ('Check the active budgets (--publish reloads dashboard.budget): rows and totals per property, and segment rows whose segment no longer '
            'has mapped market codes. --clear-cache drops the cached budget figures (they also refresh on any change).')

    def add_arguments(self, parser):
        parser.add_argument('--resort', help='Only this Opera resort code')
        parser.add_argument('--year', type=int, help='Only this budget year')
        parser.add_argument('--publish', action='store_true', help='Reload every version into dashboard.budget / dashboard.forecast, '
                            'and the latest system forecasts into dashboard.system_forecast')
        parser.add_argument('--clear-cache', action='store_true', help='Clear the cache (budget and Dashboard figures)')

    def handle(self, *args, **options):
        versions = BudgetVersion.objects.filter(is_active=True).select_related('organization').order_by('year', 'organization__name')
        if options.get('year'):
            versions = versions.filter(year=options['year'])
        if not versions:
            self.stdout.write('No active budget version.')
        for v in versions:
            self.stdout.write(f'{v.get_kind_display()} {v.year} · {v.organization.name} · {v.name} ({v.get_status_display().lower()})')
            lines = BudgetLine.objects.filter(version=v).select_related('property')
            if options.get('resort'):
                lines = lines.filter(property__resort__iexact=options['resort'])
            per_prop = (lines.values('property_id', 'property__resort', 'granularity')
                        .annotate(n=Count('id'), nights=Sum('room_nights'), revenue=Sum('revenue'))
                        .order_by('property__resort'))
            for r in per_prop:
                self.stdout.write(f'  {r["property__resort"]:<8} by {r["granularity"]:<5} {r["n"]:>6} rows  '
                                  f'{float(r["nights"] or 0):>12,.0f} nights  {float(r["revenue"] or 0):>16,.2f} revenue')
            for prop_id in {r['property_id'] for r in per_prop}:
                prop = lines.filter(property_id=prop_id).first().property
                at_hand = {s.id for s in segments_at_hand(prop)}
                lost = (lines.filter(property_id=prop_id, line_type=BudgetLine.LineType.SEGMENT)
                        .exclude(segment_id__in=at_hand).values_list('segment__code', flat=True).distinct())
                if lost:
                    self.stdout.write(self.style.WARNING(
                        f'  {prop.resort}: segments no longer mapped to a market code: {", ".join(sorted(lost))}'))
        if options.get('publish'):
            from apps.planning.budget import publish
            r = publish.rebuild()
            rf = publish.rebuild(BudgetVersion.Kind.FORECAST)
            if rf.get('available'):
                self.stdout.write(self.style.SUCCESS(f'{publish.table("forecast")}: {rf["versions"]} versions, {rf["rows"]:,} rows loaded.'))
            ra = publish.rebuild(BudgetVersion.Kind.ACTUAL)
            if ra.get('available'):
                self.stdout.write(self.style.SUCCESS(f'{publish.table("actual")}: {ra["versions"]} versions, {ra["rows"]:,} rows loaded.'))
            else:
                self.stdout.write(self.style.WARNING(f'{publish.table("actual")} is missing: run scripts/dashboard_views.sql (again) for actual updates.'))
            if not r['available']:
                self.stdout.write(self.style.ERROR(f'{publish.table()} is missing, out of date or not writable: run scripts/dashboard_views.sql (again) as the database owner.'))
            else:
                self.stdout.write(self.style.SUCCESS(f'{publish.table()}: {r["versions"]} versions, {r["rows"]:,} rows loaded.'))
            from apps.planning.forecast import publish as system_publish
            rs = system_publish.rebuild()
            if rs.get('available'):
                self.stdout.write(self.style.SUCCESS(f'{system_publish.table()}: {rs["properties"]} properties, {rs["rows"]:,} rows loaded.'))
            else:
                self.stdout.write(self.style.WARNING(f'{system_publish.table()} is missing or still the old view: run scripts/dashboard_views.sql (again).'))
        if options.get('clear_cache'):
            cache.clear()
            self.stdout.write('Cache cleared.')
