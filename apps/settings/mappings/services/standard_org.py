"""
The *USALI Standard* organization (code STANDARD): one master property that holds the standard mappings every other
property can copy (groups, categories, standard codes per domain, and for the domains whose
codes are shared across hotels, the usual source code -> standard code mappings).

    setup_standard(from_properties=[...], user=..., dry_run=...)   (command: setup_standard)
    standard_property()  -> the master property, or None when it is not set up

How it is used (`standardize.apply_standard_mappings`):
- An organization picks its *standard mapping* (`Organization.mapping_template`): USALI Standard (the master,
  the default for a new organization) or one of the properties. *Organization standard* (`source='peers'`) on a
  new property copies the hierarchy from it.
- An organization without one gets its best-mapped property's hierarchy, else the master's, else the built-in
  seed. The master also votes, last, when unmapped source codes are mapped, so a new organization's codes are
  mapped like the standard.
- `source='standard'` (command line and older callers) copies the master's hierarchy whatever the organization uses.

The master is an ordinary property (resort STANDARD, no Opera data), so its standards are edited
on the Mappings pages like any other: choose *Standard* in the header. Nothing here deletes:
running it again only adds what is missing.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from django.conf import settings
from django.db import transaction

from apps.properties.core.models import Organization, Property

# Domains whose source codes mean the same at every hotel (market, room, package, ... codes),
# so their mappings are worth keeping as the standard. Profile ids (companies, travel agents,
# sources) and competitor hotels are property-specific and are not copied into the master.
SHARED_CODE_DOMAINS = {'segmentations', 'room-types', 'packages', 'origins', 'booking-sources',
                       'guest-countries', 'loyalties'}


def standard_codes():
    """(organization code, master property resort/code) from settings."""
    return (getattr(settings, 'STANDARD_ORGANIZATION_CODE', 'STANDARD'),
            getattr(settings, 'STANDARD_PROPERTY_CODE', 'STANDARD'))


def standard_property():
    """The Standard organization's master property (its mapping template), or None."""
    org_code, prop_code = standard_codes()
    org = Organization.objects.filter(code=org_code).select_related('mapping_template').first()
    if org is None:
        return None
    if org.mapping_template_id:
        return org.mapping_template
    return org.properties.filter(resort=prop_code).first() or org.properties.order_by('pk').first()


@dataclass
class StandardSetup:
    organization_created: bool = False
    property_created: bool = False
    attributes: dict = field(default_factory=dict)  # organization code -> attribute keys added
    lines: list = field(default_factory=list)       # one per domain
    property: Property | None = None


def _counts(domain, prop):
    def n(model):
        return model.objects.filter(property=prop).count() if model is not None else 0
    return n(domain.group_model), n(domain.category_model), n(domain.mapping_model), n(domain.detail_model)


@transaction.atomic
def setup_standard(*, from_properties=(), user=None, dry_run=False, name='USALI Standard',
                   attributes_to_all=False) -> StandardSetup:
    """
    Create (or complete) the Standard organization and its master property. Per mapping domain
    the master gets, when it has no standard codes yet, the hierarchy of the first property in
    `from_properties` that has one, else the built-in defaults. For the shared-code domains it
    also gets those properties' source codes with their mappings (existing rows are kept).
    The Standard organization also gets the standard property attributes (and, with
    `attributes_to_all`, every organization gets the ones it lacks).
    """
    from apps.properties.core.attributes import ensure_standard_attributes
    from apps.settings.mappings.services.copy_service import MappingCopyService
    from apps.settings.mappings.services.standardize import STRUCTURE_ONLY, _seed_builtin, hierarchy_domains

    org_code, prop_code = standard_codes()
    out = StandardSetup()
    org, out.organization_created = Organization.objects.get_or_create(
        code=org_code,
        defaults={'name': name, 'business_type': Organization.BusinessType.HOSPITALITY,
                  'address': 'Holds the standard mappings that other properties copy. No users, no Opera data.'},
    )
    prop = Property.objects.filter(resort=prop_code).first()
    if prop is not None and prop.organization_id != org.pk:
        raise ValueError(f'Resort {prop_code} already belongs to {prop.organization.code}; '
                         'set STANDARD_PROPERTY_CODE to another code.')
    if prop is None:
        if Property.objects.filter(code=prop_code).exists():
            raise ValueError(f'Property code {prop_code} is already used; set STANDARD_PROPERTY_CODE to another code.')
        prop = Property(organization=org, name=name, code=prop_code, resort=prop_code,
                        property_type=Property.PropertyType.HOTEL, country='AE', currency='AED',
                        timezone='Asia/Dubai', total_rooms=0)
        prop.save()
        out.property_created = True
    added = [a.key for a in ensure_standard_attributes(org)]
    if out.organization_created:   # the post_save signal already gave a new organization its attributes
        added = list(org.property_attributes.values_list('key', flat=True))
    if added:
        out.attributes[org.code] = added
    if attributes_to_all:
        for other in Organization.objects.exclude(pk=org.pk).order_by('code'):
            added = ensure_standard_attributes(other)
            if added:
                out.attributes[other.code] = [a.key for a in added]
    if org.mapping_template_id != prop.pk:
        org.mapping_template = prop
        org.save(update_fields=['mapping_template'])
    out.property = prop

    sources = [p for p in from_properties if p.pk != prop.pk]
    for domain in hierarchy_domains():
        before = _counts(domain, prop)
        origin = ''
        if not domain.mapping_model.objects.filter(property=prop).exists():
            src = next((p for p in sources if domain.mapping_model.objects.filter(property=p).exists()), None)
            if src is not None:
                MappingCopyService(domain_key=domain.key, source_property=src, target_property=prop,
                                   copy_groups=True, copy_categories=True, copy_mappings=True,
                                   copy_details=False, mode='skip', user=user).execute()
                origin = src.resort
            elif _seed_builtin(domain, prop, user):
                origin = 'built-in defaults'
        if domain.key in SHARED_CODE_DOMAINS and domain.detail_model is not None:
            for src in sources:
                MappingCopyService(domain_key=domain.key, source_property=src, target_property=prop,
                                   copy_groups=False, copy_categories=False, copy_mappings=False,
                                   copy_details=True, mode='skip', user=user).execute()
        after = _counts(domain, prop)
        g, c, m, d = (a - b for a, b in zip(after, before))
        label = domain.label.strip()
        if not any((g, c, m, d)):
            note = 'no defaults (fill it on the Mappings pages)' if not after[2] and domain.key not in STRUCTURE_ONLY else 'already set up'
            out.lines.append(f'{label}: {note} ({after[0]} groups, {after[1]} categories, {after[2]} standard codes, {after[3]} source codes)')
            continue
        parts = [f'+{g} groups', f'+{c} categories', f'+{m} standard codes']
        if d:
            parts.append(f'+{d} source codes')
        out.lines.append(f'{label}: ' + ', '.join(parts) + (f' (from {origin})' if origin else ''))
    if dry_run:
        transaction.set_rollback(True)
    return out
