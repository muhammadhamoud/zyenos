"""
Import (or update) properties from a CSV file such as data/properties.csv.

    python manage.py import_properties ../../data/properties.csv --dry-run
    python manage.py import_properties ../../data/properties.csv [--organization HAMOUD]

A row matches an existing property by its Opera resort code (column hotel_code), case-insensitive.
Matched properties get the CSV values; new ones are created. Columns the Property model has no
field for are stored as property attributes (created on first import), so they show on the
profiles page, filter the property list and reach SQL / Power BI through portal.property_profile.
An empty CSV cell never clears a value already stored.
"""

import csv
import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.core.common.reference import DEFAULT_TIMEZONE, normalize_country
from apps.properties.core.attributes import clean_attribute_value
from apps.properties.core.models import Cluster, Organization, Property, PropertyAttribute, PropertyAttributeValue
from apps.settings.mappings.services.standardize import onboard_property, summarize

T = PropertyAttribute.DataType

# CSV column -> (attribute key, label, type, filterable). Order = sort order on the profile page.
ATTRIBUTE_COLUMNS = [
    ('name', 'full_name', 'Full name', T.TEXT, False),
    ('resort_code', 'short_code', 'Short code', T.TEXT, False),
    ('brand', 'brand', 'Brand', T.TEXT, True),
    ('managed', 'managed', 'Managed', T.BOOLEAN, True),
    ('is_open', 'is_open', 'Open', T.BOOLEAN, True),
    ('is_comp', 'is_comp', 'Comp set', T.BOOLEAN, True),
    ('remove', 'removed', 'Removed', T.BOOLEAN, True),
    ('integration_date', 'integration_date', 'Integration date', T.DATE, False),
    ('address', 'address', 'Address', T.TEXT, False),
    ('latitude', 'latitude', 'Latitude', T.NUMBER, False),
    ('longitude', 'longitude', 'Longitude', T.NUMBER, False),
    ('compset_caps', 'compset_rooms', 'Comp set rooms', T.NUMBER, False),
    ('booking_id', 'booking_id', 'Booking.com ID', T.TEXT, False),
    ('expedia_id', 'expedia_id', 'Expedia ID', T.TEXT, False),
    ('tripadvisor_id', 'tripadvisor_id', 'Tripadvisor ID', T.TEXT, False),
    ('str_id', 'str_id', 'STR ID', T.TEXT, False),
    ('sunsystem_id', 'sunsystem_id', 'SunSystems ID', T.TEXT, False),
    ('sort_order', 'sort_order', 'Sort order', T.NUMBER, False),
]
REQUIRED_COLUMNS = {'hotel_code', 'hotel_name', 'name'}

# Country code -> time zone for new properties (the property keeps its zone if the country is unchanged).
COUNTRY_TIMEZONES = {
    'AE': 'Asia/Dubai', 'SA': 'Asia/Riyadh', 'QA': 'Asia/Qatar', 'OM': 'Asia/Muscat', 'BH': 'Asia/Bahrain',
    'KW': 'Asia/Kuwait', 'EG': 'Africa/Cairo', 'JO': 'Asia/Amman', 'GR': 'Europe/Athens', 'TR': 'Europe/Istanbul',
    'ET': 'Africa/Addis_Ababa', 'GB': 'Europe/London', 'FR': 'Europe/Paris', 'IT': 'Europe/Rome',
    'ES': 'Europe/Madrid', 'DE': 'Europe/Berlin', 'MV': 'Indian/Maldives',
}
PROPERTY_TYPES = {choice.value: choice.value for choice in Property.PropertyType} | {'hotel apartment': 'apartment'}


def us_or_iso_date(value: str) -> str:
    """'11/15/2025' or '2025-11-15' -> '2025-11-15'; placeholders such as '1900-01-00' -> ''."""
    value = (value or '').strip()
    for fmt in ('%m/%d/%Y', '%Y-%m-%d', '%d-%b-%Y'):
        try:
            day = datetime.datetime.strptime(value, fmt).date()
        except ValueError:
            continue
        return '' if day.year < 1950 else day.isoformat()
    return ''


def to_int(value: str):
    try:
        return int(Decimal(value.strip()))
    except (InvalidOperation, AttributeError, ValueError):
        return None


