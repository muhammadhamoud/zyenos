"""
Login lock-out: after LOGIN_FAILURE_LIMIT failed attempts for the same (username, client IP)
within LOGIN_LOCKOUT_SECONDS, further attempts are refused until the window expires.
Used by the web login form and the API login endpoint.
"""

from __future__ import annotations

import hashlib

from django.conf import settings
from django.core.cache import cache


def _key(username: str, ip: str | None) -> str:
    raw = f'{(username or "").strip().lower()}|{ip or "-"}'
    return 'login-fail:' + hashlib.sha256(raw.encode()).hexdigest()


def client_ip(request) -> str | None:
    # REMOTE_ADDR only: X-Forwarded-For is client-controlled unless a trusted proxy rewrites it.
    return request.META.get('REMOTE_ADDR')


def is_locked_out(request, username: str) -> bool:
    return cache.get(_key(username, client_ip(request)), 0) >= settings.LOGIN_FAILURE_LIMIT


def register_failure(request, username: str) -> None:
    key = _key(username, client_ip(request))
    try:
        cache.incr(key)
    except ValueError:
        cache.set(key, 1, settings.LOGIN_LOCKOUT_SECONDS)


def reset_failures(request, username: str) -> None:
    cache.delete(_key(username, client_ip(request)))
