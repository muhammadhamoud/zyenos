"""
What a budget can be entered against, per property, and who may do what.

Segments "at hand": the property's active standard segments (Segmentation mapping) that have at
least one Opera market code mapped to them. On top of those every property has four extra lines that
carry one signed amount and adjust total revenue: service charges, adjustment, rebate and hedge.
"""

from __future__ import annotations

from django.db.models import Exists, OuterRef

from apps.core.common.access import get_accessible_properties, user_has_any_role, user_is_admin
from apps.planning.budget.models import BudgetLine, BudgetVersion
from apps.usermanagement.roles.services import ROLE_ADMIN, ROLE_MANAGER, ROLE_OWNER

L = BudgetLine.LineType

# Code in the template -> line type. Shown after the segments, in this order.
EXTRA_CODES = {
    'SERVICE_CHARGE': L.SERVICE_CHARGE,
    'ADJUSTMENT': L.ADJUSTMENT,
    'REBATE': L.REBATE,
    'HEDGE': L.HEDGE,
}
EXTRA_LABELS = {L.SERVICE_CHARGE: 'Service charges', L.ADJUSTMENT: 'Adjustment', L.REBATE: 'Rebate', L.HEDGE: 'Hedge'}
# Rooms available (room nights in the period): optional; without it occupancy uses the actual rooms.
CAPACITY_CODE = 'CAPACITY'
CODE_OF_TYPE = {**{v: k for k, v in EXTRA_CODES.items()}, L.CAPACITY: CAPACITY_CODE}


SEGMENT_ORDER = ('category__group__sort_order', 'category__group__name', 'category__sort_order',
                 'category__name', 'sort_order', 'name')


def _segments_query(property_ids):
    from apps.settings.mappings.models.segmentations import SegmentDetail, SegmentMapping
    # "has a mapped market code" as a semi-join (EXISTS), not a join + DISTINCT: one row per segment.
    mapped = SegmentDetail.objects.filter(mapping_id=OuterRef('pk'))
    return (SegmentMapping.objects.filter(property_id__in=property_ids, is_active=True)
            .filter(Exists(mapped)).select_related('category', 'category__group'))


def segments_at_hand(prop):
    """Active standard segments of the property with a mapped Opera market code, in mapping order."""
    return list(_segments_query([prop.pk]).order_by(*SEGMENT_ORDER))


def segments_at_hand_many(props) -> dict[int, list]:
    """segments_at_hand for many properties in one query: {property id: [SegmentMapping, ...]}."""
    ids = [p.pk for p in props]
    out: dict[int, list] = {pk: [] for pk in ids}
    for i in range(0, len(ids), 2000):
        for seg in _segments_query(ids[i:i + 2000]).order_by('property_id', *SEGMENT_ORDER):
            out[seg.property_id].append(seg)
    return out


def segment_counts(props) -> dict[int, int]:
    """Number of segments at hand per property (no rows loaded)."""
    from django.db.models import Count
    ids = [p.pk for p in props]
    counts = dict(_segments_query(ids).order_by().values('property_id').annotate(n=Count('id')).values_list('property_id', 'n'))
    return {pk: counts.get(pk, 0) for pk in ids}


def segment_index(props) -> dict[int, dict[str, object]]:
    """{property id: {segment code: SegmentMapping}} for validating uploads."""
    return {pk: {s.code.upper(): s for s in segs} for pk, segs in segments_at_hand_many(props).items()}


# ---------------------------------------------------------------------- permissions

def can_view_budget(user) -> bool:
    return getattr(user, 'is_authenticated', False)


def can_edit_budget(user) -> bool:
    """Load and change budget figures: Owner, Admin or Manager (on their own properties)."""
    return user_has_any_role(user, [ROLE_OWNER, ROLE_ADMIN, ROLE_MANAGER])


def can_approve_budget(user) -> bool:
    """Approve, lock, unlock, choose the active version and delete older or approved versions: Owner or Admin."""
    return user_is_admin(user)


def visible_versions(user, kind=BudgetVersion.Kind.BUDGET):
    """Versions (of this kind) covering at least one of the user's properties: their organizations' versions,
    and the cluster and property versions of their own clusters and properties."""
    from django.db.models import Q
    acc = get_accessible_properties(user)
    S = BudgetVersion.Scope
    ids = BudgetVersion.objects.filter(kind=kind).filter(
        Q(scope=S.ORGANIZATION, organization_id__in=acc.values('organization_id'))
        | Q(scope=S.CLUSTER, cluster_id__in=acc.values('cluster_id'))
        | Q(scope=S.PROPERTY, single_property_id__in=acc.values('id'))
    ).values('pk')
    return BudgetVersion.objects.filter(pk__in=ids).select_related('organization', 'based_on', 'cluster', 'single_property')


def in_scope(versions, props):
    """Only the versions covering at least one of `props` (the working scope of the property switcher):
    organization versions of their organizations, cluster versions of their clusters, their property versions."""
    from django.db.models import Q
    S = BudgetVersion.Scope
    ids = [p.pk for p in props]
    orgs = {p.organization_id for p in props}
    clusters = {p.cluster_id for p in props if p.cluster_id}
    return versions.filter(Q(scope=S.ORGANIZATION, organization_id__in=orgs)
                           | Q(scope=S.CLUSTER, cluster_id__in=clusters)
                           | Q(scope=S.PROPERTY, single_property_id__in=ids))


def version_properties(user, version):
    """The user's properties that the version covers."""
    return get_accessible_properties(user).filter(pk__in=version.covered_properties().values('pk')).order_by('name')
