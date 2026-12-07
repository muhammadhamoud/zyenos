"""Finance rules: periods and proration, signing (access, one-time and first invoices), the daily run (invoices,
notices, reminders, suspension, renewal), payments and credit notes, the public links."""

from datetime import date, timedelta
from decimal import Decimal as D

from django.core import mail
from django.test import Client, TestCase, override_settings

from apps.finance import engine, services as S
from apps.finance.models import (Billing, BillingSettings, ChargeKind, Contract, ContractCharge, Invoice, Plan,
                                 PlanItem)


class PeriodTests(TestCase):
    def test_month_ends_do_not_drift(self):
        a = date(2027, 1, 31)
        self.assertEqual(S.period_containing(a, 1, date(2027, 2, 10)), (date(2027, 1, 31), date(2027, 2, 27)))
        self.assertEqual(S.period_containing(a, 1, date(2027, 3, 1)), (date(2027, 2, 28), date(2027, 3, 30)))
        self.assertEqual(S.period_containing(a, 1, date(2027, 3, 31)), (date(2027, 3, 31), date(2027, 4, 29)))
        self.assertEqual(S.period_containing(date(2027, 1, 15), 3, date(2027, 5, 1)), (date(2027, 4, 15), date(2027, 7, 14)))
        self.assertEqual(S.add_months(date(2028, 1, 31), 1), date(2028, 2, 29))

    def test_line_amounts(self):
        d = S.Draft('x', D('1000'), D('2'), discount_pct=D('10'), tax_rate=D('5'))
        self.assertEqual(d.amounts(), (D('1800.00'), D('90.00'), D('1890.00')))


