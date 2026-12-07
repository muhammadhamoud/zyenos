"""
What a signed contract opens, and who on the customer's side sees billing.

Report access: a live (active) contract switches on its plans' report groups and single reports for the properties on
it (a line without a property = every property of the organization, also ones added later). Suspending or ending a
contract switches off only what no other active contract still gives; groups the site team ticked by hand on
*Subscriptions* without a contract are left alone unless a contract covered them. Access itself stays decided by the
Power BI subscription rows (apps/powerbi/embedded/subscriptions.py, selectors.py).

Billing visibility (customers): Owners and Admins holding the whole organization see its contracts and every invoice;
Owners and Admins of a property see that property's invoices. The site team sees everything.
"""

from __future__ import annotations

from django.db.models import Q
from django.utils import timezone

from .models import Contract, ContractLine, Invoice


def _targets(contract: Contract):
    """{(property_id or None): (group ids, report ids)} for a contract's lines that are running today."""
    today = timezone.localdate()
    out: dict = {}
    for line in contract.lines.filter(is_active=True).select_related('plan').prefetch_related('plan__items'):
        if line.ends_on and line.ends_on < today:
            continue
        groups, reports = out.setdefault(line.property_id, (set(), set()))
        for item in line.plan.items.all():
            if item.report_group_id:
                groups.add(item.report_group_id)
            else:
                reports.add(item.report_id)
    return out


def _property_ids(contract: Contract, prop_id):
    if prop_id is not None:
        return [prop_id]
    return list(contract.organization.properties.values_list('pk', flat=True))


def granted_by_live(organization_id, exclude_contract_id=None):
    """{property_id: (group ids, report ids)} that the organization's active contracts give."""
    out: dict = {}
    contracts = Contract.objects.filter(organization_id=organization_id, status=Contract.Status.ACTIVE)
    if exclude_contract_id:
        contracts = contracts.exclude(pk=exclude_contract_id)
    for c in contracts:
        for prop_id, (groups, reports) in _targets(c).items():
            for pid in _property_ids(c, prop_id):
                g, r = out.setdefault(pid, (set(), set()))
                g |= groups
                r |= reports
    return out


def apply_contract(contract: Contract) -> None:
    """Switch on everything an active contract gives."""
    if contract.status != Contract.Status.ACTIVE:
        return
    from apps.powerbi.embedded import subscriptions
    from apps.powerbi.embedded.models import OrganizationReportGroupSubscription, PowerBIReport, ReportGroup
    from apps.properties.core.models import Property
    for prop_id, (groups, reports) in _targets(contract).items():
        if prop_id is None:   # the whole organization: also properties added later (organization subscription)
            for g in ReportGroup.objects.filter(pk__in=groups):
                if not OrganizationReportGroupSubscription.objects.filter(
                        organization=contract.organization, report_group=g, is_active=True).exists():
                    subscriptions.set_organization(contract.organization, g, True)
        for prop in Property.objects.filter(pk__in=_property_ids(contract, prop_id)):
            for g in ReportGroup.objects.filter(pk__in=groups):
                subscriptions.set_property(prop, g, True)
            for r in PowerBIReport.objects.filter(pk__in=reports):
                subscriptions.set_property_report(prop, r, True)


