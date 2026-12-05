"""Small request/response helpers shared by every app."""

from __future__ import annotations

from django.shortcuts import resolve_url
from django.utils.http import url_has_allowed_host_and_scheme


def safe_next_url(request, fallback: str = 'analytics:metrics', *, candidates: tuple[str, ...] = ('next',), use_referer: bool = True) -> str:
    """
    Return the first redirect target from POST/GET `next` (or the Referer header) that points
    at this site, otherwise `fallback` (a URL name or path). Prevents open redirects.
    """
    values = [request.POST.get(name) or request.GET.get(name) for name in candidates]
    if use_referer:
        values.append(request.META.get('HTTP_REFERER'))
    for value in values:
        if value and url_has_allowed_host_and_scheme(
            value,
            allowed_hosts={request.get_host()},
            require_https=request.is_secure(),
        ):
            return value
    return resolve_url(fallback)


def parse_int(value, default: int | None = None) -> int | None:
    """int(value) or `default` for None/''/garbage. Use for ids coming from query strings."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def parse_int_list(values) -> list[int]:
    """Integers from an iterable of strings; silently drops anything that is not an integer."""
    result = []
    for value in values or []:
        parsed = parse_int(value)
        if parsed is not None:
            result.append(parsed)
    return result


_FORMULA_PREFIXES = ('=', '+', '-', '@', '\t', '\r')


def csv_safe(value):
    """Neutralise spreadsheet formula injection for user-controlled text written to CSV."""
    if isinstance(value, str) and value.startswith(_FORMULA_PREFIXES):
        return "'" + value
    return value
