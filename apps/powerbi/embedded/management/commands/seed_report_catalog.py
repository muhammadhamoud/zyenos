"""
Build the report catalog (report groups and reports) from apps/powerbi/embedded/data/report_catalog.py.

    python manage.py seed_report_catalog            dry run: what would be created or updated
    python manage.py seed_report_catalog --commit   write it

Safe to run again: groups and reports are matched on their slug. Names, descriptions, icons, colours and order come
from the catalog; Power BI ids (report, workspace, dataset, embed URL), roles and the active switch are never
changed once set, so the later Excel import of the Power BI setup is kept. Groups and reports that are not in the
catalog are left alone (listed with --list-extra). Subscriptions are set on the Subscriptions page.
"""
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.powerbi.embedded import menu_cache
from apps.powerbi.embedded.data.report_catalog import GROUPS
from apps.powerbi.embedded.models import PowerBIReport, ReportGroup


class Command(BaseCommand):
    help = 'Create or update the report groups and reports of the catalog (dry run unless --commit).'

    def add_arguments(self, parser):
        parser.add_argument('--commit', action='store_true', help='Write the changes (default: dry run).')
        parser.add_argument('--list-extra', action='store_true', help='Also list groups and reports not in the catalog.')

    def handle(self, *args, commit=False, list_extra=False, **options):
        counts = {'group_new': 0, 'group_upd': 0, 'report_new': 0, 'report_upd': 0, 'same': 0}
        with transaction.atomic():
            for g_order, g in enumerate(GROUPS, start=1):
                group = ReportGroup.objects.filter(slug=g['slug']).first()
                values = {'name': g['name'], 'description': g['description'], 'icon': g['icon'], 'color': g['color'],
                          'sort_order': g_order * 10, 'visibility_flags': 'ribbon' if g.get('ribbon') else ''}
                if group is None:
                    group = ReportGroup.objects.create(slug=g['slug'], is_active=True, **values)
                    counts['group_new'] += 1
                    self.stdout.write(f'+ group  {g["name"]}')
                elif self._update(group, values):
                    counts['group_upd'] += 1
                    self.stdout.write(f'~ group  {g["name"]}')
                else:
                    counts['same'] += 1
                for r_order, (slug, name, description) in enumerate(g['reports'], start=1):
                    report = PowerBIReport.objects.filter(slug=slug).first()
                    values = {'report_group': group, 'name': name, 'description': description, 'sort_order': r_order * 10}
                    if report is None:
                        PowerBIReport.objects.create(slug=slug, is_active=True, powerbi_report_id='', workspace_id='',
                                                     embed_url='', **values)
                        counts['report_new'] += 1
                        self.stdout.write(f'    + {name}')
                    elif self._update(report, values):
                        counts['report_upd'] += 1
                        self.stdout.write(f'    ~ {name}')
                    else:
                        counts['same'] += 1
            if list_extra:
                slugs = {g['slug'] for g in GROUPS}
                rslugs = {r[0] for g in GROUPS for r in g['reports']}
                for x in ReportGroup.objects.exclude(slug__in=slugs):
                    self.stdout.write(f'  not in catalog: group {x.name} ({x.slug})')
                for x in PowerBIReport.objects.exclude(slug__in=rslugs):
                    self.stdout.write(f'  not in catalog: report {x.name} ({x.slug})')
            if not commit:
                transaction.set_rollback(True)
        if commit:
            menu_cache.bump()
        n_reports = sum(len(g['reports']) for g in GROUPS)
        self.stdout.write(self.style.SUCCESS(
            f'{"Written" if commit else "Dry run (nothing written, add --commit)"}: catalog of {len(GROUPS)} groups and '
            f'{n_reports} reports. Groups {counts["group_new"]} new, {counts["group_upd"]} updated; reports '
            f'{counts["report_new"]} new, {counts["report_upd"]} updated; {counts["same"]} unchanged.'))

    @staticmethod
    def _update(obj, values) -> bool:
        changed = [k for k, v in values.items() if getattr(obj, k) != v]
        for k in changed:
            setattr(obj, k, values[k])
        if changed:
            obj.save()
        return bool(changed)
