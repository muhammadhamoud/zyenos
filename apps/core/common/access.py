from __future__ import annotations

import re
from typing import Iterable

from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.db.models import Q, QuerySet

from apps.core.common.http import parse_int

from apps.usermanagement.roles.services import (
    PROPERTY_ADMIN_ROLES,
    ROLE_NAMES,
    ROLE_PRIORITY,
    ROLE_VIEWER,
    SITE_OWNER_LABEL,
)

# Access model
#   superuser (the site owner, one account): every property, every organisation, the Django
#             admin and platform-wide settings. Never assignable from the portal or the API.
#   Owner / Admin: peers; full rights on their assigned properties, including creating and
#             managing users there (any role except superuser).
#   Manager: mappings and settings on their properties; no user management.
#   Operator / Viewer: read access to their properties.
ALL_ROLE_NAMES = ROLE_NAMES


def _get_cached_user_attr(user, attr_name: str, factory):
    if hasattr(user, attr_name):
        return getattr(user, attr_name)
    value = factory()
    setattr(user, attr_name, value)
    return value


def user_group_names(user) -> list[str]:
    if not getattr(user, 'is_authenticated', False):
        return []
    return _get_cached_user_attr(user, '_cached_group_names', lambda: list(user.groups.values_list('name', flat=True)))


def user_group_name_set(user) -> set[str]:
    if not getattr(user, 'is_authenticated', False):
        return set()
    return _get_cached_user_attr(user, '_cached_group_name_set', lambda: set(user_group_names(user)))


def user_has_role(user, role_name: str) -> bool:
    return getattr(user, 'is_authenticated', False) and (user.is_superuser or role_name in user_group_name_set(user))


def user_has_any_role(user, role_names: Iterable[str]) -> bool:
    role_names = list(role_names)
    if not getattr(user, 'is_authenticated', False):
        return False
    if user.is_superuser:
        return True
    user_roles = user_group_name_set(user)
    return any(role_name in user_roles for role_name in role_names)


def role_list_q(field: str, user) -> Q:
    """
    Q for a comma-separated role-name field (e.g. "Manager, Viewer"): empty means everyone,
    otherwise the user must hold one of the listed roles. Resolved in SQL.
    """
    q = Q(**{field: ''})
    roles = sorted(user_group_name_set(user))
    if roles:
        pattern = r'(^|,)\s*(' + '|'.join(re.escape(role) for role in roles) + r')\s*(,|$)'
        q |= Q(**{f'{field}__iregex': pattern})
    return q


def user_is_site_owner(user) -> bool:
    """The superuser: the only account with platform-wide (all properties) access."""
    return bool(getattr(user, 'is_authenticated', False) and user.is_active and user.is_superuser)


def user_is_admin(user) -> bool:
    """Owner or Admin role (or the site owner). Always limited to the user's own properties."""
    return user_has_any_role(user, PROPERTY_ADMIN_ROLES)


def can_manage_users(user) -> bool:
    return user_is_admin(user)


def can_manage_mappings(user) -> bool:
    """Every change in the portal's settings (mappings, properties, attributes): Owner, Admin or the site team.
    Manager, Operator and Viewer can look but not change."""
    return user_is_admin(user)


def can_view_dashboard(user) -> bool:
    return getattr(user, 'is_authenticated', False)


def can_view_reports(user) -> bool:
    return getattr(user, 'is_authenticated', False) and (
        user_is_admin(user)
        or user.has_perm('propertycore.view_reports')
        or user_has_any_role(user, ALL_ROLE_NAMES)
    )


def can_view_dataops(user) -> bool:
    return getattr(user, 'is_authenticated', False) and (
        user_is_admin(user)
        or user.has_perm('propertycore.view_dataops')
        or user_has_any_role(user, ALL_ROLE_NAMES)
    )


def can_download_files(user) -> bool:
    return can_view_dataops(user) and (
        user_is_admin(user) or user.has_perm('dataopsfiles.download_filerecord')
    )


def can_view_mappings(user) -> bool:
    return getattr(user, 'is_authenticated', False) and (
        can_manage_mappings(user) or user_has_any_role(user, ALL_ROLE_NAMES)
    )


