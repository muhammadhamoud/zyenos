from urllib.parse import urlsplit

from django.core.exceptions import ValidationError


def validate_safe_link(value: str) -> None:
    """Allow site-relative paths ("/reports/x") and http(s) URLs only (no javascript:, data:, ...)."""
    if not value:
        return
    parts = urlsplit(value.strip())
    if parts.scheme in {'http', 'https'} and parts.netloc:
        return
    if not parts.scheme and not parts.netloc and value.startswith('/') and not value.startswith('//'):
        return
    raise ValidationError('Enter a site path starting with "/" or an http(s) URL.')
