
import os
import re
from contextlib import contextmanager


def postgres_enabled():
    return os.getenv("ASKLY_DB_BACKEND", "sqlite") == "postgres"


class Result:
    def __init__(self, cursor):
        self.cursor = cursor

    def normalize(self, row):
        if row is None:
            return None
        return tuple(
            bytes(v) if isinstance(v, memoryview) else v
            for v in row
        )

    def fetchone(self):
        return self.normalize(self.cursor.fetchone())

    def fetchall(self):
        return [self.normalize(r) for r in self.cursor.fetchall()]

    def __iter__(self):
        for row in self.cursor:
            yield self.normalize(row)


class PostgresConnection:
    def __init__(self, conn, tables):
        self.conn = conn
        self.tables = tables

    def execute(self, query, params=()):
        query = query.strip()

        if query.startswith("INSERT OR IGNORE INTO sources"):
            query = (
                "INSERT INTO sources "
                "(owner,chat,id,kind,filename,prompt,text,parents,error) "
                "VALUES (?,?,?,?,?,?,?,?,?) "
                "ON CONFLICT (owner,chat,id) DO NOTHING"
            )

        elif query.startswith("INSERT OR REPLACE INTO exact_results"):
            query = (
                "INSERT INTO exact_results "
                "(cache_key,result_json) VALUES (?,?) "
                "ON CONFLICT (cache_key) DO UPDATE "
                "SET result_json=excluded.result_json"
            )

        query = query.replace("ORDER BY rowid", "ORDER BY source_order")

        for old, new in self.tables.items():
            query = re.sub(
                r"\b" + re.escape(old) + r"\b",
                "askly." + new,
                query
            )

        query = query.replace("?", "%s")

        cur = self.conn.cursor()
        cur.execute(query, params)
        return Result(cur)

    def commit(self):
        self.conn.commit()


@contextmanager
def postgres_connection(tables):
    import psycopg2

    url = os.environ["SUPABASE_DB_URL"]

    conn = psycopg2.connect(
        url,
        sslmode="require",
        connect_timeout=15,
        options="-c extra_float_digits=3"
    )

    try:
        yield PostgresConnection(conn, tables)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
