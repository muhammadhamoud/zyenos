"""
Cache of the Reports menu (report groups and their reports, built by context_processors.report_menu), so pages
do not run the access queries on every request.

One entry per user, working scope (its property ids) and day (subscriptions have start and end dates), kept
REPORT_MENU_CACHE_SECONDS (default 10 minutes). A change that can alter anyone's menu (a report, a group, a
subscription, a user's roles or permissions; see signals.py) bumps a version number that is part of every key,
so all entries are stale at once and the next page builds the menu again. Changes of access need no bump: they
change the scope's property ids, which are in the key.

Uses the site cache (settings.CACHES). With the database cache that is one primary-key read per page instead
of the access queries; with a memory cache (e.g. Redis) no database read at all.
"""

import hashlib

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

VERSION_KEY = 'report_menu:version'


def _seconds() -> int:
    return int(getattr(settings, 'REPORT_MENU_CACHE_SECONDS', 600))


def enabled() -> bool:
    return _seconds() > 0


def version() -> int:
    value = cache.get(VERSION_KEY)
    if value is None:
        value = 1
        cache.add(VERSION_KEY, value, None)
    return value


def bump(**kwargs) -> None:
    """Make every cached menu stale (signal receiver, hence **kwargs)."""
    try:
        cache.incr(VERSION_KEY)
    except ValueError:      # not set yet (or evicted): any new value differs from the old keys
        cache.set(VERSION_KEY, int(timezone.now().timestamp()), None)


def key(user, property_ids) -> str:
    if property_ids is None:
        scope = 'all'
    else:
        scope = hashlib.sha1(','.join(map(str, sorted(property_ids))).encode()).hexdigest()[:16]
    return f'report_menu:{version()}:{user.pk}:{timezone.localdate():%Y%m%d}:{scope}'


def get(cache_key):
    return cache.get(cache_key)


def put(cache_key, menu) -> None:
    cache.set(cache_key, menu, _seconds())
