"""
Who sees which report. Reports belong to properties, not to users:

1. Subscription: a property subscribes to report groups (PropertyReportGroupSubscription, set on the
   property page), and may hold single reports (PropertyReportSubscription, given by a finance plan that sells one
   report). Only active rows inside starts_on / ends_on count.
2. A user sees the reports of the groups subscribed by the properties they can access (organization,
   cluster or property grant). Pages pass the working scope (`scope_property_ids(request)`), so the
   list follows the property / portfolio chosen in the header.
3. Role: the report's allowed_roles is empty or lists one of the user's roles.
4. Ribbon groups (visibility_flags 'ribbon', e.g. Strategies & Activities) need no subscription: everyone with
   reports and a property in scope sees them, as a button on the Report Groups page.

The site team sees every report while working on all properties.
"""

from django.db.models import Count, Q
from django.utils import timezone

from apps.core.common.access import (
    can_view_reports,
    get_accessible_properties,
    role_list_q,
    user_is_site_owner,
)
from apps.powerbi.embedded.models import (PowerBIReport, PropertyReportGroupSubscription, PropertyReportSubscription,
                                          ReportGroup)


def current_q(today=None) -> Q:
    """Active subscription rows whose date window contains today."""
    today = today or timezone.localdate()
    return (Q(is_active=True) & (Q(starts_on__isnull=True) | Q(starts_on__lte=today))
            & (Q(ends_on__isnull=True) | Q(ends_on__gte=today)))


def subscribed_group_ids(properties) -> set[int]:
    """Report groups currently subscribed by these properties."""
    return set(PropertyReportGroupSubscription.objects.filter(current_q(), property__in=properties)
               .values_list('report_group_id', flat=True))


def subscribed_report_ids(properties) -> set[int]:
    """Single reports currently subscribed by these properties (outside their group subscriptions)."""
    return set(PropertyReportSubscription.objects.filter(current_q(), property__in=properties)
               .values_list('report_id', flat=True))


def scope_property_ids(request):
    """Property ids of the header's working scope, or None (= no limit) for the site team on all properties."""
    from apps.properties.core.scope import SCOPE_ALL, get_scope
    scope = get_scope(request)
    if scope is None:
        return []
    if scope.kind == SCOPE_ALL and user_is_site_owner(request.user):
        return None
    return [p.id for p in scope.properties]


def get_accessible_reports(user, group=None, property_ids=None):
    """`property_ids`: limit to reports these properties subscribe to (the working scope); None = all the user's."""
    if not getattr(user, 'is_authenticated', False) or not can_view_reports(user):
        return PowerBIReport.objects.none()
    queryset = (
        PowerBIReport.objects.filter(is_active=True, report_group__is_active=True)
        .select_related('report_group')
        .order_by('report_group__sort_order', 'sort_order', 'name')
    )
    if group is not None:
        queryset = queryset.filter(report_group=group)
    site_team = user_is_site_owner(user)
    if site_team and property_ids is None:
        return queryset
    properties = get_accessible_properties(user)
    if property_ids is not None:
        properties = properties.filter(id__in=list(property_ids))
    # Ribbon groups (e.g. Strategies & Activities: the team's own working reports) need no subscription, only a
    # property in scope. Every other group is seen through its property subscriptions.
    open_q = Q(report_group__visibility_flags__contains='ribbon') if properties.exists() else Q(pk__in=[])
    queryset = queryset.filter(Q(report_group_id__in=subscribed_group_ids(properties))
                               | Q(pk__in=subscribed_report_ids(properties)) | open_q)
    return queryset if site_team else queryset.filter(role_list_q('allowed_roles', user))


def get_accessible_report_groups(user, property_ids=None):
    """Groups with at least one report the user may open; `visible_reports` = how many."""
    if not getattr(user, 'is_authenticated', False) or not can_view_reports(user):
        return ReportGroup.objects.none()
    reports = get_accessible_reports(user, property_ids=property_ids)
    return (ReportGroup.objects.filter(is_active=True, reports__in=reports)
            .annotate(visible_reports=Count('reports', distinct=True))
            .prefetch_related('reports').order_by('sort_order', 'name'))


def user_can_view_report(user, report, property_ids=None):
    return get_accessible_reports(user, property_ids=property_ids).filter(pk=report.pk).exists()
