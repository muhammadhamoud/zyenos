# MySQL hosting without mysqlclient: PyMySQL stands in for it. Skipped where PyMySQL is not installed
# (PostgreSQL setups).
try:
    import pymysql
except ImportError:
    pymysql = None

if pymysql is not None:
    pymysql.version_info = (2, 2, 1, "final", 0)
    pymysql.__version__ = "2.2.1"
    pymysql.install_as_MySQLdb()
