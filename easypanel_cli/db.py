"""Optional MySQL access for the panel's database.

Requires `pymysql` (pip install pymysql); everything else in this package is
standard library only.
"""

from __future__ import annotations


def _pymysql():
    try:
        import pymysql  # type: ignore
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise RuntimeError(
            "MySQL support needs pymysql: pip install pymysql (or `pip install easypanel-cli[mysql]`)"
        ) from exc
    return pymysql


def connect(host: str, user: str, password: str, database: str = "", port: int = 3306):
    pymysql = _pymysql()
    kwargs = dict(host=host, user=user, password=password, port=port, charset="utf8mb4")
    if database:
        kwargs["database"] = database
    return pymysql.connect(**kwargs)


def query(conn, sql: str) -> tuple[list[str], list[tuple]]:
    with conn.cursor() as cur:
        cur.execute(sql)
        cols = [d[0] for d in (cur.description or [])]
        rows = cur.fetchall() if cur.description else []
    return cols, list(rows)


def execute(conn, sql: str) -> int:
    with conn.cursor() as cur:
        affected = cur.execute(sql)
    conn.commit()
    return affected
