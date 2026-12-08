"""Demo plans built from the reporting properties are subscribed to now (report groups with an active
PropertyReportGroupSubscription). Groups no property has selected are left out; a group named here that does not
exist, or is not selected anywhere, is skipped.

    Starter        the core: executive view, strategies, pace, forecast
    Commercial     Starter + the commercial groups
    Enterprise     every selected group (monthly and yearly)
    add-ons        one group each, no setup fees (Benchmarking, Owner & Asset, Profitability & Cost)
    Daily Flash    a single report, to show a single-report plan
    per room       Starter and Enterprise priced per room per month (USD 2 and 4), times each property's rooms

Prices are a month, in the billing settings' currency (the yearly plan: invoiced once a year, 12 months a time). Safe to run again: a plan's settings and reports are set again from
the lists below (by code), other plans are left alone.

    python manage.py demo_plans            dry run
    python manage.py demo_plans --commit
"""

from decimal import Decimal as D

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.finance.models import BillingPeriod, BillingSettings, Plan, PlanItem, Pricing
from apps.powerbi.embedded.models import PowerBIReport, PropertyReportGroupSubscription, ReportGroup

STARTER = ['Executive Overview', 'Strategies & Activities', 'Booking Pace & Pickup', 'Forecast & Budget']
COMMERCIAL = STARTER + ['Business Mix', 'Distribution & Channels', 'Accounts & Partners', 'Source Markets',
                        'Pricing Intelligence', 'Rooms & Inventory', 'Groups & Blocks', 'Cancellations & No-Shows',
                        'Demand & Portfolio Share']
ALL = None   # every selected group

# code, name, period, price, setup, integration, trial days, min term, groups, single reports, description, features
# (pricing: per property, unless the code ends in -ROOM)
PLANS = [
    ('STARTER', 'Starter', BillingPeriod.MONTHLY, D('300'), D('750'), D('750'), 14, 12, STARTER, [],
     'The core revenue view for one hotel.',
     'Executive summary and daily flash\nBooking pace and pickup\nForecast and budget tracking\nStrategies and meeting minutes\nEmail support'),
    ('COMMERCIAL', 'Commercial', BillingPeriod.MONTHLY, D('650'), D('750'), D('750'), 14, 12, COMMERCIAL, [],
     'Everything a commercial team needs to price and sell.',
     'Everything in Starter\nSegment, channel and account analysis\nPricing intelligence and rate ladder\nRooms, groups and cancellations\nDemand calendar and portfolio share'),
    ('ENTERPRISE', 'Enterprise', BillingPeriod.MONTHLY, D('1100'), D('750'), D('750'), 0, 12, ALL, [],
     'Every report group our hotels use today.',
     'Everything in Commercial\nBenchmarking and owner reporting\nMarketing, guests and loyalty\nEvents, ancillary and quality\nPriority support'),
    ('ENTERPRISE-Y', 'Enterprise (yearly)', BillingPeriod.ANNUAL, D('916.67'), D('750'), D('750'), 0, 12, ALL, [],
     'Enterprise paid yearly: two months free.',
     'Everything in Enterprise\nOne invoice a year\nTwo months free'),
    ('ADD-BENCH', 'Add-on: Benchmarking', BillingPeriod.MONTHLY, D('150'), D('0'), D('0'), 0, 12, ['Benchmarking'], [],
     'Market share, comp set and fair share reports.', 'Market share and goals\nComp set pace and rate position'),
    ('ADD-OWNER', 'Add-on: Owner & Asset Reporting', BillingPeriod.MONTHLY, D('120'), D('0'), D('0'), 0, 12,
     ['Owner & Asset Reporting'], [], 'The monthly owner pack and scorecard.', 'Owner monthly pack\nOwner scorecard and outlook'),
    ('ADD-PROFIT', 'Add-on: Profitability & Cost', BillingPeriod.MONTHLY, D('180'), D('0'), D('0'), 0, 12,
     ['Profitability & Cost'], [], 'GOP, flow-through and cost per room.', 'GOP and flow-through\nDepartmental P&L and cost watch'),
    ('FLASH', 'Daily Flash only', BillingPeriod.MONTHLY, D('75'), D('0'), D('0'), 0, 6, [], [('Executive Overview', 'Daily Flash')],
     'One report: the daily flash, for a property that only needs yesterday at a glance.', 'Daily flash report'),
    ('STARTER-ROOM', 'Starter (per room)', BillingPeriod.MONTHLY, D('2'), D('750'), D('750'), 14, 12, STARTER, [],
     'Starter priced by hotel size: per room per month.',
     'Everything in Starter\nPrice follows the number of rooms'),
    ('ENTERPRISE-ROOM', 'Enterprise (per room)', BillingPeriod.MONTHLY, D('4'), D('750'), D('750'), 0, 12, ALL, [],
     'Enterprise priced by hotel size: per room per month.',
     'Everything in Enterprise\nPrice follows the number of rooms'),
]


class Command(BaseCommand):
    help = 'Demo plans built from the report groups properties are subscribed to now.'

    def add_arguments(self, parser):
        parser.add_argument('--commit', action='store_true')

    @transaction.atomic
    def handle(self, *args, **opts):
        currency = BillingSettings.get().currency
        selected = ReportGroup.objects.filter(
            pk__in=PropertyReportGroupSubscription.objects.filter(is_active=True).values('report_group')).order_by('sort_order', 'name')
        by_name = {g.name: g for g in selected}
        for i, (code, name, period, price, setup, integ, trial, term, groups, reports, desc, features) in enumerate(PLANS, 1):
            plan, new = Plan.objects.update_or_create(code=code, defaults=dict(
                name=name, billing_months=period, pricing=Pricing.ROOM if code.endswith('-ROOM') else Pricing.PROPERTY, price=price, currency=currency, setup_fee=setup, integration_fee=integ,
                trial_days=trial, min_term_months=term, description=desc, features=features, sort_order=i * 10, is_active=True))
            chosen = list(selected) if groups is ALL else [by_name[g] for g in groups if g in by_name]
            skipped = [] if groups is ALL else [g for g in groups if g not in by_name]
            singles = [r for r in (PowerBIReport.objects.filter(report_group__name=g, name=n, is_active=True).first() for g, n in reports) if r]
            plan.items.all().delete()
            PlanItem.objects.bulk_create([PlanItem(plan=plan, report_group=g) for g in chosen]
                                         + [PlanItem(plan=plan, report=r) for r in singles])
            what = f'{len(chosen)} groups' + (f', {len(singles)} report' if singles else '')
            self.stdout.write(f"{'added' if new else 'updated'} {code}: {currency} {price:,.2f} / {plan.unit} a month, invoiced {plan.get_billing_months_display().lower()}, {what}"
                              + (f" (skipped, not selected: {', '.join(skipped)})" if skipped else ''))
        if not opts['commit']:
            transaction.set_rollback(True)
            self.stdout.write('Dry run: nothing saved (add --commit).')
