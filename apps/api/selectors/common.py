from django.db.models import QuerySet


def active(qs: QuerySet) -> QuerySet:
    return qs.filter(is_active=True) if hasattr(qs.model, 'is_active') else qs


def for_user_properties(qs: QuerySet, user, property_field='property') -> QuerySet:
    if not user.is_authenticated:
        return qs.none()
    if user.is_superuser:
        return qs
    from apps.core.common.access import get_user_property_ids

    property_ids = get_user_property_ids(user)  # organization, cluster and property grants
    return qs.filter(**{f'{property_field}_id__in': property_ids})
