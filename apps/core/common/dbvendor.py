"""
The two databases the portal talks to (config/settings/base.py, config/db_router.py).

- `default`, the portal: Django's tables. Any engine (PostgreSQL, MySQL/MariaDB, SQL Server, SQLite).
- `opera`, the hotel data: the ROI loader's schemas (config, reservation, etl, ...) and the dashboard views. Its
  SQL is PostgreSQL. It may sit on another server than the portal; nothing joins across the two.

Every reader of hotel data asks opera_data_available() first and returns nothing when it is False (no opera
database configured, not PostgreSQL, unreachable, or a test that does not use it), so pages show their
"no data" state instead of failing. Then it runs its SQL on opera_cursor(), inside opera_atomic() when a
failure must not spoil the rest of the request.
"""

import logging
import time

from django.conf import settings
from django.db import DatabaseError, connection, connections, transaction

log = logging.getLogger(__name__)

OPERA = 'opera'
_RETRY_SECONDS = 60
_down_until = 0.0


def is_postgres() -> bool:
    """The PORTAL database is PostgreSQL (raw SQL on portal tables may use PostgreSQL features)."""
    return connection.vendor == 'postgresql'


def opera_configured() -> bool:
    return OPERA in settings.DATABASES


def opera_db():
    """The connection to the hotel data database."""
    return connections[OPERA]


def opera_data_available() -> bool:
    """True when the hotel data can be read: an opera database is configured, it is PostgreSQL, and it answers.
    An unreachable server is not asked again for a minute, so a page does not wait on it for every reader."""
    global _down_until
    if not opera_configured():
        return False
    conn = connections[OPERA]
    if conn.vendor != 'postgresql':
        return False
    if conn.connection is not None:
        return True
    if time.monotonic() < _down_until:
        return False
    try:
        conn.ensure_connection()
    except AssertionError:   # a test that does not use the opera database (DatabaseOperationForbidden)
        return False
    except DatabaseError as exc:
        _down_until = time.monotonic() + _RETRY_SECONDS
        log.warning('Opera database unreachable, reading no hotel data for %ss: %s', _RETRY_SECONDS, exc)
        return False
    return True


def opera_cursor():
    return connections[OPERA].cursor()


def opera_atomic():
    """A transaction (or savepoint) on the opera database: an error inside it rolls back only that work."""
    return transaction.atomic(using=OPERA)
