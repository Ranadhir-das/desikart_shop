try:
    import pymysql

    pymysql.version_info = (1, 4, 6, "final", 0)
    pymysql.install_as_MySQLdb()
except ImportError:
    # SQLite is the default database backend; PyMySQL is only needed when using MySQL.
    pass
