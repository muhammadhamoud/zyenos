"""
Create or complete the Standard organization: one master property holding the standard
mappings that new properties copy (see apps/settings/mappings/services/standard_org.py).

    python manage.py setup_standard                       # built-in defaults, dry run
    python manage.py setup_standard --commit
    python manage.py setup_standard --from DXBJV --from DXBMA --commit
                                    # hierarchy of DXBJV where it has one, and the code mappings
                                    # of both for market, room, package, origin, channel,
                                    # country and loyalty codes

Running it again only adds what is missing; nothing is overwritten or deleted.
"""

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q

from apps.properties.core.models import Property
from apps.settings.mappings.services.standard_org import setup_standard, standard_codes


class Command(BaseCommand):
    help = 'Create the Standard organization and its master property with the standard mappings (dry run unless --commit).'

    def add_arguments(self, parser):
        parser.add_argument('--from', dest='sources', action='append', default=[],
                            help='Property (resort or code) to take standards and code mappings from; repeatable, first wins.')
        parser.add_argument('--attributes-to-all', action='store_true',
                            help='Also give every organization the standard property attributes it lacks.')
        parser.add_argument('--commit', action='store_true', help='Save (default is a dry run).')

    def handle(self, *args, **opts):
        sources = []
        for ref in opts['sources']:
            prop = Property.objects.filter(Q(resort__iexact=ref) | Q(code__iexact=ref)).first()
            if prop is None:
                raise CommandError(f'No property {ref}.')
            sources.append(prop)
        try:
            out = setup_standard(from_properties=sources, dry_run=not opts['commit'],
                                 attributes_to_all=opts['attributes_to_all'])
        except ValueError as exc:
            raise CommandError(str(exc)) from exc
        org_code, prop_code = standard_codes()
        self.stdout.write(f'Organization {org_code}: {"created" if out.organization_created else "exists"}; '
                          f'master property {prop_code}: {"created" if out.property_created else "exists"}.')
        from apps.properties.core.models import PropertyAttribute
        n_std = PropertyAttribute.objects.filter(organization__code=org_code).count() if opts['commit'] else None
        self.stdout.write(f'Property attributes: {", ".join(f"{o} +{len(k)}" for o, k in out.attributes.items()) or "nothing to add"}'
                          + (f' (Standard has {n_std})' if n_std is not None else ''))
        for line in out.lines:
            self.stdout.write(f'  {line}')
        if opts['commit']:
            self.stdout.write(self.style.SUCCESS(
                'Saved. Edit the standards on Settings > Mappings with "Standard" chosen in the header; '
                'new properties copy them with "Standard organization" (or when their organization has none).'))
        else:
            self.stdout.write(self.style.WARNING('Dry run: nothing saved. Add --commit to save.'))
