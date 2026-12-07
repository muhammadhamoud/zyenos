"""A starter price list: billing settings from the site information, the usual fees and three plans (no report
groups attached: choose them on Finance > Plans). Safe to run again: existing codes are left as they are.

    python manage.py seed_finance            dry run
    python manage.py seed_finance --commit
"""

from decimal import Decimal as D

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.finance.models import Billing, BillingSettings, ChargeKind, Fee, Plan

FEES = [
    ('SETUP', 'Onboarding and setup', ChargeKind.SETUP, Billing.ONE_TIME, D('2500'), 'Property set-up, mappings and first data load.'),
    ('INTEG', 'PMS integration', ChargeKind.INTEGRATION, Billing.ONE_TIME, D('3500'), 'Daily PMS extract set up on the hotel side.'),
    ('INVFEE', 'Invoicing fee', ChargeKind.INVOICING, Billing.RECURRING, D('50'), 'Billing and invoice handling per period.'),
    ('TRAIN', 'Training session', ChargeKind.TRAINING, Billing.ONE_TIME, D('750'), 'Half-day online training.'),
    ('SUPPORT', 'Premium support', ChargeKind.SUPPORT, Billing.RECURRING, D('500'), 'Priority support with a named contact.'),
    ('CUSTOM', 'Custom report development', ChargeKind.CUSTOMIZATION, Billing.ONE_TIME, D('0'), 'Quoted per request.'),
]
PLANS = [
    ('ESSENTIAL', 'Essential', D('1500'), D('2500'), D('3500'), 'Daily revenue and pace reports.\nEmail support.'),
    ('PROFESSIONAL', 'Professional', D('3000'), D('2500'), D('3500'), 'Everything in Essential.\nBudget and forecast.\nSegmentation and channel analysis.'),
    ('ENTERPRISE', 'Enterprise', D('5000'), D('0'), D('3500'), 'Every report group.\nPortfolio benchmarking.\nPremium support.'),
]


class Command(BaseCommand):
    help = 'Starter fees and plans for finance.'

    def add_arguments(self, parser):
        parser.add_argument('--commit', action='store_true')

    @transaction.atomic
    def handle(self, *args, **opts):
        s = BillingSettings.get()
        if not s.company_name:
            from apps.core.siteinfo.services import get_site_info
            site = get_site_info()
            s.company_name = site.company_name or site.site_name
            s.email = s.email or site.support_email
            s.save()
        made = []
        for i, (code, name, kind, billing, amount, desc) in enumerate(FEES, 1):
            _, new = Fee.objects.get_or_create(code=code, defaults=dict(name=name, kind=kind, billing=billing, amount=amount,
                                                                        description=desc, sort_order=i * 10, currency=s.currency))
            made += [f'fee {code}'] if new else []
        for i, (code, name, price, setup, integ, features) in enumerate(PLANS, 1):
            _, new = Plan.objects.get_or_create(code=code, defaults=dict(name=name, price=price, setup_fee=setup,
                                                                         integration_fee=integ, features=features,
                                                                         sort_order=i * 10, currency=s.currency))
            made += [f'plan {code}'] if new else []
        self.stdout.write(('Added: ' + ', '.join(made)) if made else 'Nothing to add.')
        if not opts['commit']:
            transaction.set_rollback(True)
            self.stdout.write('Dry run: nothing saved (add --commit).')