@override_settings(ALLOWED_HOSTS=['testserver'], SITE_URL='https://portal.test',
                   EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class BillingFlowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        from django.contrib.auth.models import Group
        from apps.powerbi.embedded.models import PowerBIReport, ReportGroup
        from apps.properties.core.models import Organization, Property
        from apps.usermanagement.users.models import User, UserOrganizationAccess, UserPropertyAccess
        cls.org = Organization.objects.create(name='Fin Org', slug='fin-org', code='FINORG', contact_email='ap@fin.test')
        cls.p1 = Property.objects.create(organization=cls.org, code='F1', name='Fin One', resort='FIN1')
        cls.p2 = Property.objects.create(organization=cls.org, code='F2', name='Fin Two', resort='FIN2')
        cls.g1 = ReportGroup.objects.create(name='Revenue', slug='revenue')
        cls.g2 = ReportGroup.objects.create(name='Extra', slug='extra')
        common = dict(powerbi_report_id='r', workspace_id='w', embed_url='https://app.powerbi.com/x')
        cls.r1 = PowerBIReport.objects.create(report_group=cls.g1, name='Daily', slug='daily', **common)
        cls.r2 = PowerBIReport.objects.create(report_group=cls.g2, name='Pickup', slug='pickup', **common)
        cls.r3 = PowerBIReport.objects.create(report_group=cls.g2, name='Not sold', slug='not-sold', **common)
        cls.plan = Plan.objects.create(code='PRO', name='Pro', price=D('3000'), setup_fee=D('2500'))
        PlanItem.objects.create(plan=cls.plan, report_group=cls.g1)
        PlanItem.objects.create(plan=cls.plan, report=cls.r2)
        cls.owner = User.objects.create_user(email='owner@fin.test', username='finowner', password='x')
        cls.owner.groups.add(Group.objects.get_or_create(name='Owner')[0])
        UserOrganizationAccess.objects.create(user=cls.owner, organization=cls.org)
        cls.viewer = User.objects.create_user(email='viewer@fin.test', username='finviewer', password='x')
        cls.viewer.groups.add(Group.objects.get_or_create(name='Viewer')[0])
        UserPropertyAccess.objects.create(user=cls.viewer, property=cls.p1)

    def setUp(self):
        s = BillingSettings.get()
        s.company_name, s.tax_number, s.iban = 'Zyenos FZ LLC', '100000000000003', 'AE070331234567890123456'
        s.save()

    def contract(self, start=None, **kw):
        c = S.new_contract(self.org, starts_on=start or S.today(), **kw)
        S.add_line(c, plan=self.plan, property=self.p1)
        S.add_line(c, plan=self.plan, property=self.p2)
        return c

    def reports_of(self, user):
        from apps.powerbi.embedded.selectors import get_accessible_reports
        return set(get_accessible_reports(user).values_list('slug', flat=True))

    def test_sign_grants_reports_and_invoices(self):
        c = self.contract()
        self.assertEqual(self.reports_of(self.viewer), set())
        with self.captureOnCommitCallbacks(execute=True):
            S.sign_contract(c, name='Jane Signer', title='GM')
        c.refresh_from_db()
        self.assertEqual(c.status, Contract.Status.ACTIVE)
        self.assertEqual(self.reports_of(self.viewer), {'daily', 'pickup'})   # group + the single report, not r3
        invs = list(c.invoices.order_by('id'))
        self.assertEqual([i.kind for i in invs], ['one_time', 'subscription'])
        self.assertEqual(invs[0].total, D('5250.00'))    # 2 x 2500 setup + 5% VAT
        self.assertEqual(invs[1].total, D('6300.00'))    # 2 x 3000 + 5%
        self.assertTrue(all(i.status == 'issued' and i.number.startswith('INV-') for i in invs))
        self.assertNotEqual(invs[0].number, invs[1].number)
        self.assertEqual(c.billed_until, S.add_months(c.starts_on, 1) - timedelta(days=1))
        self.assertEqual(c.next_invoice_on, c.billed_until + timedelta(days=1))
        subjects = [m.subject for m in mail.outbox]
        self.assertTrue(any('Invoice ' + invs[1].number in s for s in subjects), subjects)
        self.assertTrue(any(a[0].endswith('.pdf') for m in mail.outbox for a in m.attachments))
        from apps.notifications.inbox.models import Notification
        self.assertTrue(Notification.objects.filter(recipient=self.owner, title__startswith='New invoice').exists())

    def test_daily_run_is_idempotent_and_catches_up(self):
        c = self.contract(start=S.today() - timedelta(days=70))
        S.sign_contract(c, name='Jane')
        c.refresh_from_db()
        # signing on a past start catches up every period up to today (3 monthly periods)
        self.assertEqual(c.invoices.filter(kind='subscription').count(), 3)
        before = Invoice.objects.count()
        engine.run_billing()
        engine.run_billing()
        self.assertEqual(Invoice.objects.count(), before)
        r = engine.run_billing(c.next_invoice_on)
        self.assertEqual(len(r.invoices), 1)
        self.assertEqual(Invoice.objects.count(), before + 1)

    def test_proration_when_a_property_leaves(self):
        start = date(2027, 1, 1)
        c = self.contract(start=start)
        c.status, c.ends_on = Contract.Status.ACTIVE, date(2027, 12, 31)
        c.save()
        line2 = c.lines.get(property=self.p2)
        line2.ends_on = date(2027, 1, 16)   # 16 of 31 days
        line2.save()
        groups = S.period_lines(c, date(2027, 1, 1), date(2027, 1, 31))
        amounts = sorted(d.unit_price for d in groups[None])
        self.assertEqual(amounts, [D('1548.39'), D('3000.00')])
        self.assertIn('16 of 31 days', [d.detail for d in groups[None] if d.unit_price < 3000][0])

    def test_invoice_per_property_and_recurring_fee(self):
        c = self.contract(invoice_per_property=True)
        ContractCharge.objects.create(contract=c, property=self.p1, kind=ChargeKind.INVOICING, billing=Billing.RECURRING,
                                      description='Invoicing fee', amount=D('50'))
        S.sign_contract(c, name='Jane')
        subs = c.invoices.filter(kind='subscription')
        self.assertEqual(subs.count(), 2)
        self.assertEqual(subs.get(property=self.p1).total, D('3202.50'))   # (3000 + 50) * 1.05
        self.assertEqual(c.invoices.filter(kind='one_time').count(), 2)    # setup fee per property

    def test_payments_credit_notes_and_status(self):
        c = self.contract()
        S.sign_contract(c, name='Jane')
        inv = c.invoices.get(kind='subscription')
        with self.assertRaises(S.FinanceError):
            S.record_payment(inv, D('99999'))
        S.record_payment(inv, D('3000'), reference='TT1')
        inv.refresh_from_db()
        self.assertEqual((inv.status, inv.balance), ('partial', D('3300.00')))
        cn = S.credit_invoice(inv, D('300'), 'Goodwill')
        self.assertTrue(cn.number.startswith('CN-'))
        self.assertEqual(cn.tax, D('14.29'))
        with self.captureOnCommitCallbacks(execute=True):
            S.record_payment(inv, D('3000'))
        inv.refresh_from_db()
        self.assertEqual((inv.status, inv.balance), ('paid', D('0.00')))
        self.assertTrue(any('Payment received' in m.subject for m in mail.outbox))
        S.delete_payment(inv.payments.first())
        inv.refresh_from_db()
        self.assertEqual(inv.status, 'partial')

    def test_void_rewinds_the_period(self):
        c = self.contract()
        S.sign_contract(c, name='Jane')
        c.refresh_from_db()
        inv = c.invoices.get(kind='subscription')
        S.void_invoice(inv, 'Wrong price')
        c.refresh_from_db()
        self.assertIsNone(c.billed_until)
        self.assertEqual(c.next_invoice_on, c.starts_on)
        engine.run_billing()
        self.assertEqual(c.invoices.filter(kind='subscription').exclude(status='void').count(), 1)

    def test_notice_reminders_and_suspension(self):
        s = BillingSettings.get()
        s.suspend_after_days = 10
        s.save()
        c = self.contract()
        S.sign_contract(c, name='Jane')
        c.refresh_from_db()
        mail.outbox.clear()
        # upcoming notice, once
        r = engine.run_billing(c.next_invoice_on - timedelta(days=7))
        self.assertEqual(len(r.notices), 1)
        self.assertTrue(any('Your next invoice' in m.subject for m in mail.outbox))
        self.assertEqual(len(engine.run_billing(c.next_invoice_on - timedelta(days=6)).notices), 0)
        # reminder 3 days before due, then overdue and suspension
        inv = c.invoices.get(kind='subscription')
        self.assertIn(f'{inv.number} (before)', engine.run_billing(inv.due_date - timedelta(days=3)).reminders)
        r = engine.run_billing(inv.due_date + timedelta(days=10))
        self.assertIn(f'{inv.number} (overdue)', r.reminders)
        self.assertEqual(len(r.suspended), 1)
        c.refresh_from_db()
        self.assertEqual(c.status, 'suspended')
        self.assertEqual(self.reports_of(self.viewer), set())
        # paying everything overdue opens the reports again (today is before those due dates, so nothing is overdue)
        for i in c.invoices.filter(status__in=Invoice.OPEN):
            S.record_payment(i, i.balance)
        c.refresh_from_db()
        self.assertEqual(c.status, 'active')
        self.assertEqual(self.reports_of(self.viewer), {'daily', 'pickup'})

    def test_term_end_renews_or_ends(self):
        c = self.contract(start=S.today() - timedelta(days=40), term_months=1)
        S.sign_contract(c, name='Jane')
        c.refresh_from_db()
        r = engine.run_billing()
        c.refresh_from_db()
        self.assertEqual(r.renewed, [c.number])
        self.assertGreaterEqual(c.ends_on, S.today())
        S.end_contract(c, reason='Customer left')
        c.refresh_from_db()
        self.assertEqual(c.status, 'ended')
        self.assertEqual(self.reports_of(self.viewer), set())

    def test_ending_keeps_what_another_contract_gives(self):
        a = self.contract()
        S.sign_contract(a, name='Jane')
        b = S.new_contract(self.org, starts_on=S.today())
        S.add_line(b, plan=self.plan, property=self.p1, with_fees=False)
        S.sign_contract(b, name='Jane')
        S.end_contract(a)
        self.assertEqual(self.reports_of(self.viewer), {'daily', 'pickup'})

    def test_organization_wide_line_and_new_property(self):
        from apps.properties.core.models import Property
        c = S.new_contract(self.org, starts_on=S.today())
        S.add_line(c, plan=self.plan, property=None, with_fees=False)
        S.sign_contract(c, name='Jane')
        p3 = Property.objects.create(organization=self.org, code='F3', name='Fin Three', resort='FIN3')
        from apps.powerbi.embedded.models import PropertyReportGroupSubscription, PropertyReportSubscription
        self.assertTrue(PropertyReportGroupSubscription.objects.filter(property=p3, report_group=self.g1, is_active=True).exists())
        self.assertTrue(PropertyReportSubscription.objects.filter(property=p3, report=self.r2, is_active=True).exists())

    def test_trial_days_are_free(self):
        plan = Plan.objects.create(code='TRY', name='Try', price=D('3100'), trial_days=10)
        c = S.new_contract(self.org, starts_on=date(2027, 1, 1))
        S.add_line(c, plan=plan, property=self.p1, with_fees=False)
        c.status, c.ends_on = Contract.Status.ACTIVE, date(2027, 12, 31)
        c.save()
        line = c.lines.get()
        line.free_until = date(2027, 1, 10)
        line.save()
        groups = S.period_lines(c, date(2027, 1, 1), date(2027, 1, 31))
        self.assertEqual(groups[None][0].unit_price, D('2100.00'))   # 21 of 31 days

    def test_public_links(self):
        c = self.contract()
        draft = S.create_invoice(self.org, lines=[S.Draft('Manual', D('10'))])
        anon = Client()
        self.assertEqual(anon.get(f'/billing/invoice/{draft.public_token}/').status_code, 404)
        self.assertEqual(anon.get(f'/billing/contract/{c.public_token}/').status_code, 404)   # a draft contract
        S.send_for_signature(c)
        r = anon.get(f'/billing/contract/{c.public_token}/')
        self.assertContains(r, 'Accept and sign')
        self.assertEqual(r['X-Robots-Tag'], 'noindex, nofollow')
        r = anon.post(f'/billing/contract/{c.public_token}/', {'name': 'Online Signer'})
        self.assertContains(r, 'Tick the box')
        anon.post(f'/billing/contract/{c.public_token}/', {'name': 'Online Signer', 'title': 'CEO', 'agree': '1'},
                  REMOTE_ADDR='10.1.2.3')
        c.refresh_from_db()
        self.assertEqual((c.status, c.signed_via, c.signed_ip), ('active', 'online', '10.1.2.3'))
        inv = c.invoices.get(kind='subscription')
        r = anon.get(f'/billing/invoice/{inv.public_token}/')
        self.assertContains(r, inv.number)
        self.assertContains(r, 'AE070331234567890123456')
        inv.refresh_from_db()
        self.assertEqual(inv.view_count, 1)
        self.assertIsNotNone(inv.first_viewed_at)
        r = anon.get(f'/billing/invoice/{inv.public_token}/pdf/')
        self.assertEqual(r['Content-Type'], 'application/pdf')
        self.assertTrue(r.content.startswith(b'%PDF'))
        self.assertTrue(anon.get(f'/billing/contract/{c.public_token}/pdf/').content.startswith(b'%PDF'))
        old = inv.public_token
        S.reset_link(inv)
        self.assertEqual(anon.get(f'/billing/invoice/{old}/').status_code, 404)

    def test_customer_visibility(self):
        from apps.finance import access
        c = self.contract()
        S.sign_contract(c, name='Jane')
        self.assertEqual(access.visible_invoices(self.owner).count(), 2)
        self.assertEqual(access.visible_invoices(self.viewer).count(), 0)   # viewers never see billing
        self.assertFalse(access.can_view_billing(self.viewer))
        self.assertEqual([u.pk for u in access.recipients(self.org)], [self.owner.pk])
