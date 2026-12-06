from datetime import date
from decimal import Decimal

from django.test import TestCase

from apps.planning.exchange import services as svc
from apps.planning.exchange.models import Currency, RateTable


class RateRulesTests(TestCase):
    """Rates: parsing, saving (add / change / remove), constant tables, freezing a month, the lookup."""

    @classmethod
    def setUpTestData(cls):
        from apps.properties.core.models import Organization
        from apps.usermanagement.users.models import User
        cls.user = User.objects.create_superuser(email='fx@example.com', username='fx', password='x')
        cls.org = Organization.objects.create(name='FX Org', slug='fx-org')
        cls.usd = Currency.objects.get(code='USD')

    def table(self, kind=RateTable.Kind.MONTHLY):
        return RateTable.objects.create(organization=self.org, name='T', target=self.usd, kind=kind, as_of=date(2026, 12, 1))

    def test_seeded_currencies(self):
        self.assertGreater(Currency.objects.count(), 150)
        self.assertEqual(Currency.objects.get(code='EUR').symbol, '€')
        self.assertEqual(Currency.objects.get(code='KWD').decimals, 3)

    def test_parse_rate(self):
        self.assertIsNone(svc.parse_rate(''))
        self.assertEqual(svc.parse_rate('1,085.5'), Decimal('1085.5000000000'))
        for bad in ('abc', '0', '-1', 'NaN'):
            with self.assertRaises(svc.RateError):
                svc.parse_rate(bad)

    def test_save_and_lookup(self):
        t = self.table()
        r = svc.save_cells(t, self.user, {('EUR', 2026, 1): Decimal('1.08'), ('EUR', 2026, 2): Decimal('1.09')})
        self.assertEqual(r, {'added': 2, 'changed': 0, 'removed': 0})
        r = svc.save_cells(t, self.user, {('EUR', 2026, 1): Decimal('1.07'), ('EUR', 2026, 2): None})
        self.assertEqual(r, {'added': 0, 'changed': 1, 'removed': 1})
        self.assertEqual(svc.rate_for(t, 'EUR', 2026, 1), Decimal('1.07'))
        self.assertIsNone(svc.rate_for(t, 'EUR', 2026, 2))
        self.assertEqual(svc.rate_for(t, 'USD', 2026, 2), 1)
        self.assertEqual(svc.convert(100, t, 'EUR', 2026, 1), Decimal('107.00'))
        self.assertIn('EUR', RateTable.objects.get(pk=t.pk).source_codes)

    def test_unknown_code_refused(self):
        with self.assertRaises(svc.RateError):
            svc.save_cells(self.table(), self.user, {('XXX', 2026, 1): Decimal('1')})

    def test_freeze_constant(self):
        t = self.table()
        svc.save_cells(t, self.user, {('EUR', 2025, 12): Decimal('1.04'), ('GBP', 2025, 12): Decimal('1.25'), ('EUR', 2026, 6): Decimal('1.10')})
        k = svc.copy_table(t, self.user, name='Constant USD', as_of=date(2026, 12, 6), freeze=(2025, 12))
        self.assertTrue(k.is_constant)
        self.assertEqual(svc.rate_for(k, 'EUR', 2031, 7), Decimal('1.04'))
        self.assertEqual(svc.rate_for(k, 'GBP', 2026, 1), Decimal('1.25'))
        v = svc.copy_table(t, self.user, name='v2', as_of=date(2027, 1, 1))
        self.assertEqual(v.rates.count(), 3)

    def test_fmt(self):
        self.assertEqual(svc.fmt(Decimal('10.0000000000')), '10')
        self.assertEqual(svc.fmt(Decimal('0.2747253000')), '0.2747253')
