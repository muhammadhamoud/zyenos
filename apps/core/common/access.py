from __future__ import annotations

from typing import Iterable

from django.db.models import QuerySet

from apps.usermanagement.roles.services import (
    ROLE_ADMIN,
    ROLE_MANAGER,
    ROLE_MERCHANT_OWNER,
    ROLE_OPERATOR,
    ROLE_VIEWER,
    ROLE_PRIORITY,
)


ALL_ROLE_NAMES = [ROLE_ADMIN, ROLE_MANAGER, ROLE_OPERATOR, ROLE_MERCHANT_OWNER, ROLE_VIEWER]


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


def user_is_admin(user) -> bool:
    return user_has_role(user, ROLE_ADMIN)


def can_manage_users(user) -> bool:
    return user_is_admin(user) or user_has_role(user, ROLE_MANAGER)


def can_manage_mappings(user) -> bool:
    return user_is_admin(user) or user_has_role(user, ROLE_MANAGER)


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

    if user_is_admin(user):
        return _get_cached_user_attr(
            user,
            '_cached_active_property_ids',
            lambda: list(Property.objects.filter(is_active=True).values_list('id', flat=True)),
        )
    return _get_cached_user_attr(
        user,
        '_cached_assigned_property_ids',
        lambda: list(
            user.property_assignments.filter(is_active=True, property__is_active=True).values_list('property_id', flat=True)
        ),
    )


def get_accessible_properties(user):
    from apps.properties.core.models import Property

    if not getattr(user, 'is_authenticated', False):
        return Property.objects.none()
    if user_is_admin(user):
        return _get_cached_user_attr(
            user,
            '_cached_accessible_properties',
            lambda: Property.objects.filter(is_active=True).select_related('organization'),
        )
    return _get_cached_user_attr(
        user,
        '_cached_accessible_properties',
        lambda: Property.objects.filter(assignments__user=user, assignments__is_active=True, is_active=True)
        .select_related('organization')
        .distinct(),
    )


def filter_queryset_for_user(qs: QuerySet, user, property_lookup: str = 'property') -> QuerySet:
    if user_is_admin(user):
        return qs
    property_ids = get_user_property_ids(user)
    if not property_ids:
        return qs.none()
    return qs.filter(**{f'{property_lookup}__in': property_ids}).distinct()


def get_current_property(request, user=None, properties_qs=None):
    user = user or getattr(request, 'user', None)
    if not getattr(user, 'is_authenticated', False):
        return None
    properties_qs = properties_qs or get_accessible_properties(user)
    current_property_id = request.session.get('current_property_id')
    if current_property_id:
        current = properties_qs.filter(id=current_property_id).first()
        if current:
            return current
    current = properties_qs.first()
    if current:
        request.session['current_property_id'] = current.id
    return current


def assignable_role_names(actor) -> list[str]:
    if user_is_admin(actor):
        return ALL_ROLE_NAMES
    if user_has_role(actor, ROLE_MANAGER):
        return [ROLE_OPERATOR, ROLE_MERCHANT_OWNER, ROLE_VIEWER]
    return []


def actor_highest_role(actor) -> str:
    if not getattr(actor, 'is_authenticated', False):
        return ''
    if actor.is_superuser:
        return ROLE_ADMIN
    return _get_cached_user_attr(
        actor,
        '_cached_highest_role',
        lambda: max(user_group_names(actor), key=lambda name: ROLE_PRIORITY.get(name, 0)) if user_group_names(actor) else ROLE_VIEWER,
    )



from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.http import HttpResponseForbidden


class SuperuserRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    def test_func(self):
        return self.request.user.is_superuser

    def handle_no_permission(self):
        if not self.request.user.is_authenticated:
            from django.contrib.auth.views import redirect_to_login
            return redirect_to_login(self.request.get_full_path(), login_url="login")
        return HttpResponseForbidden("You do not have permission to access this page.")
