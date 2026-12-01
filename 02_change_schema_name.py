"""Move the base tables in one MySQL schema to a new schema.

Install PyMySQL with `pip install pymysql` before running this script.
Only base tables are selected. Views, routines, and permissions need separate
handling. MySQL may reject moving tables that have triggers across schemas.
"""

import pymysql


# Enter your MySQL connection details and schema names before running.
old_db = "old_schema_name"
new_db = "new_schema_name"
PASSWORD = "enter_your_password"


def quote_identifier(name):
    """Quote a MySQL schema or table name, including embedded backticks."""
    return f"`{name.replace('`', '``')}`"


if old_db == new_db:
    raise ValueError("기존 스키마와 새 스키마의 이름이 같아서는 안 됩니다.")

conn = pymysql.connect(
    host="127.0.0.1",
    port=3306,
    user="root",
    password=PASSWORD,
    charset="utf8mb4",
)

try:
    with conn.cursor() as cursor:
        cursor.execute(
            "SELECT SCHEMA_NAME FROM information_schema.SCHEMATA "
            "WHERE SCHEMA_NAME = %s",
            (old_db,),
        )
        if cursor.fetchone() is None:
            raise ValueError(f"기존 스키마가 없습니다: {old_db}")

        cursor.execute(
            f"CREATE DATABASE IF NOT EXISTS {quote_identifier(new_db)} "
            "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
        )

        cursor.execute(
            "SELECT TABLE_NAME FROM information_schema.TABLES "
            "WHERE TABLE_SCHEMA = %s AND TABLE_TYPE = 'BASE TABLE'",
            (old_db,),
        )
        tables = [row[0] for row in cursor.fetchall()]

        if not tables:
            print("이동할 테이블이 없습니다.")
        else:
            cursor.execute(
                "SELECT TABLE_NAME FROM information_schema.TABLES "
                "WHERE TABLE_SCHEMA = %s",
                (new_db,),
            )
            existing_tables = {row[0] for row in cursor.fetchall()}
            conflicts = sorted(existing_tables.intersection(tables))
            if conflicts:
                raise ValueError(f"새 스키마에 같은 이름의 테이블이 있습니다: {conflicts}")

            rename_clauses = ", ".join(
                f"{quote_identifier(old_db)}.{quote_identifier(table)} TO "
                f"{quote_identifier(new_db)}.{quote_identifier(table)}"
                for table in tables
            )
            cursor.execute(f"RENAME TABLE {rename_clauses}")
            print(f"{len(tables)}개 테이블 이동 완료: {old_db} -> {new_db}")
finally:
    conn.close()
