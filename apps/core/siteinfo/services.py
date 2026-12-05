"""
The site information every page and e-mail uses: get_site_info().

Reads the one SiteInformation record (Django admin > Site information) and fills every empty field with its default
(defaults.py), so the site works before the record exists or the table is migrated. Kept in the shared cache
(the database cache: every process sees a change) and cleared when the record is saved.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from django.core.cache import cache
from django.db import DatabaseError
from django.templatetags.static import static
from django.urls import reverse
from django.utils import timezone

from apps.core.siteinfo import defaults

log = logging.getLogger(__name__)
KEY = 'siteinfo:v2'
SECONDS = 600


@dataclass
class SiteInfo:
    site_name: str
    slogan: str
    company_name: str
    logo_url: str = ''           # '' = the built-in mark
    logo_dark_url: str = ''
    favicon_url: str = ''
    login_headline: str = ''
    login_intro: str = ''
    sign_in_title: str = ''
    sign_in_text: str = ''
    support_email: str = ''
    security_notice: str = ''
    legal_notice: str = ''
    monitoring_notice: str = ''
    copyright_start_year: int | None = None
    copyright_text: str = ''
    privacy_url: str = ''        # own page (admin), else ''
    terms_url: str = ''
    terms_text: str = ''         # the built-in pages' text
    privacy_text: str = ''
    customised: bool = False     # a SiteInformation record exists

    @property
    def copyright_years(self) -> str:
        year = timezone.localdate().year
        start = self.copyright_start_year
        return f'{start} – {year}' if start and start < year else str(year)

    @property
    def terms_link(self) -> str:
        """Where 'Terms of Use' goes: the page set in admin, else the built-in page."""
        return self.terms_url or reverse('legal-terms')

    @property
    def privacy_link(self) -> str:
        return self.privacy_url or reverse('legal-privacy')

    @property
    def copyright_line(self) -> str:
        """'© 2024 – 2026 Company | All rights reserved.'"""
        tail = f' | {self.copyright_text}' if self.copyright_text else ''
        return f'© {self.copyright_years} {self.company_name}{tail}'


def _fill(text: str, info: dict) -> str:
    """Placeholders by plain replacement (no str.format: braces in a text cannot break it)."""
    return (text.replace('{company}', info['company_name']).replace('{site_name}', info['site_name'])
            .replace('{year}', str(timezone.localdate().year)))


def _load() -> dict:
    from apps.core.siteinfo.models import SiteInformation
    row = None
    try:
        row = SiteInformation.objects.filter(pk=1).first()
    except DatabaseError:            # table not migrated yet: defaults
        log.warning('site information table missing: using the defaults')
    get = (lambda name: (getattr(row, name, '') or '').strip()) if row else (lambda name: '')
    site_name = get('site_name') or defaults.site_name()
    info = {
        'site_name': site_name,
        'slogan': get('slogan') or defaults.slogan(),
        # empty: APP_COMPANY, else the site name (so a renamed site renames the notices too)
        'company_name': get('company_name') or defaults.company_name(site_name),
        'logo_url': row.logo.url if row and row.logo else (static(defaults.logo_static()) if defaults.logo_static() else ''),
        'logo_dark_url': row.logo_dark.url if row and row.logo_dark else '',
        'favicon_url': row.favicon.url if row and row.favicon else '',
        'support_email': get('support_email'),
        'privacy_url': get('privacy_url'),
        'terms_url': get('terms_url'),
        'copyright_start_year': row.copyright_start_year if row else None,
        'customised': row is not None,
    }
    for name, default in defaults.TEXTS.items():
        info[name] = get(name) or default
    info['legal_notice'] = re.sub(r'^\s*legal notice\s*[:\-–]\s*', '', info['legal_notice'], flags=re.I)
    for name in ('login_headline', 'login_intro', 'sign_in_title', 'sign_in_text',
                 'security_notice', 'legal_notice', 'monitoring_notice', 'copyright_text', 'terms_text', 'privacy_text'):
        info[name] = _fill(info[name], info)
    return info


def get_site_info() -> SiteInfo:
    data = cache.get(KEY)
    if data is None:
        data = _load()
        try:
            cache.set(KEY, data, SECONDS)
        except DatabaseError:
            pass
    return SiteInfo(**data)


def clear_cache():
    try:
        cache.delete(KEY)
    except DatabaseError:
        pass
