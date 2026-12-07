"""
Reference lists for forms: countries and currencies from the Opera config tables (read-only),
time zones from the IANA database. Each list falls back to a small built-in list when the
config schema is not loaded, and keeps an existing value that is not (or no longer) listed.
"""

from zoneinfo import available_timezones

from django.core.cache import cache
from django.db import DatabaseError, transaction
from apps.core.common.dbvendor import opera_data_available, opera_cursor, opera_atomic

DEFAULT_COUNTRY = 'AE'
DEFAULT_CURRENCY = 'AED'
DEFAULT_TIMEZONE = 'Asia/Dubai'
CACHE_SECONDS = 600

# Country code -> time zone for a new property whose time zone is not given (property import).
COUNTRY_TIMEZONES = {
    'AE': 'Asia/Dubai', 'SA': 'Asia/Riyadh', 'QA': 'Asia/Qatar', 'OM': 'Asia/Muscat', 'BH': 'Asia/Bahrain',
    'KW': 'Asia/Kuwait', 'EG': 'Africa/Cairo', 'JO': 'Asia/Amman', 'GR': 'Europe/Athens', 'TR': 'Europe/Istanbul',
    'ET': 'Africa/Addis_Ababa', 'GB': 'Europe/London', 'FR': 'Europe/Paris', 'IT': 'Europe/Rome',
    'ES': 'Europe/Madrid', 'DE': 'Europe/Berlin', 'MV': 'Indian/Maldives',
}

# Old free-text values seen in portal.properties.country -> ISO code.
COUNTRY_ALIASES = {'uae': 'AE', 'u.a.e.': 'AE', 'emirates': 'AE', 'ksa': 'SA', 'uk': 'GB', 'usa': 'US'}

_FALLBACK_COUNTRIES = [('AE', 'United Arab Emirates'), ('SA', 'Saudi Arabia'), ('QA', 'Qatar'), ('OM', 'Oman'),
                       ('BH', 'Bahrain'), ('KW', 'Kuwait'), ('EG', 'Egypt'), ('GB', 'United Kingdom'), ('US', 'United States')]
_FALLBACK_CURRENCIES = [('AED', 'United Arab Emirates Dirham'), ('SAR', 'Saudi Riyal'), ('QAR', 'Qatari Riyal'),
                        ('OMR', 'Omani Rial'), ('BHD', 'Bahraini Dinar'), ('KWD', 'Kuwaiti Dinar'), ('USD', 'US Dollar'),
                        ('EUR', 'Euro'), ('GBP', 'Pound Sterling')]

# One row per code; Opera spells some names differently per property, so take the most common name.
_COUNTRY_SQL = """
    SELECT upper(trim(country_code)), mode() WITHIN GROUP (ORDER BY trim(country_name))
    FROM config.country
    WHERE nullif(trim(country_code), '') IS NOT NULL AND nullif(trim(country_name), '') IS NOT NULL
    GROUP BY 1 ORDER BY 2
"""
_CURRENCY_SQL = """
    SELECT upper(trim(currency_code)), mode() WITHIN GROUP (ORDER BY trim(description))
    FROM config.foreign_currency
    WHERE nullif(trim(currency_code), '') IS NOT NULL
    GROUP BY 1 ORDER BY 1
"""


def _query(key, sql, fallback):
    rows = cache.get(key)
    if rows is None and not opera_data_available():
        rows = list(fallback)
    if rows is None:
        try:
            # savepoint: a missing config table must not break the surrounding transaction
            with opera_atomic(), opera_cursor() as cursor:
                cursor.execute(sql)
                rows = [(code, name or code) for code, name in cursor.fetchall()]
        except DatabaseError:  # config schema not loaded here (tests, fresh install)
            rows = []
        rows = rows or list(fallback)
        cache.set(key, rows, CACHE_SECONDS)
    return rows


def _with_current(choices, current, label=None):
    if current and current not in {code for code, _ in choices}:
        return [(current, label or f'{current} (not in the list)')] + list(choices)
    return list(choices)


def countries():
    return _query('ref:countries', _COUNTRY_SQL, _FALLBACK_COUNTRIES)


def normalize_country(value: str) -> str:
    """'UAE' / 'United Arab Emirates' / 'ae' -> 'AE'. Unknown text is returned unchanged."""
    text = (value or '').strip()
    if not text:
        return ''
    if text.lower() in COUNTRY_ALIASES:
        return COUNTRY_ALIASES[text.lower()]
    for code, name in countries():
        if text.upper() == code or text.lower() == name.lower():
            return code
    return text


def country_choices(current=''):
    return _with_current([(code, f'{name} ({code})') for code, name in countries()], current)


def country_name(code: str) -> str:
    return dict(countries()).get((code or '').upper(), code or '')


def currency_choices(current=''):
    rows = _query('ref:currencies', _CURRENCY_SQL, _FALLBACK_CURRENCIES)
    return _with_current([(code, f'{code} · {name}') for code, name in rows], current)


def timezone_choices(current=''):
    zones = sorted(z for z in available_timezones() if '/' in z and not z.startswith(('Etc/', 'SystemV/'))) or [DEFAULT_TIMEZONE, 'UTC']
    return _with_current([(z, z.replace('_', ' ')) for z in zones], current)
