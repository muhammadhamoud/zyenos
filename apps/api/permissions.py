from rest_framework.permissions import BasePermission, SAFE_METHODS


class IsAdminOrReadOnly(BasePermission):
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return request.user and request.user.is_authenticated
        return bool(request.user and request.user.is_staff)


class IsSelfOrStaff(BasePermission):
    def has_object_permission(self, request, view, obj):
        return bool(request.user and request.user.is_authenticated and (request.user.is_staff or obj == request.user))


class HasPropertyAccess(BasePermission):
    """Object-level guard for models with a direct `property` attribute."""

    def has_object_permission(self, request, view, obj):
        if request.user.is_staff or request.user.is_superuser:
            return True
        prop = getattr(obj, 'property', None)
        if prop is None:
            return True
        return request.user.property_assignments.filter(property=prop, is_active=True).exists()
