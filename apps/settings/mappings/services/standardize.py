"""
Give a property the organization's standard mappings, so a new property does not start empty.

For each mapping domain:

1. **Hierarchy.** If the property has no standard codes yet, the groups, categories and standard
   codes are copied from the template: an explicit one, else the organization's own *standard mapping
   property* (`Organization.mapping_template`), else its *standard organization* (`Organization.standard_organization`:
   USALI Standard's master property, or a sister organization's standard property, else its best-mapped property),
   else the best-mapped property of the organization
   (most mapped source codes in that domain). When no
   property of the organization has a hierarchy, the *Standard* organization's master property
   is used (`standard_org`, command `setup_standard`), and without it the built-in defaults.
   A property that already has standard codes is left alone: its own structure wins.
2. **Codes.** Every unmapped source code (e.g. a market code synced from the database) is
   mapped to the standard code the other properties of the organization map the same source
   code to (majority vote; a tie goes to the best-mapped property; the Standard master
   votes last), provided the property has a
   standard code with that code. Auto-mapped codes keep `is_review_required` and record where
   the mapping came from in `metadata['auto_mapped']`, so they can be checked and confirmed.

Nothing is overwritten or deleted: existing standard codes and existing mappings are kept.

Where the hierarchy comes from (`source`, chosen when a property is created):
- `peers` (default, *Organization standard*): as above, the organization's standard mapping or best-mapped peer.
- `property`: one chosen property (`template`, which may be in another organization the user can
  see): its hierarchy is copied, and codes are mapped as that property maps them.
- `standard` (no longer offered on the pages: an organization picks USALI Standard as its standard instead):
  the USALI Standard organization's hierarchy (built-in defaults for a domain it lacks),
  even when peers exist; codes are then mapped like the peers (and the Standard) map them,
  wherever the standard code exists.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass

from django.db import transaction
from django.db.models import Count

from apps.properties.core.models import Property
from apps.settings.mappings.services.copy_service import MappingCopyService
from apps.settings.mappings.services.calendars import CALENDAR_DOMAINS, copy_occurrences, seed_occurrences
from apps.settings.mappings.services.registry import DOMAINS

# Competitor standard codes are the property's own competitor hotels: copy only the structure.
STRUCTURE_ONLY = {'competitors'}


@dataclass
class StandardizeResult:
    domain: str
    property_code: str
    template: str = ''          # resort/code the hierarchy came from, 'built-in defaults', or ''
    groups: int = 0
    categories: int = 0
    standard_codes: int = 0
    codes_mapped: int = 0
    codes_unmatched: int = 0    # unmapped source codes no other property maps
    two_level: bool = False     # category -> standard code: `groups` counts the categories

    @property
    def changed(self) -> bool:
        return bool(self.groups or self.categories or self.standard_codes or self.codes_mapped)

    def summary(self) -> str:
        parts = []
        if self.template:
            levels = (f'{self.groups} categories' if self.two_level else f'{self.groups} groups, {self.categories} categories')
            parts.append(f'hierarchy from {self.template}: {levels}, {self.standard_codes} standard codes')
        if self.codes_mapped:
            parts.append(f'{self.codes_mapped} codes mapped like the other properties')
        if self.codes_unmatched:
            parts.append(f'{self.codes_unmatched} still unmapped')
        return f'{self.domain}: ' + ('; '.join(parts) if parts else 'nothing to do')


def hierarchy_domains():
    return [d for d in DOMAINS if d.mapping_model is not None]


def _peers(target):
    return Property.objects.filter(organization_id=target.organization_id).exclude(pk=target.pk)


SOURCES = ('peers', 'property', 'standard')


def _standard_master(domain, target):
    """The Standard organization's master property, when it has this domain and is not the target."""
    from apps.settings.mappings.services.standard_org import standard_property

    master = standard_property()
    if master is None or master.pk == target.pk:
        return None
    return master if domain.mapping_model.objects.filter(property=master).exists() else None


def _ranked_peers(domain, target, template=None):
    """
    Properties of the organization with standard codes in this domain, in priority order:
    the explicit template, then the organization's standard mapping property, then the rest
    best-mapped first, and last the Standard organization's master property. The first one
    supplies the hierarchy; all of them vote on code mappings.
    """
    ranked = _org_peers(domain, target, template)
    master = _standard_master(domain, target)
    if master is not None and master.pk not in {p.pk for p in ranked}:
        ranked.append(master)
    return ranked


