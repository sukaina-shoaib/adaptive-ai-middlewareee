import sqlite3
from .postgres_storage import postgres_enabled, postgres_connection
from contextlib import contextmanager


class SQLiteStorage:
    def __init__(self, db_path):
        self.db_path = db_path
        if postgres_enabled():
            return
        with self.connection() as db:
            db.executescript('''CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS records(id INTEGER PRIMARY KEY, session_id TEXT REFERENCES sessions(id) ON DELETE CASCADE, text TEXT);
            CREATE INDEX IF NOT EXISTS records_session_idx ON records(session_id,id);
            CREATE TABLE IF NOT EXISTS exact_results(cache_key TEXT PRIMARY KEY, result_json TEXT);''')
    @contextmanager
    def connection(self):
        if postgres_enabled():
            with postgres_connection({
                'sessions': 'prompt_sessions',
                'records': 'prompt_records',
                'exact_results': 'exact_results'
            }) as db:
                yield db
            return
        db = sqlite3.connect(self.db_path)
        db.execute('PRAGMA foreign_keys=ON')
        try:
            with db:
                yield db
        finally:
            db.close()


