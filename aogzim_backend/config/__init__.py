"""
Makes MySQL work without a C compiler.

`mysqlclient`, the driver Django documents first, is a C extension. cPanel
shared hosting has no compiler and no MySQL development headers, so installing
it fails at `pip install` with a wall of gcc output. PyMySQL is pure Python and
presents the same API, and this call is what lets Django find it under the name
it expects.

It has to run before Django touches the database, which is why it is here in
the settings package rather than anywhere more obvious.
"""

try:
    import pymysql
except ImportError:  # pragma: no cover - SQLite installs do not need it
    pass
else:
    pymysql.install_as_MySQLdb()
