"""
Give properties the organization's standard mappings (see services/standardize.py).

    python manage.py apply_standard_mappings --resort DXBMA                 # dry run
    python manage.py apply_standard_mappings --resort DXBMA --commit
    python manage.py apply_standard_mappings --resort DXBMA --from DXBJV --commit
    python manage.py apply_standard_mappings --all --commit

Copies groups, categories and standard codes where a domain has none, then maps unmapped
source codes the way the other properties map them. Never overwrites or deletes.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q

from apps.properties.core.models import Property
from apps.settings.mappings.services.standardize import apply_standard_mappings, hierarchy_domains


class Command(BaseCommand):
    help = "Copy the organization's standard mapping hierarchy to properties and map their codes like the others."

    def add_arguments(self, parser):
        parser.add_argument('--resort', action='append', help='Resort or property code (repeatable).')
        parser.add_argument('--all', action='store_true', help='Every active property.')
        parser.add_argument('--from', dest='template', help='Template property (resort or code). Default: the best-mapped property per domain.')
        parser.add_argument('--domain', action='append', choices=[d.key for d in hierarchy_domains()])
        parser.add_argument('--commit', action='store_true', help='Write the changes (default is a dry run).')

    def handle(self, *args, resort, all, template, domain, commit, **options):
        if not resort and not all:
            raise CommandError('Pass --resort CODE or --all.')
        properties = Property.objects.filter(is_active=True) if all else Property.objects.filter(
            Q(resort__in=[r.upper() for r in resort]) | Q(code__in=[r.upper() for r in resort]))
        if not properties.exists():
            raise CommandError('No matching property.')
        template_obj = None
        if template:
            template_obj = Property.objects.filter(Q(resort__iexact=template) | Q(code__iexact=template)).first()
            if not template_obj:
                raise CommandError(f'No property {template}.')
        for prop in properties.order_by('code'):
            if template_obj and template_obj.pk == prop.pk:
                continue
            self.stdout.write(self.style.MIGRATE_HEADING(f'{prop.resort or prop.code} {prop.name}'))
            for result in apply_standard_mappings(prop, template=template_obj, domain_keys=domain, dry_run=not commit):
                if result.changed or result.codes_unmatched:
                    self.stdout.write('  ' + result.summary())
        if not commit:
            self.stdout.write(self.style.WARNING('Dry run: nothing written. Add --commit to apply.'))
