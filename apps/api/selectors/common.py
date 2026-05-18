from django.db.models import QuerySet


def active(qs: QuerySet) -> QuerySet:
    return qs.filter(is_active=True) if hasattr(qs.model, 'is_active') else qs


def for_user_properties(qs: QuerySet, user, property_field='property') -> QuerySet:
    if not user.is_authenticated:
        return qs.none()
    if user.is_staff or user.is_superuser:
        return qs
    property_ids = user.property_assignments.filter(is_active=True).values_list('property_id', flat=True)
    return qs.filter(**{f'{property_field}_id__in': property_ids})
