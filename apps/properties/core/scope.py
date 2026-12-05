"""
The user's working scope: one property, a cluster, a portfolio of properties, or every property
they can access. Stored in the session and chosen from the property switcher in the navbar.

A scope never grants access: its properties are always intersected with
`get_accessible_properties(user)`.
"""

from __future__ import annotations

from dataclasses import dataclass

from django.db.models import Q

from apps.core.common.access import get_accessible_properties, get_current_property, set_current_property
from apps.core.common.http import parse_int
from apps.properties.core.models import Cluster, Portfolio

SCOPE_SESSION_KEY = 'property_scope'
SCOPE_PROPERTY, SCOPE_PORTFOLIO, SCOPE_CLUSTER, SCOPE_ALL = 'property', 'portfolio', 'cluster', 'all'


@dataclass
class PropertyScope:
    kind: str
    label: str
    properties: list
    portfolio: Portfolio | None = None
    cluster: Cluster | None = None

    @property
    def property_ids(self) -> list[int]:
        return [p.id for p in self.properties]

    @property
    def is_single(self) -> bool:
        return self.kind == SCOPE_PROPERTY

    @property
    def value(self) -> str:
        """The switcher's option value for this scope."""
        if self.kind == SCOPE_PORTFOLIO:
            return f'portfolio:{self.portfolio.id}'
        if self.kind == SCOPE_CLUSTER:
            return f'cluster:{self.cluster.id}'
        if self.kind == SCOPE_ALL:
            return SCOPE_ALL
        return f'property:{self.properties[0].id}' if self.properties else ''


def visible_portfolios(user):
    """Portfolios the user owns, plus shared ones in organizations they have a property in."""
    if not getattr(user, 'is_authenticated', False):
        return Portfolio.objects.none()
    org_ids = get_accessible_properties(user).values('organization_id')
    return (
        Portfolio.objects.filter(Q(owner=user) | Q(is_shared=True, organization_id__in=org_ids))
        .select_related('owner')
        .order_by('name')
    )


def _single(request, user, accessible):
    current = get_current_property(request, user, accessible)
    return PropertyScope(SCOPE_PROPERTY, current.name if current else 'No property', [current] if current else [])


def get_scope(request) -> PropertyScope | None:
    user = getattr(request, 'user', None)
    if not getattr(user, 'is_authenticated', False):
        return None
    cached = getattr(request, '_property_scope', None)
    if cached is not None:
        return cached

    accessible = get_accessible_properties(user)
    stored = request.session.get(SCOPE_SESSION_KEY) or {}
    kind = stored.get('kind')
    scope = None
    if kind == SCOPE_ALL:
        scope = PropertyScope(SCOPE_ALL, 'All properties', list(accessible))
    elif kind == SCOPE_PORTFOLIO:
        portfolio = visible_portfolios(user).filter(id=parse_int(stored.get('id'))).first()
        if portfolio:
            members = list(accessible.filter(portfolios=portfolio))
            scope = PropertyScope(SCOPE_PORTFOLIO, portfolio.name, members, portfolio)
    elif kind == SCOPE_CLUSTER:
        cluster = Cluster.objects.select_related('organization').filter(id=parse_int(stored.get('id'))).first()
        members = list(accessible.filter(cluster=cluster)) if cluster else []
        if members:
            scope = PropertyScope(SCOPE_CLUSTER, cluster.name, members, cluster=cluster)
    if scope is None:
        scope = _single(request, user, accessible)
    request._property_scope = scope
    return scope


def set_scope(request, value: str) -> PropertyScope | None:
    """
    Apply a switcher value: 'property:<id>', 'portfolio:<id>' or 'all'.
    Returns the new scope, or None when the value is invalid or not accessible.
    """
    user = request.user
    kind, _, raw_id = (value or '').partition(':')
    if kind == SCOPE_PROPERTY:
        if not set_current_property(request, raw_id):
            return None
        request.session[SCOPE_SESSION_KEY] = {'kind': SCOPE_PROPERTY}
    elif kind == SCOPE_PORTFOLIO:
        portfolio_id = parse_int(raw_id)
        if not portfolio_id or not visible_portfolios(user).filter(id=portfolio_id).exists():
            return None
        request.session[SCOPE_SESSION_KEY] = {'kind': SCOPE_PORTFOLIO, 'id': portfolio_id}
    elif kind == SCOPE_CLUSTER:
        cluster_id = parse_int(raw_id)
        if not cluster_id or not get_accessible_properties(user).filter(cluster_id=cluster_id).exists():
            return None
        request.session[SCOPE_SESSION_KEY] = {'kind': SCOPE_CLUSTER, 'id': cluster_id}
    elif kind == SCOPE_ALL:
        request.session[SCOPE_SESSION_KEY] = {'kind': SCOPE_ALL}
    else:
        return None
    request.__dict__.pop('_property_scope', None)
    return get_scope(request)



LARGE_SCOPE = 200   # a scope above this many properties counts as large (big tables change their sort order)


def visible_clusters(user):
    """Clusters with at least one property the user can access, with that number (n_properties)."""
    from django.db.models import Count
    if not getattr(user, 'is_authenticated', False):
        return Cluster.objects.none()
    ids = get_accessible_properties(user).values('id')
    return (Cluster.objects.filter(properties__id__in=ids)
            .annotate(n_properties=Count('properties', filter=Q(properties__id__in=ids)))
            .select_related('organization').order_by('organization__name', 'name'))
