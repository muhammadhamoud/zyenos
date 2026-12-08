"""
The logo on every official document: invoice, credit note, contract and statement PDFs, the public invoice and
contract pages, and finance e-mails. The first that exists:

    1. Finance > Settings, *Logo on documents* (PNG or JPG)
    2. the site logo (Site information), when it is a PNG or JPG (a PDF cannot draw SVG; web pages and e-mails can)
    3. the built-in mark in brand blue, static/img/logo-mark-doc.png
"""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.templatetags.static import static

RASTER = ('.png', '.jpg', '.jpeg')
BUILT_IN = Path(settings.BASE_DIR) / 'static' / 'img' / 'logo-mark-doc.png'


def _uploaded():
    """The uploaded logo files, best first (billing logo, then the site logo); missing files are skipped."""
    from apps.core.siteinfo.models import SiteInformation

    from .models import BillingSettings
    out = []
    s = BillingSettings.get()
    if s.logo:
        out.append(s.logo)
    site = SiteInformation.objects.first()
    if site is not None and site.logo:
        out.append(site.logo)
    return [f for f in out if f.storage.exists(f.name)]


def pdf_logo() -> BytesIO | str:
    """For reportlab: the bytes of the first raster logo, or the built-in mark's path."""
    for f in _uploaded():
        if f.name.lower().endswith(RASTER):
            with f.storage.open(f.name, 'rb') as fh:
                return BytesIO(fh.read())
    return str(BUILT_IN)


def logo_url(absolute: bool = False) -> str:
    """For web pages and e-mails (any image type). `absolute` for e-mails: with SITE_URL in front."""
    files = _uploaded()
    url = files[0].url if files else static('img/logo-mark-doc.png')
    if absolute and url.startswith('/'):
        url = settings.SITE_URL.rstrip('/') + url
    return url
