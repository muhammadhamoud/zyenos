"""API permissions, built on the same role/property rules as the web UI (apps.core.common.access)."""

from rest_framework.permissions import SAFE_METHODS, BasePermission

from apps.core.common.access import can_manage_users, get_user_property_ids, user_is_site_owner


class IsPlatformAdmin(BasePermission):
    """The site owner (superuser) only: platform-wide data and settings."""

    def has_permission(self, request, view):
        return user_is_site_owner(request.user)


class IsAdminOrReadOnly(BasePermission):
    """Anyone authenticated may read (querysets are property-scoped); only the site owner may write."""

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        return request.method in SAFE_METHODS or user_is_site_owner(request.user)


class CanManageUsersOrSelf(BasePermission):
    """
    List/retrieve/update: owners and admins (within their properties, enforced by the queryset)
    or the user on their own record. Create/delete: user managers only.
    """

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if view.action in {'create', 'destroy'}:
            return can_manage_users(request.user)
        return True

    def has_object_permission(self, request, view, obj):
        return can_manage_users(request.user) or obj == request.user


class HasPropertyAccess(BasePermission):
    """Object-level guard for models with a `property` FK."""

    def has_object_permission(self, request, view, obj):
        if user_is_site_owner(request.user):
            return True
        property_id = getattr(obj, 'property_id', None)
        return property_id is not None and property_id in get_user_property_ids(request.user)