def revoke_contract(contract: Contract) -> None:
    """Switch off what this contract gave, unless another active contract of the organization still gives it."""
    from apps.powerbi.embedded import subscriptions
    from apps.powerbi.embedded.models import OrganizationReportGroupSubscription, PowerBIReport, ReportGroup
    from apps.properties.core.models import Property
    keep = granted_by_live(contract.organization_id, exclude_contract_id=contract.pk)
    every: dict = {}
    for line in contract.lines.select_related('plan').prefetch_related('plan__items'):
        groups, reports = every.setdefault(line.property_id, (set(), set()))
        for item in line.plan.items.all():
            (groups if item.report_group_id else reports).add(item.report_group_id or item.report_id)
    org_keep_groups = set()
    for c in Contract.objects.filter(organization_id=contract.organization_id, status=Contract.Status.ACTIVE).exclude(pk=contract.pk):
        org_keep_groups |= _targets(c).get(None, (set(), set()))[0]
    for prop_id, (groups, reports) in every.items():
        if prop_id is None:
            for g in ReportGroup.objects.filter(pk__in=groups - org_keep_groups):
                if OrganizationReportGroupSubscription.objects.filter(
                        organization=contract.organization, report_group=g, is_active=True).exists():
                    subscriptions.set_organization(contract.organization, g, False)
        for prop in Property.objects.filter(pk__in=_property_ids(contract, prop_id)):
            kg, kr = keep.get(prop.pk, (set(), set()))
            for g in ReportGroup.objects.filter(pk__in=groups - kg):
                subscriptions.set_property(prop, g, False)
            for r in PowerBIReport.objects.filter(pk__in=reports - kr):
                subscriptions.set_property_report(prop, r, False)


def sync_contract(contract: Contract) -> None:
    """After a line ended: switch off what it gave (unless still given), then on what is still running."""
    if contract.status == Contract.Status.ACTIVE:
        revoke_contract(contract)
        apply_contract(contract)


def grant_new_property(property_obj) -> None:
    """A property just created gets the single reports of its organization's organization-wide contract lines (the
    groups come with the organization subscription already)."""
    from apps.powerbi.embedded import subscriptions
    from apps.powerbi.embedded.models import PowerBIReport
    lines = ContractLine.objects.filter(contract__organization_id=property_obj.organization_id,
                                        contract__status=Contract.Status.ACTIVE, property__isnull=True, is_active=True)
    reports = set()
    for line in lines.prefetch_related('plan__items'):
        reports |= {i.report_id for i in line.plan.items.all() if i.report_id}
    for r in PowerBIReport.objects.filter(pk__in=reports):
        subscriptions.set_property_report(property_obj, r, True)


# ---------------------------------------------------------------------------------------------- customers
def billing_scope(user):
    """(organization ids held whole, property ids) whose billing this user may see; None = everything."""
    from apps.core.common.access import get_user_property_ids, user_is_admin, user_is_site_owner
    if user_is_site_owner(user):
        return None
    if not user_is_admin(user):
        return set(), set()
    from apps.usermanagement.users.models import UserOrganizationAccess
    orgs = set(UserOrganizationAccess.objects.filter(user=user, is_active=True).values_list('organization_id', flat=True))
    return orgs, set(get_user_property_ids(user))


def can_view_billing(user) -> bool:
    scope = billing_scope(user)
    return scope is None or bool(scope[0] or scope[1])


def visible_invoices(user):
    qs = Invoice.objects.exclude(status=Invoice.Status.DRAFT)
    scope = billing_scope(user)
    if scope is None:
        return qs
    orgs, props = scope
    return qs.filter(Q(organization_id__in=orgs) | Q(property_id__in=props, property__isnull=False))


def visible_contracts(user):
    qs = Contract.objects.exclude(status__in=[Contract.Status.DRAFT, Contract.Status.CANCELLED])
    scope = billing_scope(user)
    return qs if scope is None else qs.filter(organization_id__in=scope[0])


def recipients(organization, property_obj=None):
    """Active Owners and Admins who should hear about billing: the organization's (held whole), and the property's."""
    from apps.core.common.access import PROPERTY_ADMIN_ROLES
    from apps.usermanagement.users.models import User
    q = Q(organization_assignments__organization=organization, organization_assignments__is_active=True)
    if property_obj is not None:
        q |= Q(property_assignments__property=property_obj, property_assignments__is_active=True)
    return list(User.objects.filter(q, is_active=True, is_superuser=False, groups__name__in=PROPERTY_ADMIN_ROLES).distinct())
