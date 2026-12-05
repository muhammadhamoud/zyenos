"""
Budget currencies.

Every budget line carries a currency (ISO code). A property's budget is entered in its own currency
(`Property.currency`, e.g. AED) unless another is given, and may also be held in other currencies (e.g.
USD for group reporting): the same lines once per currency. Room nights and rooms available are physical
and so equal in every currency (services.sync_nights keeps them in step); revenue and ADR are per currency.
The Dashboard compares the budget in the property's own currency with the actuals, which Opera reports in
that currency.

Codes are three letters; where the Opera currency list (`config.foreign_currency`) can be read, a code
must be one of the property's Opera currencies.
"""

from __future__ import annotations

import re

from django.core.cache import cache
from django.db import DatabaseError, connection, transaction
from apps.core.common.dbvendor import opera_data_available

CODE = re.compile(r'^[A-Z]{3}$')


class CurrencyError(ValueError):
    """A refused currency; the message is shown to the user."""


def base_currency(prop) -> str:
    """The property's own currency (its actuals' currency)."""
    code = (getattr(prop, 'currency', '') or 'AED').strip().upper()[:3]
    return code if CODE.match(code) else 'AED'


def opera_codes(resort: str) -> set | None:
    """The property's currencies in Opera (config.foreign_currency), or None when that list cannot be read."""
    if not resort:
        return None
    if not opera_data_available():
        return None
    key = f'budget:currencies:v1:{resort.upper()}'
    found = cache.get(key)
    if found is not None:
        return set(found) or None
    try:
        with transaction.atomic(), connection.cursor() as cur:
            cur.execute('SELECT DISTINCT upper(currency_code) FROM config.foreign_currency WHERE upper(resort) = %s', [resort.upper()])
            codes = sorted(r[0] for r in cur.fetchall() if r[0])
    except DatabaseError:
        codes = []
    cache.set(key, codes, 6 * 3600)
    return set(codes) or None


def clean(code, prop) -> str:
    """A valid currency code for the property (empty means its own currency)."""
    c = str(code or '').strip().upper()
    if not c:
        return base_currency(prop)
    if not CODE.match(c):
        raise CurrencyError(f'"{code}" is not a currency code: use three letters, e.g. AED or USD.')
    known = opera_codes(prop.resort or '')
    if known and c not in known and c != base_currency(prop):
        raise CurrencyError(f'{c} is not one of the currencies of {prop.resort} in the PMS.')
    return c


def of_property(version, prop) -> list[str]:
    """Currencies the property has in the version, its own currency first (always listed)."""
    from apps.planning.budget.models import BudgetLine
    base = base_currency(prop)
    have = set(BudgetLine.objects.filter(version=version, property=prop).values_list('currency', flat=True).distinct())
    return [base] + sorted(have - {base})