def get_user_property_ids(user) -> list[int]:
    if not getattr(user, 'is_authenticated', False):
        return []
    from apps.properties.core.models import Property

    if user_is_site_owner(user):
        return _get_cached_user_attr(
            user,
            '_cached_active_property_ids',
            lambda: list(Property.objects.filter(is_active=True).values_list('id', flat=True)),
        )
    return _get_cached_user_attr(
        user,
        '_cached_assigned_property_ids',
        lambda: list(
            Property.objects.filter(granted_properties_q(user), is_active=True).values_list('id', flat=True).distinct()
        ),
    )


def granted_properties_q(user) -> Q:
    """
    Properties a user is granted, on three levels: a whole organization (every property, also
    ones added later), a cluster (every property in it), or single properties.
    """
    return (
        Q(assignments__user=user, assignments__is_active=True)
        | Q(organization__user_access__user=user, organization__user_access__is_active=True)
        | Q(cluster__user_access__user=user, cluster__user_access__is_active=True)
    )


def get_accessible_properties(user):
    from apps.properties.core.models import Property

    if not getattr(user, 'is_authenticated', False):
        return Property.objects.none()
    if user_is_site_owner(user):
        return _get_cached_user_attr(
            user,
            '_cached_accessible_properties',
            lambda: Property.objects.filter(is_active=True).select_related('organization', 'cluster'),
        )
    return _get_cached_user_attr(
        user,
        '_cached_accessible_properties',
        lambda: Property.objects.filter(id__in=get_user_property_ids(user)).select_related('organization', 'cluster'),
    )


def filter_queryset_for_user(qs: QuerySet, user, property_lookup: str = 'property') -> QuerySet:
    if user_is_site_owner(user):
        return qs
    property_ids = get_user_property_ids(user)
    if not property_ids:
        return qs.none()
    return qs.filter(**{f'{property_lookup}__in': property_ids})


CURRENT_PROPERTY_SESSION_KEY = 'current_property_id'


def get_current_property(request, user=None, properties_qs=None):
    """The user's active property (session), falling back to their first accessible one."""
    user = user or getattr(request, 'user', None)
    if not getattr(user, 'is_authenticated', False):
        return None
    cached = getattr(request, '_current_property', None)
    if cached is not None:
        return cached
    if properties_qs is None:
        properties_qs = get_accessible_properties(user)
    current = None
    current_id = parse_int(request.session.get(CURRENT_PROPERTY_SESSION_KEY))
    if current_id:
        current = properties_qs.filter(id=current_id).first()
    if current is None:
        current = properties_qs.first()
        if current:
            request.session[CURRENT_PROPERTY_SESSION_KEY] = current.id
    request._current_property = current
    return current


def set_current_property(request, property_id):
    """Make `property_id` the active property if the user may access it; returns it or None."""
    property_id = parse_int(property_id)
    if not property_id or not getattr(request.user, 'is_authenticated', False):
        return None
    property_obj = get_accessible_properties(request.user).filter(id=property_id).first()
    if property_obj:
        request.session[CURRENT_PROPERTY_SESSION_KEY] = property_obj.id
        request._current_property = property_obj
    return property_obj


def assignable_role_names(actor) -> list[str]:
    """Owner and Admin may give any role (each other's included); superuser is never a choice."""
    return list(ROLE_NAMES) if user_is_admin(actor) else []


def actor_highest_role(actor) -> str:
    if not getattr(actor, 'is_authenticated', False):
        return ''
    if actor.is_superuser:
        return SITE_OWNER_LABEL
    return _get_cached_user_attr(
        actor,
        '_cached_highest_role',
        lambda: max(user_group_names(actor), key=lambda name: ROLE_PRIORITY.get(name, 0)) if user_group_names(actor) else ROLE_VIEWER,
    )



def deny_access(request, message: str = 'You do not have permission to open this page.'):
    """
    One way to refuse a page: signed-out visitors go to the login page (and come back after),
    signed-in users get the themed 403 page (templates/403.html) with `message`.
    """
    if not getattr(request.user, 'is_authenticated', False):
        return redirect_to_login(request.get_full_path(), login_url='login')
    raise PermissionDenied(message)


class SuperuserRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    def test_func(self):
        return user_is_site_owner(self.request.user)

    def handle_no_permission(self):
        return deny_access(self.request, 'Only the site owner can open this page.')
