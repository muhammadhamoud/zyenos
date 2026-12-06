"""
Exchange rates by month (tables in the `planning` schema, see DB_APP_SCHEMAS).

* Currency: the ISO 4217 list with symbols, seeded once (migration 0002). Only the site owner adds or
  changes currencies.
* RateTable: one conversion table, owned by a portfolio (or by a whole organization when portfolio is
  empty), converting into one target currency (USD, EUR, ...). `kind`:
    monthly   a rate per source currency and month (actuals, budget rates, ...)
    constant  one fixed rate per source currency for every month ("Constant USD": e.g. the rates of last
              December, so year-on-year figures show no currency effect)
  `as_of` is the date the rates are valid as of: copying a table gives the next version and keeps the old.
* Rate: 1 unit of `source` = `rate` units of the table's target currency, for a year and month (both 0 in a
  constant table). A missing row means "no rate": nothing is guessed.
"""

from django.conf import settings
from django.db import models

from apps.core.common.models import TimeStampedModel


class Currency(TimeStampedModel):
    code = models.CharField(max_length=3, unique=True)
    name = models.CharField(max_length=80)
    symbol = models.CharField(max_length=10, blank=True)
    decimals = models.PositiveSmallIntegerField(default=2)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = 'exchange_currencies'
        ordering = ['code']
        verbose_name_plural = 'currencies'

    def __str__(self):
        return f'{self.code} {self.name}'


class RateTable(TimeStampedModel):
    class Kind(models.TextChoices):
        MONTHLY = 'monthly', 'Monthly rates'
        CONSTANT = 'constant', 'Constant rates'

    organization = models.ForeignKey('propertycore.Organization', on_delete=models.CASCADE, related_name='rate_tables')
    portfolio = models.ForeignKey('propertycore.Portfolio', on_delete=models.CASCADE, null=True, blank=True,
                                  related_name='rate_tables', help_text='Empty: for the whole organization.')
    name = models.CharField(max_length=120)
    target = models.ForeignKey(Currency, on_delete=models.PROTECT, related_name='rate_tables_to')
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.MONTHLY)
    basis = models.CharField(max_length=160, blank=True, help_text='Where the rates come from, e.g. "Month-end rates, central bank".')
    as_of = models.DateField()
    sources = models.CharField(max_length=2000, blank=True, help_text='Source currency codes listed in the table, comma separated.')
    is_sample = models.BooleanField(default=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')

    class Meta:
        db_table = 'exchange_rate_tables'
        ordering = ['-as_of', 'name']

    def __str__(self):
        return f'{self.name} → {self.target.code}'

    @property
    def is_constant(self) -> bool:
        return self.kind == self.Kind.CONSTANT

    @property
    def source_codes(self) -> list[str]:
        return [c for c in (s.strip().upper() for s in self.sources.split(',')) if c]

    def set_sources(self, codes):
        self.sources = ','.join(sorted({c.strip().upper() for c in codes if c and c.strip()}))


class Rate(models.Model):
    table = models.ForeignKey(RateTable, on_delete=models.CASCADE, related_name='rates')
    source = models.ForeignKey(Currency, on_delete=models.PROTECT, related_name='+')
    year = models.PositiveSmallIntegerField()        # 0 in a constant table
    month = models.PositiveSmallIntegerField()       # 1-12; 0 in a constant table
    rate = models.DecimalField(max_digits=24, decimal_places=10)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')

    class Meta:
        db_table = 'exchange_rate_values'
        constraints = [models.UniqueConstraint(fields=['table', 'source', 'year', 'month'], name='exchange_rate_uniq')]
        indexes = [models.Index(fields=['table', 'year'], name='exchange_rate_table_year')]

    def __str__(self):
        return f'{self.source_id} {self.year}-{self.month:02d} {self.rate}'
