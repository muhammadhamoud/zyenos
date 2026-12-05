"""
Add (or update) a Power BI report in the portal's report catalog, and choose which properties see it.

    python manage.py add_report --list
    python manage.py add_report --group distribution --name "Channel mix" \\
        --report-id <report guid> --workspace-id <workspace guid> [--dataset-id <guid>] \\
        [--description "..."] [--roles "Admin,Owner"] [--sort 4] \\
        [--subscribe DXBJV --subscribe DXBMA | --subscribe-all] --commit

A new group needs --group-name (and optionally --group-icon fa-..., --group-color emerald).
The report is matched on its slug (from --name, or --slug), so running it again updates it.
A user sees a report when a property in their working scope subscribes to its group
(see README, Report access). Dry run unless --commit.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q
from django.utils.text import slugify

from apps.powerbi.embedded.models import PowerBIReport, PropertyReportGroupSubscription, ReportGroup
from apps.properties.core.models import Property


class Command(BaseCommand):
    help = 'Add or update a Power BI report and its group, and subscribe properties to the group (dry run unless --commit).'

    def add_arguments(self, parser):
        parser.add_argument('--list', action='store_true', help='Show the report catalog and stop.')
        parser.add_argument('--group', help='Report group slug, e.g. distribution.')
        parser.add_argument('--group-name', help='Name for a new group (required when the group does not exist).')
        parser.add_argument('--group-icon', default='fa-chart-column')
        parser.add_argument('--group-color', default='blue')
        parser.add_argument('--name', help='Report name shown in the portal.')
        parser.add_argument('--slug', help='Report slug (default: from the name).')
        parser.add_argument('--report-id', help='Power BI report id (GUID).')
        parser.add_argument('--workspace-id', help='Power BI workspace (group) id (GUID).')
        parser.add_argument('--dataset-id', default='')
        parser.add_argument('--embed-url', help='Default: https://app.powerbi.com/reportEmbed?reportId=...&groupId=...')
        parser.add_argument('--description', default='')
        parser.add_argument('--roles', default='', help='Comma separated role names that may open it (empty: everyone who sees the group).')
        parser.add_argument('--sort', type=int, default=0)
        parser.add_argument('--subscribe', action='append', default=[], help='Resort or property code to subscribe to the group (repeatable).')
        parser.add_argument('--subscribe-all', action='store_true', help='Subscribe every active property to the group.')
        parser.add_argument('--commit', action='store_true', help='Save (default is a dry run).')

    def handle(self, *args, **o):
        if o['list']:
            return self.show_catalog()
        for key in ('group', 'name', 'report_id', 'workspace_id'):
            if not o[key]:
                raise CommandError(f'--{key.replace("_", "-")} is required (or use --list).')
        props = []
        if o['subscribe_all']:
            props = list(Property.objects.filter(is_active=True))
        for ref in o['subscribe']:
            p = Property.objects.filter(Q(resort__iexact=ref) | Q(code__iexact=ref)).first()
            if p is None:
                raise CommandError(f'No property {ref}.')
            props.append(p)

        with transaction.atomic():
            group = ReportGroup.objects.filter(slug=o['group']).first()
            if group is None:
                if not o['group_name']:
                    raise CommandError(f'Group {o["group"]} does not exist: add --group-name to create it.')
                group = ReportGroup.objects.create(name=o['group_name'], slug=o['group'], icon=o['group_icon'],
                                                   color=o['group_color'], is_active=True)
                self.stdout.write(f'Group created: {group.name} ({group.slug})')
            slug = o['slug'] or slugify(o['name'])
            embed = o['embed_url'] or f'https://app.powerbi.com/reportEmbed?reportId={o["report_id"]}&groupId={o["workspace_id"]}'
            report, created = PowerBIReport.objects.update_or_create(slug=slug, defaults={
                'report_group': group, 'name': o['name'], 'description': o['description'], 'sort_order': o['sort'],
                'powerbi_report_id': o['report_id'], 'workspace_id': o['workspace_id'], 'dataset_id': o['dataset_id'],
                'embed_url': embed, 'allowed_roles': o['roles'], 'is_active': True,
            })
            self.stdout.write(f'Report {"created" if created else "updated"}: {report.name} ({report.slug}) in {group.name}')
            added = 0
            for p in props:
                _, made = PropertyReportGroupSubscription.objects.update_or_create(
                    property=p, report_group=group, defaults={'is_active': True})
                added += made
            if props:
                self.stdout.write(f'Subscriptions: {len(props)} properties ({added} new) see group {group.name}.')
            elif not group.properties.exists():
                self.stdout.write(self.style.WARNING('No property subscribes to this group yet: nobody but the site owner will see it. '
                                                     'Use --subscribe / --subscribe-all, or the Reports card on the property page.'))
            if not o['commit']:
                transaction.set_rollback(True)
                self.stdout.write(self.style.WARNING('Dry run: nothing saved. Add --commit to save.'))
            else:
                self.stdout.write(self.style.SUCCESS('Saved.'))

    def show_catalog(self):
        for g in ReportGroup.objects.order_by('sort_order', 'name'):
            subs = g.properties.count()
            self.stdout.write(f'{g.slug:32} {g.name}  ({subs} propert{"y" if subs == 1 else "ies"}{"" if g.is_active else ", inactive"})')
            for r in g.reports.order_by('sort_order', 'name'):
                self.stdout.write(f'    {r.slug:40} {r.name}{"" if r.is_active else "  (inactive)"}')