def _standard_org_properties(org):
    """The properties an organization's standard organization offers, its own standard first: USALI Standard gives
    its master property; a sister organization its standard mapping property, then all its other properties."""
    from apps.settings.mappings.services.standard_org import standard_codes, standard_property

    std = getattr(org, 'standard_organization', None)
    if std is None or std.pk == org.pk:
        return []
    if std.code == standard_codes()[0]:
        master = standard_property()
        return [master] if master else []
    props = list(std.properties.all())
    props.sort(key=lambda p: p.pk != std.mapping_template_id)
    return props


def _org_peers(domain, target, template=None):
    """Candidates in order: the explicit template, the organization's own standard property, the properties of its
    standard organization (USALI Standard or a sister organization), then its own properties; within each tier the
    best-mapped first."""
    org = target.organization
    own = list(_peers(target))
    standard = [p for p in _standard_org_properties(org) if p.pk != target.pk]
    preferred = [p.pk for p in (template, getattr(org, 'mapping_template', None)) if p is not None]
    peers, seen = [], set()
    for p in [x for x in (template, getattr(org, 'mapping_template', None)) if x is not None] + standard + own:
        if p.pk != target.pk and p.pk not in seen:
            seen.add(p.pk)
            peers.append(p)
    if not peers:
        return []
    standard_counts = dict(
        domain.mapping_model.objects.filter(property__in=peers).values_list('property').annotate(n=Count('id'))
    )
    mapped_counts = {}
    if domain.detail_model is not None and 'mapping' in {f.name for f in domain.detail_model._meta.fields}:
        mapped_counts = dict(
            domain.detail_model.objects.filter(property__in=peers, mapping__isnull=False)
            .values_list('property').annotate(n=Count('id'))
        )
    standard_ids = {p.pk for p in standard}
    ranked = [p for p in peers if standard_counts.get(p.pk)]
    ranked.sort(key=lambda p: (
        preferred.index(p.pk) if p.pk in preferred else len(preferred),
        0 if p.pk in standard_ids else 1,
        -mapped_counts.get(p.pk, 0), -standard_counts.get(p.pk, 0), p.pk,
    ))
    return ranked


def _seed_builtin(domain, target, user):
    """Built-in default hierarchy for a domain, if the seed registry has one for its models."""
    from apps.settings.mappings.services.default_registry import DEFAULT_SEED_REGISTRY
    from apps.settings.mappings.services.defaults import seed_default_domain_for_property

    for seed_key, item in DEFAULT_SEED_REGISTRY.items():
        plan_mapping = getattr(item.plan, 'mapping', None)
        if plan_mapping is not None and plan_mapping.model is domain.mapping_model:
            seed_default_domain_for_property(property_obj=target, domain_key=seed_key, actor=user)
            return True
    return False


def _counts(domain, target):
    def n(model):
        return model.objects.filter(property=target).count() if model is not None else 0
    return n(domain.group_model), n(domain.category_model), n(domain.mapping_model)


def _copy_hierarchy(domain, target, ranked, user, result):
    if domain.mapping_model.objects.filter(property=target).exists():
        return
    before = _counts(domain, target)
    if ranked:
        MappingCopyService(
            domain_key=domain.key, source_property=ranked[0], target_property=target,
            copy_groups=True, copy_categories=True, copy_mappings=domain.key not in STRUCTURE_ONLY,
            copy_details=False, mode='skip', user=user,
        ).execute()
        result.template = ranked[0].resort or ranked[0].code
        if domain.key in CALENDAR_DOMAINS:   # the dates come with the calendar
            copy_occurrences(domain.key, ranked[0], target)
    elif domain.key not in STRUCTURE_ONLY and _seed_builtin(domain, target, user):
        result.template = 'built-in defaults'
        if domain.key in CALENDAR_DOMAINS:
            seed_occurrences(domain.key, target, user)
    after = _counts(domain, target)
    result.groups, result.categories, result.standard_codes = (a - b for a, b in zip(after, before))


