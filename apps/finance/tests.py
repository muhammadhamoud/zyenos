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
        for k in [k for k in vars(self.viewer) if k.startswith('_cached_')]:   # a new request reads them again
            delattr(self.viewer, k)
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

    def test_per_room_plan(self):
        from datetime import date
        from apps.finance.models import Pricing
        room = Plan.objects.create(code='ROOM', name='Per room', pricing=Pricing.ROOM, price=D('2'))
        self.p1.total_rooms = 650
        self.p1.save()
        c = S.new_contract(self.org, starts_on=date(2026, 1, 1))
        line = S.add_line(c, plan=room, property=self.p1)
        self.assertEqual((line.quantity, line.amount), (D('650'), D('1300.00')))
        with self.assertRaisesMessage(S.FinanceError, 'priced per room'):
            S.add_line(c, plan=room, property=self.p2)          # no rooms recorded and none given
        other = S.add_line(c, plan=room, property=self.p2, rooms=101)
        self.assertEqual(other.amount, D('202.00'))
        # a full month: 650 rooms x 2.00
        d = S.period_lines(c, date(2026, 1, 1), date(2026, 1, 31))[None]
        mine = next(x for x in d if x.contract_line_id == line.pk)
        self.assertEqual((mine.quantity, mine.unit_price, mine.amounts()[0]), (D('650'), D('2'), D('1300.00')))
        self.assertIn('650 rooms', mine.detail)
        # part of a month (from the 17th: 15 of 31 days): one amount, rounded once
        line.starts_on = date(2026, 1, 17)
        line.save()
        mine = next(x for x in S.period_lines(c, date(2026, 1, 1), date(2026, 1, 31))[None] if x.contract_line_id == line.pk)
        self.assertEqual((mine.quantity, mine.amounts()[0]), (D('1'), D('629.03')))   # 1300 x 15 / 31

    def test_yearly_billing_with_a_free_trial(self):
        from datetime import date
        from apps.finance.models import ContractCharge, Pricing
        room = Plan.objects.create(code='ROOM', name='Per room', pricing=Pricing.ROOM, price=D('2'), trial_days=30)
        self.p1.total_rooms = 650
        self.p1.save()
        c = S.new_contract(self.org, starts_on=date(2026, 1, 1), term_months=12)
        line = S.add_line(c, plan=room, property=self.p1, with_fees=False)
        ContractCharge.objects.create(contract=c, billing=Billing.RECURRING, description='Support', amount=D('10'))
        # prices are a month and stay as they are when the contract is invoiced yearly
        c.billing_months = 12
        c.save()
        line.refresh_from_db()
        self.assertEqual(line.price, D('2.00'))
        self.assertEqual(S.contract_totals(c), {'month': D('1310.00'), 'invoice': D('15720.00'), 'term': D('15720.00'),
                                                'months': 12, 'term_months': 12})
        # one invoice for the year: 650 rooms x 2.00 x 12 months, less the 30 trial days (1-30 Jan): x 335 / 365
        lines = S.period_lines(c, date(2026, 1, 1), date(2026, 12, 31))[None]
        d = next(x for x in lines if x.contract_line_id == line.pk)
        self.assertEqual(d.amounts()[0], D('14317.81'))
        self.assertIn('335 of 365 days charged (free trial to 30 Jan 2026)', d.detail)
        self.assertIn('650 rooms × USD 2.00 a month per room × 12 months', d.detail)
        fee = next(x for x in lines if x.contract_charge_id)
        self.assertEqual(fee.amounts()[0], D('120.00'))   # 10.00 a month x 12
        # no trial (from 1 Feb): the full year, 650 rooms at 24.00
        line.free_until = None
        line.save()
        d = next(x for x in S.period_lines(c, date(2026, 1, 1), date(2026, 12, 31))[None] if x.contract_line_id == line.pk)
        self.assertEqual((d.quantity, d.unit_price, d.amounts()[0]), (D('650'), D('24.00'), D('15600.00')))
        # monthly: one month of it
        c.billing_months = 1
        c.save()
        d = next(x for x in S.period_lines(c, date(2026, 1, 1), date(2026, 1, 31))[None] if x.contract_line_id == line.pk)
        self.assertEqual(d.amounts()[0], D('1300.00'))

    def test_delete_only_drafts_and_cancelled(self):
        draft = self.contract()
        self.assertEqual(S.delete_contract(draft), draft.number)
        self.assertFalse(Contract.objects.filter(pk=draft.pk).exists())
        cancelled = self.contract()
        S.cancel_contract(cancelled, 'test')
        S.delete_contract(cancelled)
        sent = self.contract()
        S.send_for_signature(sent)
        with self.assertRaisesMessage(S.FinanceError, 'cancelled first'):
            S.delete_contract(sent)
        signed = self.contract()
        S.sign_contract(signed, name='Jane')
        with self.assertRaisesMessage(S.FinanceError, 'Only a draft or cancelled'):
            S.delete_contract(signed)
        self.assertTrue(Contract.objects.filter(pk=signed.pk).exists())
        # a cancelled contract that was invoiced by hand keeps its invoice
        billed = self.contract()
        S.create_invoice(self.org, contract=billed, lines=[S.Draft('x', D('1'))])
        S.cancel_contract(billed, 'test')
        with self.assertRaisesMessage(S.FinanceError, 'has invoices'):
            S.delete_contract(billed)

    def test_suspend_switches_its_properties_off(self):
        from apps.properties.core.models import Property
        p3 = Property.objects.create(organization=self.org, code='F3', name='Fin Three', resort='FIN3')
        c = self.contract()
        S.sign_contract(c, name='Jane')
        other = S.new_contract(self.org, starts_on=S.today())    # p2 is also on another active contract
        S.add_line(other, plan=self.plan, property=self.p2)
        S.sign_contract(other, name='Jane')
        S.add_line(c, plan=self.plan, property=p3)
        p3.is_active = False                                     # already off before the suspension
        p3.save()
        S.suspend_contract(c, 'Overdue')
        state = lambda: dict(Property.objects.filter(organization=self.org).values_list('code', 'is_active'))  # noqa: E731
        self.assertEqual(state(), {'F1': False, 'F2': True, 'F3': False})
        c.refresh_from_db()
        self.assertEqual(c.paused_properties, [self.p1.pk])
        S.resume_contract(c)
        self.assertEqual(state(), {'F1': True, 'F2': True, 'F3': False})   # only what the suspension switched off
        c.refresh_from_db()
        self.assertEqual(c.paused_properties, [])

    def test_a_new_property_joins_the_active_contract(self):
        from apps.finance.models import Pricing
        from apps.notifications.inbox.models import Notification
        from apps.powerbi.embedded.models import PropertyReportGroupSubscription
        from apps.properties.core.models import Property
        from apps.usermanagement.users.models import User
        site = User.objects.create_superuser(email='site@fin.test', username='finsite', password='x')
        room = Plan.objects.create(code='ROOMY', name='Roomy', pricing=Pricing.ROOM, price=D('2'))
        self.p1.total_rooms = 100
        self.p1.save()
        c = self.contract()
        S.add_line(c, plan=room, property=self.p1, price=D('1.50'), with_fees=False)
        S.sign_contract(c, name='Jane')
        with self.captureOnCommitCallbacks(execute=True):
            p3 = Property.objects.create(organization=self.org, code='F3', name='Fin Three', resort='FIN3', total_rooms=80)
        mine = {l.plan.code: l for l in c.lines.filter(property=p3)}
        self.assertEqual(set(mine), {'PRO', 'ROOMY'})
        self.assertEqual((mine['ROOMY'].price, mine['ROOMY'].quantity), (D('1.50'), D('80')))   # the contract's price, its rooms
        self.assertEqual(mine['PRO'].starts_on, S.today())
        self.assertFalse(c.charges.filter(property=p3).exists())                                 # one-time fees left out
        self.assertTrue(PropertyReportGroupSubscription.objects.filter(property=p3, report_group=self.g1, is_active=True).exists())
        self.assertIn('added to', Notification.objects.get(recipient=site).message)
        # no rooms recorded: the per-room plan is left for the site team
        with self.captureOnCommitCallbacks(execute=True):
            p4 = Property.objects.create(organization=self.org, code='F4', name='Fin Four', resort='FIN4')
        self.assertEqual(list(c.lines.filter(property=p4).values_list('plan__code', flat=True)), ['PRO'])
        n = Notification.objects.filter(recipient=site).latest('pk')
        self.assertEqual(n.level, 'warning')
        self.assertIn('Add by hand', n.message)

    def test_renewal_notice_once(self):
        c = self.contract(term_months=12)
        S.sign_contract(c, name='Jane')
        c.refresh_from_db()
        mail.outbox.clear()
        r = engine.run_billing(c.ends_on - timedelta(days=30))
        self.assertEqual(r.renewal_notices, [f'{c.number} (renews {S.fmt_date(c.ends_on)})'])
        self.assertTrue(any('renews on' in m.subject for m in mail.outbox))
        self.assertEqual(engine.run_billing(c.ends_on - timedelta(days=29)).renewal_notices, [])
        c.refresh_from_db()
        self.assertEqual(c.renewal_notice_sent_for, c.ends_on)

    def test_renewal_uplift_after_the_old_term_is_billed(self):
        from apps.finance.models import InvoiceLine
        c = self.contract(term_months=2, renewal_uplift_pct=D('10'))
        S.sign_contract(c, name='Jane')
        c.refresh_from_db()
        start, old_end = c.starts_on, c.ends_on
        # a run that missed the whole second month and the renewal: month 2 at the old price, month 3 at +10%
        engine.run_billing(S.add_months(start, 2) + timedelta(days=5))
        c.refresh_from_db()
        self.assertGreater(c.ends_on, old_end)

        def price(period_start):
            return set(InvoiceLine.objects.filter(invoice__contract=c, invoice__period_start=period_start,
                                                  contract_line__isnull=False).values_list('unit_price', flat=True))
        self.assertEqual(price(S.add_months(start, 1)), {D('3000.00')})
        self.assertEqual(price(S.add_months(start, 2)), {D('3300.00')})
        self.assertIn('raised by 10%', c.events.filter(kind='renewed').first().message)
        # a manual renewal leaves prices alone unless asked
        S.renew_contract(c, user=None)
        self.assertEqual(set(c.lines.values_list('price', flat=True)), {D('3300.00')})

    def test_ending_in_arrears_sends_the_final_invoice(self):
        c = self.contract(start=S.today() - timedelta(days=40), billing_timing=Contract.Timing.ARREARS)
        S.sign_contract(c, name='Jane')
        self.assertEqual(c.invoices.filter(kind='subscription').count(), 1)
        S.end_contract(c, reason='Customer left')
        c.refresh_from_db()
        self.assertEqual(c.status, 'ended')
        last = c.invoices.filter(kind='subscription').order_by('-period_end').first()
        self.assertEqual((c.invoices.filter(kind='subscription').count(), last.period_end), (2, S.today()))

    def test_statement_and_export(self):
        import io
        from openpyxl import load_workbook
        from apps.finance import access, exports, pdf, statement
        c = self.contract()
        S.sign_contract(c, name='Jane')
        invs = list(c.invoices.all())
        sub = c.invoices.get(kind='subscription')
        S.record_payment(sub, D('3000'), reference='TT1')
        S.credit_invoice(sub, D('300'), 'Goodwill')
        st = statement.build(access.visible_invoices(self.owner).filter(organization=self.org))
        [sec] = st.sections
        total = sum(i.total for i in invs)
        self.assertEqual((sec.opening, sec.invoiced, sec.received, sec.closing), (D('0'), total, D('3300.00'), total - D('3300')))
        self.assertEqual([e.kind for e in sec.entries], ['invoice', 'invoice', 'credit', 'payment'])
        self.assertEqual(sec.entries[-1].balance, sec.closing)
        self.assertEqual(sum(sec.ageing.values()), sec.closing)
        later = statement.build(Invoice.objects.filter(organization=self.org), start=S.today() + timedelta(days=1),
                                end=S.today() + timedelta(days=5))
        self.assertEqual((later.sections[0].opening, later.sections[0].entries), (sec.closing, []))
        self.assertTrue(pdf.statement_pdf(self.org, st).startswith(b'%PDF'))

        wb = load_workbook(io.BytesIO(exports.workbook(S.today() - timedelta(days=30), S.today())))
        self.assertEqual(wb.sheetnames, ['Summary', 'Invoices', 'Invoice lines', 'Payments', 'Credit notes'])
        self.assertEqual((wb['Invoices'].max_row, wb['Payments'].max_row, wb['Credit notes'].max_row), (3, 2, 2))
        summary = [r for r in wb['Summary'].iter_rows(min_row=2, values_only=True)]
        self.assertEqual(len(summary), 1)
        self.assertAlmostEqual(summary[0][5], float(total))       # invoiced total
        self.assertAlmostEqual(summary[0][10], 3000.0)            # received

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
        anon = Client(enforce_csrf_checks=True)   # the signing form must pass the real CSRF check
        self.assertEqual(anon.get(f'/billing/invoice/{draft.public_token}/').status_code, 404)
        self.assertEqual(anon.get(f'/billing/contract/{c.public_token}/').status_code, 404)   # a draft contract
        S.send_for_signature(c)
        r = anon.get(f'/billing/contract/{c.public_token}/')
        self.assertContains(r, 'Accept and sign')
        self.assertEqual(r['X-Robots-Tag'], 'noindex, nofollow')
        # same-origin, not no-referrer: no-referrer makes browsers send "Origin: null", which the CSRF check refuses
        self.assertEqual(r['Referrer-Policy'], 'same-origin')
        self.assertContains(r, '<meta name="referrer" content="same-origin">')
        csrf = {'csrfmiddlewaretoken': anon.cookies['csrftoken'].value}
        origin = {'HTTP_ORIGIN': 'http://testserver'}
        self.assertEqual(anon.post(f'/billing/contract/{c.public_token}/', {'name': 'X', 'agree': '1', **csrf},
                                   HTTP_ORIGIN='null').status_code, 403)
        r = anon.post(f'/billing/contract/{c.public_token}/', {'name': 'Online Signer', **csrf}, **origin)
        self.assertContains(r, 'Tick the box')
        anon.post(f'/billing/contract/{c.public_token}/', {'name': 'Online Signer', 'title': 'CEO', 'agree': '1', **csrf},
                  REMOTE_ADDR='10.1.2.3', **origin)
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

    def test_contract_pdf_lists_plan_groups_and_reports(self):
        from apps.finance import pdf
        self.assertEqual(pdf._plan_inclusions(self.plan),
                         [('Extra', ['Pickup'], False), ('Revenue', ['Daily'], True)])   # only r2 of g2; all of g1 (by sort order, name)
        self.assertTrue(pdf.contract_pdf(self.contract()).startswith(b'%PDF'))

    def test_customer_visibility(self):
        from apps.finance import access
        c = self.contract()
        S.sign_contract(c, name='Jane')
        self.assertEqual(access.visible_invoices(self.owner).count(), 2)
        self.assertEqual(access.visible_invoices(self.viewer).count(), 0)   # viewers never see billing
        self.assertFalse(access.can_view_billing(self.viewer))
        self.assertEqual([u.pk for u in access.recipients(self.org)], [self.owner.pk])


