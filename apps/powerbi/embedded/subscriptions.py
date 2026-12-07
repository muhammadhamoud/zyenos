"""
Report group subscriptions, managed by the site team (Angular /app/subscriptions, apps/api/app/report_admin.py).

Access is always decided by the property rows (PropertyReportGroupSubscription, selectors.current_q):

- A property row switched on: the property's users see the group's reports. Switched off: left out (e.g. that
  property doesn't pay), even when its organization subscribes.
- An organization subscription (OrganizationReportGroupSubscription) switches the group on for every property of
  the organization that has no row yet, and properties added later get it too (signals.property_created).
  Rows switched off by hand stay off: they were left out on purpose. Ending the organization's subscription switches
  the group off for all its properties.

Every change bumps the Reports menu cache (bulk writes send no signals).
"""

from __future__ import annotations

from django.db import transaction

from apps.powerbi.embedded import menu_cache
from apps.powerbi.embedded.models import OrganizationReportGroupSubscription, PropertyReportGroupSubscription


def set_property(property_obj, group, on: bool) -> None:
    """Switch one property's access to one report group on or off (dates and notes are kept)."""
    row, created = PropertyReportGroupSubscription.objects.get_or_create(
        property=property_obj, report_group=group, defaults={'is_active': on})
    if not created and row.is_active != on:
        row.is_active = on
        row.save(update_fields=['is_active', 'updated_at'])
    menu_cache.bump()


@transaction.atomic
def set_organization(organization, group, on: bool) -> dict:
    """Subscribe an organization to a report group (its properties without a row get it; those left out stay out),
    or end it (every property of the organization loses it). Returns {'added', 'removed', 'left_out'}."""
    sub, _ = OrganizationReportGroupSubscription.objects.get_or_create(
        organization=organization, report_group=group, defaults={'is_active': on})
    if sub.is_active != on:
        sub.is_active = on
        sub.save(update_fields=['is_active', 'updated_at'])
    rows = PropertyReportGroupSubscription.objects.filter(report_group=group, property__organization=organization)
    out = {'added': 0, 'removed': 0, 'left_out': 0}
    if on:
        have = set(rows.values_list('property_id', flat=True))
        new = [PropertyReportGroupSubscription(property_id=pk, report_group=group, is_active=True)
               for pk in organization.properties.exclude(pk__in=have).values_list('pk', flat=True)]
        PropertyReportGroupSubscription.objects.bulk_create(new, ignore_conflicts=True)
        out['added'] = len(new)
        out['left_out'] = rows.filter(is_active=False).count()
    else:
        out['removed'] = rows.filter(is_active=True).update(is_active=False)
    menu_cache.bump()
    return out


def set_property_report(property_obj, report, on: bool) -> None:
    """Switch one property's access to one single report on or off (finance plans that sell one report)."""
    from apps.powerbi.embedded.models import PropertyReportSubscription
    row, created = PropertyReportSubscription.objects.get_or_create(
        property=property_obj, report=report, defaults={'is_active': on})
    if not created and row.is_active != on:
        row.is_active = on
        row.save(update_fields=['is_active', 'updated_at'])
    menu_cache.bump()


def subscribe_new_property(property_obj) -> int:
    """A property just created gets the report groups its organization subscribes to."""
    groups = list(OrganizationReportGroupSubscription.objects.filter(
        organization_id=property_obj.organization_id, is_active=True).values_list('report_group_id', flat=True))
    if not groups:
        return 0
    PropertyReportGroupSubscription.objects.bulk_create(
        [PropertyReportGroupSubscription(property=property_obj, report_group_id=g, is_active=True) for g in groups],
        ignore_conflicts=True)
    menu_cache.bump()
    return len(groups)


def set_property_all(property_obj, mode: str) -> dict:
    """One property, every report group at once. mode 'all': every group on; 'none': every group off;
    'default': the organization's subscriptions (on where the organization subscribes, off elsewhere), which also
    clears a property left out. Returns {'on': n, 'off': n}."""
    from apps.powerbi.embedded.models import ReportGroup
    groups = list(ReportGroup.objects.values_list('pk', flat=True))
    if mode == 'all':
        wanted = set(groups)
    elif mode == 'none':
        wanted = set()
    elif mode == 'default':
        wanted = set(OrganizationReportGroupSubscription.objects.filter(
            organization_id=property_obj.organization_id, is_active=True).values_list('report_group_id', flat=True))
    else:
        raise ValueError(mode)
    with transaction.atomic():
        rows = {r.report_group_id: r for r in PropertyReportGroupSubscription.objects.filter(property=property_obj)}
        PropertyReportGroupSubscription.objects.bulk_create(
            [PropertyReportGroupSubscription(property=property_obj, report_group_id=g, is_active=True)
             for g in wanted - rows.keys()], ignore_conflicts=True)
        PropertyReportGroupSubscription.objects.filter(property=property_obj, report_group_id__in=wanted).update(is_active=True)
        PropertyReportGroupSubscription.objects.filter(property=property_obj).exclude(report_group_id__in=wanted).update(is_active=False)
    menu_cache.bump()
    return {'on': len(wanted), 'off': len(groups) - len(wanted)}