def _map_codes(domain, target, ranked, result):
    detail_model = domain.detail_model
    if detail_model is None or domain.key in STRUCTURE_ONLY or not ranked:
        return
    if 'mapping' not in {f.name for f in detail_model._meta.fields}:
        return
    unmapped = list(detail_model.objects.filter(property=target, mapping__isnull=True))
    if not unmapped:
        return
    targets_by_code = dict(domain.mapping_model.objects.filter(property=target).values_list('code', 'id'))
    rank = {p.pk: i for i, p in enumerate(ranked)}
    resort = {p.pk: p.resort or p.code for p in ranked}
    votes = defaultdict(list)  # source code -> [(standard code, property id)]
    rows = (detail_model.objects
            .filter(property__in=ranked, code__in=[d.code for d in unmapped], mapping__isnull=False)
            .values_list('code', 'mapping__code', 'property_id'))
    for code, standard, prop_id in rows:
        votes[code].append((standard, prop_id))

    changed = []
    for detail in unmapped:
        ballots = votes.get(detail.code)
        if not ballots:
            result.codes_unmatched += 1
            continue
        tally = Counter(standard for standard, _ in ballots)
        best = min(tally, key=lambda s: (-tally[s], min(rank[p] for st, p in ballots if st == s)))
        mapping_id = targets_by_code.get(best)
        if mapping_id is None:
            result.codes_unmatched += 1
            continue
        detail.mapping_id = mapping_id
        detail.metadata = {**(detail.metadata or {}), 'auto_mapped': {
            'standard_code': best,
            'from': sorted(resort[p] for st, p in ballots if st == best),
            'agreement': f'{tally[best]} of {len(ballots)}',
        }}
        changed.append(detail)
    detail_model.objects.bulk_update(changed, ['mapping', 'metadata'], batch_size=1000)
    result.codes_mapped = len(changed)


@transaction.atomic
def apply_standard_mappings(target, *, template=None, domain_keys=None, user=None, dry_run=False,
                            source='peers') -> list[StandardizeResult]:
    """Copy a hierarchy (when missing) and map unmapped codes; `source` says where from (see the module doc)."""
    if source not in SOURCES:
        raise ValueError(f'Unknown mapping source {source!r}.')
    if source == 'property' and (template is None or template.pk == target.pk):
        raise ValueError('Choose the property to copy the mappings from.')
    results = []
    for domain in hierarchy_domains():
        if domain_keys and domain.key not in domain_keys:
            continue
        result = StandardizeResult(domain.key, target.resort or target.code, two_level=domain.two_level)
        if source == 'property':
            has = domain.mapping_model.objects.filter(property=template).exists()
            ranked = [template] if has else []
            if has:
                _copy_hierarchy(domain, target, ranked, user, result)
            _map_codes(domain, target, ranked, result)
        else:
            ranked = _ranked_peers(domain, target, template)
            if source == 'standard':
                master = _standard_master(domain, target)
                _copy_hierarchy(domain, target, [master] if master else [], user, result)
            else:
                _copy_hierarchy(domain, target, ranked, user, result)
            _map_codes(domain, target, ranked, result)
        results.append(result)
    if dry_run:
        transaction.set_rollback(True)
    return results


def onboard_property(target, *, user=None, source='peers', template=None,
                     domain_keys=None) -> tuple[list, list[StandardizeResult]]:
    """
    For a new property: sync its codes from the database, then give it mappings. `source` is
    peers / property / standard (see apply_standard_mappings) or 'none' (codes only, no hierarchy);
    `domain_keys` limits the domains (None = all).
    """
    from apps.properties.core.attributes import ensure_standard_attributes
    from apps.settings.mappings.services.opera_sync import sync_property

    ensure_standard_attributes(target.organization)   # the attribute fields the new property is filled in with
    sync_results = sync_property(target, user=user) if target.resort else []
    if source == 'none':
        return sync_results, []
    return sync_results, apply_standard_mappings(target, user=user, source=source, template=template, domain_keys=domain_keys)


def summarize(results: list[StandardizeResult]) -> str:
    copied = sum(1 for r in results if r.template)
    mapped = sum(r.codes_mapped for r in results)
    sources = sorted({r.template for r in results if r.template})
    origin = f' (from {", ".join(sources)})' if sources else ''
    return (f'standard hierarchy added in {copied} domain{"s" if copied != 1 else ""}{origin}, '
            f'{mapped} codes mapped like your other properties')