class Command(BaseCommand):
    help = 'Create or update properties (and their profile attributes) from a CSV file.'

    def add_arguments(self, parser):
        parser.add_argument('csv_path')
        parser.add_argument('--organization', help='Organization code. Optional when there is only one organization.')
        parser.add_argument('--dry-run', action='store_true', help='Show what would change, then roll back.')

    def handle(self, csv_path, organization=None, dry_run=False, **options):
        rows = self._read(csv_path)
        org = self._organization(organization)
        self.warnings = []
        counts = {'created': 0, 'updated': 0, 'unchanged': 0}
        with transaction.atomic():
            attributes = self._attributes(org)
            for line, row in rows:
                outcome = self._import_row(org, attributes, line, row)
                counts[outcome] += 1
            if dry_run:
                transaction.set_rollback(True)
        for warning in self.warnings:
            self.stdout.write(self.style.WARNING(warning))
        summary = ', '.join(f'{n} {k}' for k, n in counts.items())
        prefix = 'Dry run (nothing saved): ' if dry_run else ''
        self.stdout.write(self.style.SUCCESS(f'{prefix}{len(rows)} rows for {org.code}: {summary}.'))

    # -- input -----------------------------------------------------------------------------
    def _read(self, csv_path):
        path = Path(csv_path)
        if not path.is_file():
            raise CommandError(f'File not found: {path}')
        with path.open(newline='', encoding='utf-8-sig') as handle:
            reader = csv.DictReader(handle)
            missing = REQUIRED_COLUMNS - set(reader.fieldnames or [])
            if missing:
                raise CommandError(f'Missing columns: {", ".join(sorted(missing))}')
            rows = [(n, {k.strip(): (v or '').strip() for k, v in row.items() if k}) for n, row in enumerate(reader, start=2)]
        return [(n, row) for n, row in rows if row.get('hotel_code')]

    def _organization(self, code):
        if code:
            org = Organization.objects.filter(code__iexact=code).first()
            if not org:
                raise CommandError(f'No organization with code {code}.')
            return org
        orgs = list(Organization.objects.all()[:2])
        if len(orgs) != 1:
            raise CommandError('Several organizations exist: pass --organization CODE.')
        return orgs[0]

    def _attributes(self, org):
        attributes = {}
        for order, (column, key, label, kind, filterable) in enumerate(ATTRIBUTE_COLUMNS, start=1):
            attribute, created = PropertyAttribute.objects.get_or_create(
                organization=org, key=key,
                defaults={'label': label, 'data_type': kind, 'is_filterable': filterable, 'sort_order': 100 + order},
            )
            if created:
                self.stdout.write(f'  + attribute {key} ({kind})')
            attributes[column] = attribute
        return attributes

    # -- one row ---------------------------------------------------------------------------
    def _import_row(self, org, attributes, line, row):
        resort = row['hotel_code'].upper()
        country = normalize_country(row.get('country_code', '')).upper()
        prop = Property.objects.filter(resort__iexact=resort).first() or Property.objects.filter(code__iexact=resort).first()
        if prop and prop.organization_id != org.id:
            self.warnings.append(f'line {line}: {resort} belongs to another organization, skipped.')
            return 'unchanged'
        is_new = prop is None
        if is_new:
            prop = Property(organization=org, code=resort, timezone=COUNTRY_TIMEZONES.get(country, DEFAULT_TIMEZONE))
            if country and country not in COUNTRY_TIMEZONES:
                self.warnings.append(f'line {line}: no time zone known for country {country}; {resort} set to {prop.timezone}, change it on the property.')
        elif country and country != prop.country and country in COUNTRY_TIMEZONES:
            prop.timezone = COUNTRY_TIMEZONES[country]

        values = {
            'resort': resort,
            'name': row.get('hotel_name') or row.get('name'),
            'property_type': PROPERTY_TYPES.get(row.get('type', '').lower(), Property.PropertyType.HOTEL),
            'city': row.get('city'),
            'country': country,
            'currency': row.get('currency_code', '').upper(),
            'total_rooms': to_int(row.get('caps', '')),
            'is_active': row.get('status', 'Y').upper() == 'Y' and row.get('remove', 'N').upper() != 'Y',
        }
        changed = []
        for field, value in values.items():
            if value in (None, '') and field != 'is_active':
                continue  # an empty cell keeps what is stored
            if getattr(prop, field) != value:
                changed.append(field)
                setattr(prop, field, value)
        cluster_name = (row.get('cluster') or '').strip()
        if cluster_name:  # clusters are records of the organization (users can be given a whole cluster)
            cluster, _ = Cluster.objects.get_or_create(organization=org, name=cluster_name)
            if prop.cluster_id != cluster.id:
                prop.cluster = cluster
                changed.append('cluster')
        if is_new or changed:
            prop.save()

        for column, attribute in attributes.items():
            raw = row.get(column, '')
            if column == 'integration_date':
                raw = us_or_iso_date(raw)
            try:
                value = clean_attribute_value(attribute, raw)
            except ValidationError as exc:
                self.warnings.append(f'line {line}: {resort} {exc.messages[0]} (got {raw!r}), skipped.')
                continue
            if value is None:
                continue
            current = PropertyAttributeValue.objects.filter(property=prop, attribute=attribute).first()
            if current and current.value == value:
                continue
            PropertyAttributeValue.objects.update_or_create(property=prop, attribute=attribute, defaults={'value': value})
            changed.append(attribute.key)

        if is_new:
            _, results = onboard_property(prop)  # codes from the database + standard mappings
            self.stdout.write(f'  created  {resort:<8} {prop.name}: {summarize(results)}')
            return 'created'
        if changed:
            self.stdout.write(f'  updated  {resort:<8} {prop.name}: {", ".join(changed)}')
            return 'updated'
        return 'unchanged'
