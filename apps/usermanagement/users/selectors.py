from django.contrib.auth import get_user_model
from django.db.models import Q

from apps.core.common.access import (
    assignable_role_names,
    can_manage_users,
    get_accessible_properties,
    get_user_property_ids,
    user_is_site_owner,
)
from apps.properties.core.models import Cluster, Organization

User = get_user_model()


def get_manageable_users(actor):
    """
    Users the actor may see and edit in the user-management pages and API.

    - site owner (superuser): every user except the superuser account itself;
    - Owner / Admin: users assigned to at least one of the actor's properties and to none
      outside them, so nobody can edit a user who also works for another portfolio;
    - anyone else: nobody. Your own record is edited on the profile page, never here,
      so nobody can change their own role or properties.
    """
    qs = User.objects.prefetch_related(*ACCESS_PREFETCH).order_by('email')
    if not can_manage_users(actor):
        return qs.none()
    qs = qs.exclude(pk=actor.pk)
    if user_is_site_owner(actor):
        return qs  # the site team manages everyone, other site-team members included
    qs = qs.exclude(is_superuser=True)
    property_ids = get_user_property_ids(actor)
    if not property_ids:
        return qs.none()
    # Users whose access (organizations, clusters, properties) lies entirely within the actor's.
    mine = set(property_ids)
    candidates = qs.filter(users_with_access_q(property_ids)).distinct()
    allowed = [u.pk for u in candidates if (theirs := set(get_user_property_ids(u))) and theirs <= mine]
    return qs.filter(pk__in=allowed)


ACCESS_PREFETCH = (
    'groups', 'property_assignments__property', 'organization_assignments__organization', 'cluster_assignments__cluster',
)


def users_with_access_q(property_ids) -> Q:
    """Users granted any of these properties, directly, through their cluster or their organization."""
    from apps.properties.core.models import Property

    props = Property.objects.filter(id__in=list(property_ids))
    return (
        Q(property_assignments__property_id__in=props.values('id'), property_assignments__is_active=True)
        | Q(cluster_assignments__cluster_id__in=props.exclude(cluster_id=None).values('cluster_id'), cluster_assignments__is_active=True)
        | Q(organization_assignments__organization_id__in=props.values('organization_id'), organization_assignments__is_active=True)
    )


def get_assignable_roles(actor):
    return assignable_role_names(actor)


def get_assignable_properties(actor):
    return get_accessible_properties(actor)


def get_assignable_organizations(actor):
    """Whole organizations the actor may hand out: all for the site owner, else the ones they hold themselves."""
    if user_is_site_owner(actor):
        return Organization.objects.filter(is_active=True)
    return Organization.objects.filter(user_access__user=actor, user_access__is_active=True, is_active=True).distinct()


def get_assignable_clusters(actor):
    """Clusters the actor may hand out: every cluster of their organizations plus the clusters they hold."""
    qs = Cluster.objects.filter(is_active=True).select_related('organization')
    if user_is_site_owner(actor):
        return qs
    return qs.filter(
        Q(organization__in=get_assignable_organizations(actor)) | Q(user_access__user=actor, user_access__is_active=True)
    ).distinct()


def access_summary(user) -> list[str]:
    """Readable list of a user's access, e.g. for the welcome e-mail."""
    items = [f'{a.organization.name} (all properties)' for a in user.organization_assignments.all() if a.is_active]
    items += [f'{a.cluster.name} cluster' for a in user.cluster_assignments.all() if a.is_active]
    items += [a.property.name for a in user.property_assignments.all() if a.is_active]
    return items
