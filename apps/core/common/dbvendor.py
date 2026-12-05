"""
Which database the portal runs on.

The portal's own tables work on PostgreSQL and MySQL. The hotel data (the ROI loader's schemas config,
reservation, etl and the dashboard views) exists only in PostgreSQL. On any other database the portal
runs without it: every reader of that data asks opera_data_available() first and returns nothing, so the
pages show their "no data" state instead of failing.
"""

from django.db import connection


def is_postgres() -> bool:
    return connection.vendor == 'postgresql'


def opera_data_available() -> bool:
    """False on MySQL (and any other non-PostgreSQL database): no loader schemas to read there."""
    return is_postgres()