@override_settings(STRIPE_SECRET_KEY='sk_test_x', STRIPE_WEBHOOK_SECRET='whsec_test', SITE_URL='http://testserver')
class StripeTests(TestCase):
    """Card payments (stripe_pay): checkout, signed webhook, return without webhook, never twice, overpayment."""

    @classmethod
    def setUpTestData(cls):
        from apps.properties.core.models import Organization
        from apps.usermanagement.users.models import User
        cls.org = Organization.objects.create(name='Card Org', slug='card-org', code='CARD', contact_email='ap@card.test')
        cls.site = User.objects.create_superuser(email='site@card.test', username='cardsite', password='x')

    def setUp(self):
        self.inv = S.create_invoice(self.org, lines=[S.Draft('Subscription', D('1000'))])
        S.issue_invoice(self.inv, send=False)
        self.inv.refresh_from_db()

    def event(self, kind, obj):
        import hashlib
        import hmac
        import json
        import time
        body = json.dumps({'type': kind, 'data': {'object': obj}}).encode()
        ts = str(int(time.time()))
        sig = hmac.new(b'whsec_test', f'{ts}.'.encode() + body, hashlib.sha256).hexdigest()
        return body, f't={ts},v1={sig}'

    def checkout(self, session_id='cs_1'):
        from unittest import mock
        resp = mock.Mock(status_code=200, content=b'1')
        resp.json.return_value = {'id': session_id, 'url': f'https://checkout.stripe.com/c/pay/{session_id}'}
        with mock.patch('apps.finance.stripe_pay.requests.request', return_value=resp) as call:
            r = Client().post(f'/billing/invoice/{self.inv.public_token}/pay/')
        return r, call

    def test_minor_units(self):
        from apps.finance.stripe_pay import from_minor, to_minor
        self.assertEqual((to_minor(D('1050.00'), 'USD'), to_minor(D('12.345'), 'KWD'), to_minor(D('500'), 'JPY')), (105000, 12350, 500))
        self.assertEqual((from_minor(105000, 'usd'), from_minor(12350, 'KWD'), from_minor(500, 'JPY')), (D('1050.00'), D('12.35'), D('500')))

    def test_off_without_a_key(self):
        with override_settings(STRIPE_SECRET_KEY=''):
            self.assertNotContains(Client().get(f'/billing/invoice/{self.inv.public_token}/'), 'by card</button>')
            r = Client().post(f'/billing/invoice/{self.inv.public_token}/pay/')
            self.assertEqual(r.status_code, 302)
            self.assertIn('card_error=', r['Location'])
        s = BillingSettings.get()
        s.card_payments = False
        s.save()
        self.assertNotContains(Client().get(f'/billing/invoice/{self.inv.public_token}/'), 'by card</button>')

    def test_checkout_and_webhook(self):
        from apps.finance.models import OnlinePayment
        page = Client().get(f'/billing/invoice/{self.inv.public_token}/')
        self.assertContains(page, f'Pay USD {self.inv.balance:,.2f} by card')
        r, call = self.checkout()
        self.assertEqual((r.status_code, r['Location']), (303, 'https://checkout.stripe.com/c/pay/cs_1'))
        sent = call.call_args.kwargs['data']
        self.assertEqual((sent['line_items[0][price_data][unit_amount]'], sent['line_items[0][price_data][currency]']),
                         (str(int(self.inv.balance * 100)), 'usd'))
        self.assertTrue(sent['success_url'].endswith('?paid={CHECKOUT_SESSION_ID}'))
        self.assertEqual(OnlinePayment.objects.get().status, 'open')
        paid = {'id': 'cs_1', 'payment_status': 'paid', 'amount_total': int(self.inv.balance * 100), 'currency': 'usd',
                'payment_intent': 'pi_123'}
        body, _ = self.event('checkout.session.completed', paid)
        self.assertEqual(Client().post('/billing/stripe/webhook/', body, content_type='application/json',
                                       HTTP_STRIPE_SIGNATURE='t=1,v1=bad').status_code, 400)
        for _ in range(2):   # Stripe retries: recorded once
            body, sig = self.event('checkout.session.completed', paid)
            r = Client().post('/billing/stripe/webhook/', body, content_type='application/json', HTTP_STRIPE_SIGNATURE=sig)
            self.assertEqual(r.status_code, 200)
        self.inv.refresh_from_db()
        self.assertEqual((self.inv.status, self.inv.payments.count()), ('paid', 1))
        p = self.inv.payments.get()
        self.assertEqual((p.method, p.reference, OnlinePayment.objects.get().payment_id), ('card', 'pi_123', p.pk))

    def test_return_without_webhook(self):
        from unittest import mock
        self.checkout('cs_2')
        resp = mock.Mock(status_code=200, content=b'1')
        resp.json.return_value = {'id': 'cs_2', 'payment_status': 'paid', 'amount_total': int(self.inv.balance * 100),
                                  'currency': 'usd', 'payment_intent': 'pi_2'}
        with mock.patch('apps.finance.stripe_pay.requests.request', return_value=resp):
            r = Client().get(f'/billing/invoice/{self.inv.public_token}/?paid=cs_2')
        self.assertContains(r, 'your card payment was received')
        self.inv.refresh_from_db()
        self.assertEqual(self.inv.status, 'paid')

    def test_paid_another_way_meanwhile(self):
        from apps.notifications.inbox.models import Notification
        self.checkout('cs_3')
        S.record_payment(self.inv, self.inv.balance, reference='bank')
        body, sig = self.event('checkout.session.completed', {'id': 'cs_3', 'payment_status': 'paid', 'currency': 'usd',
                                                              'amount_total': 105000, 'payment_intent': 'pi_3'})
        Client().post('/billing/stripe/webhook/', body, content_type='application/json', HTTP_STRIPE_SIGNATURE=sig)
        self.inv.refresh_from_db()
        self.assertEqual(self.inv.payments.count(), 1)   # nothing more recorded
        self.assertTrue(Notification.objects.filter(recipient=self.site, title__startswith='Refund needed').exists())
