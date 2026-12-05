"""
Set the source system on mapping codes that have none.

    python manage.py fill_source_systems             # dry run: rows per domain and system
    python manage.py fill_source_systems --commit

Opera for properties whose resort is in the Opera extract (config.property_def), PMS for the
others (system not known). A system someone chose is never changed. New codes get one on their
own (sync, setup workbook, forms); this command is for rows from before.
"""

from django.core.management.base import BaseCommand

from apps.settings.mappings.services.source_systems import ensure_source_systems, fill_source_systems


class Command(BaseCommand):
    help = 'Set the source system (Opera, else PMS) on mapping codes that have none.'

    def add_arguments(self, parser):
        parser.add_argument('--domain', action='append', help='Domain key (repeatable). Default: all.')
        parser.add_argument('--commit', action='store_true', help='Write the changes (default is a dry run).')

    def handle(self, *args, domain, commit, **options):
        if commit:
            ensure_source_systems()
        result = fill_source_systems(dry_run=not commit, domain_keys=domain)
        total = 0
        for key, counts in result.items():
            total += sum(counts.values())
            self.stdout.write(f'{key}: ' + ', '.join(f'{system} {n:,}' for system, n in counts.items()))
        self.stdout.write(self.style.SUCCESS(f'{total:,} codes {"updated" if commit else "without a source system"}.'))
        if not commit:
            self.stdout.write(self.style.WARNING('Dry run: nothing written. Add --commit to apply.'))
