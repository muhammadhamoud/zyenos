"""
Create / refresh mapping detail rows from Opera (opera.config and reservation data).

    python manage.py sync_opera_codes                      # dry run, every property with a resort code
    python manage.py sync_opera_codes --resort DXBJV --commit
    python manage.py sync_opera_codes --domain rate-codes --domain packages --commit
    python manage.py sync_opera_codes --changed --commit --notify   # after the ROI loader (run_load.bat)

--changed: only properties the ROI loader loaded after their last full sync (dashboard.property_status.loaded_at
against settings_opera_sync_state). Properties with no Opera data (e.g. demo ones) are skipped.
--notify: bell notification to the site owner(s) when new codes need mapping.

Never deletes. New codes are flagged for review; with --commit they are also mapped the way the
other properties of the organization map the same code (see apply_standard_mappings).
"""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.properties.core.models import Property
from apps.settings.mappings.services.opera_sync import loaded_since_last_sync, sync_property, syncable_domains
from apps.settings.mappings.services.standardize import apply_standard_mappings


class Command(BaseCommand):
    help = 'Sync mapping source codes from the PMS data in this database (Opera ROI extract).'

    def add_arguments(self, parser):
        parser.add_argument('--resort', action='append', help='Resort code (repeatable). Default: all active properties.')
        parser.add_argument('--domain', action='append', choices=syncable_domains())
        parser.add_argument('--changed', action='store_true',
                            help='Only properties loaded by the ROI loader since their last full sync.')
        parser.add_argument('--notify', action='store_true', help='Bell notification to the site owner(s) about new codes.')
        parser.add_argument('--commit', action='store_true', help='Write the changes (default is a dry run).')

    def handle(self, *args, resort, domain, changed, notify, commit, **options):
        properties = Property.objects.filter(is_active=True).exclude(resort__isnull=True).exclude(resort='')
        if resort:
            properties = properties.filter(resort__in=[r.upper() for r in resort])
        properties = list(properties.order_by('code'))
        if changed:
            if domain:
                raise CommandError('--changed syncs every domain; leave out --domain.')
            properties = loaded_since_last_sync(properties)
            if not properties:
                self.stdout.write('Nothing loaded since the last sync.')
                return
            self.stdout.write(f'Loaded since their last sync: {", ".join(p.code for p in properties)}')
        elif not properties:
            raise CommandError('No matching property with a resort code.')

        new_by_property, mapped, failed = {}, 0, []
        for prop in properties:
            self.stdout.write(self.style.MIGRATE_HEADING(f'{prop.code} (resort {prop.resort})'))
            try:
                with transaction.atomic():
                    results = sync_property(prop, domain, dry_run=not commit)
                    for result in results:
                        self.stdout.write('  ' + result.summary())
                    new_by_property[prop] = sum(r.created for r in results)
                    if commit:  # same as the button: standard hierarchy where missing, codes mapped like the others
                        for result in apply_standard_mappings(prop, domain_keys=domain):
                            mapped += result.codes_mapped
                            if result.changed:
                                self.stdout.write('  standard ' + result.summary())
            except Exception as exc:  # one property failing does not stop the others
                failed.append(f'{prop.code}: {exc.__class__.__name__}: {exc}')
                self.stderr.write(self.style.ERROR(f'  failed: {exc}'))

        total_new = sum(new_by_property.values())
        self.stdout.write(self.style.SUCCESS(
            f'{len(properties)} properties, {total_new} new codes, {mapped} mapped automatically'
            + (f', {len(failed)} failed' if failed else '') + '.'))
        if not commit:
            self.stdout.write(self.style.WARNING('Dry run: nothing written. Add --commit to apply.'))
        elif notify and (total_new or failed):
            self.notify(new_by_property, total_new, mapped, failed)
        if failed:
            raise CommandError(f'{len(failed)} properties failed: {"; ".join(failed[:3])}')

    def notify(self, new_by_property, total_new, mapped, failed):
        from django.contrib.auth import get_user_model
        from django.urls import reverse
        from apps.notifications.inbox.models import Notification
        busy = ', '.join(f'{p.code} {n}' for p, n in sorted(new_by_property.items(), key=lambda x: -x[1]) if n)
        message = (f'{total_new} new codes from the PMS after the daily load ({busy}); {mapped} mapped automatically, '
                   'the rest wait on the Mapping audit.')
        if failed:
            message += f' {len(failed)} properties failed: {failed[0]}'
        level = Notification.Level.WARNING if failed else Notification.Level.INFO
        for user in get_user_model().objects.filter(is_superuser=True, is_active=True):
            Notification.objects.create(recipient=user, level=level, title='New codes to map'[:140], message=message,
                                        link_url=reverse('settings_mappings:audit'))
