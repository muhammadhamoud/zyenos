"""
MySQL / MariaDB: make the portal database and its tables utf8mb4, so text such as "→", "é" or emoji can be stored.

A database created in cPanel (or with a server default of latin1) gives every new table that character set, and a
migration that inserts such text then fails with "Incorrect string value: '\\xE2\\x86\\x92 ...'". The connection is
already utf8mb4 (settings `_db_options`); this fixes the database default and converts the tables that are not.

Runs before every `migrate` (pre_migrate hook) and does nothing once everything is utf8mb4. By hand:
    python manage.py mysql_utf8mb4            # show what would change
    python manage.py mysql_utf8mb4 --convert  # convert now
"""

from django.db import DEFAULT_DB_ALIAS, connections

CHARSET, COLLATION = 'utf8mb4', 'utf8mb4_unicode_ci'


def plan(using: str = DEFAULT_DB_ALIAS) -> tuple[str | None, list[tuple[str, str]]]:
    """(database default collation if not utf8mb4, [(table, collation)] of tables not utf8mb4). Empty if not MySQL."""
    conn = connections[using]
    if conn.vendor != 'mysql':
        return None, []
    with conn.cursor() as c:
        c.execute('SELECT DEFAULT_COLLATION_NAME FROM information_schema.SCHEMATA WHERE SCHEMA_NAME = DATABASE()')
        row = c.fetchone()
        db_collation = row[0] if row and not row[0].startswith(CHARSET) else None
        c.execute("SELECT TABLE_NAME, TABLE_COLLATION FROM information_schema.TABLES "
                  "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_TYPE = 'BASE TABLE' "
                  "AND (TABLE_COLLATION IS NULL OR TABLE_COLLATION NOT LIKE %s) ORDER BY TABLE_NAME", [CHARSET + '%'])
        return db_collation, list(c.fetchall())


def convert(using: str = DEFAULT_DB_ALIAS, log=None) -> int:
    """Convert the database default and every non-utf8mb4 table. Returns the number of tables converted."""
    db_collation, tables = plan(using)
    if not db_collation and not tables:
        return 0
    conn = connections[using]
    qn = conn.ops.quote_name
    with conn.cursor() as c:
        c.execute('SELECT DATABASE()')
        name = c.fetchone()[0]
        if db_collation:
            c.execute(f'ALTER DATABASE {qn(name)} CHARACTER SET {CHARSET} COLLATE {COLLATION}')
            if log:
                log(f'database {name}: {db_collation} -> {COLLATION}')
        c.execute('SET FOREIGN_KEY_CHECKS = 0')  # linked columns differ in charset while their tables convert one by one
        try:
            for table, collation in tables:
                c.execute(f'ALTER TABLE {qn(table)} CONVERT TO CHARACTER SET {CHARSET} COLLATE {COLLATION}')
                if log:
                    log(f'table {table}: {collation} -> {COLLATION}')
        finally:
            c.execute('SET FOREIGN_KEY_CHECKS = 1')
    return len(tables)


_done: set[str] = set()


def before_migrate(sender, using=DEFAULT_DB_ALIAS, verbosity=1, **kwargs):
    """pre_migrate (sent once per app): convert once per `migrate` run, before any migration inserts text."""
    if using in _done:
        return
    _done.add(using)
    convert(using, log=print if verbosity else None)
