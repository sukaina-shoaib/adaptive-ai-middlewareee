import sqlite3
from .postgres_storage import postgres_enabled, postgres_connection
import json
import os
from pathlib import Path
from time import time
from uuid import uuid4

class ChatStorage:
    """Local POC history, scoped to the browser identity."""
    def __init__(self, path=None):
        self.path = path or os.getenv('ASKLY_CHAT_DB', str(Path(__file__).resolve().parents[1]/'chat_history.sqlite3'))
        if postgres_enabled():
            return
        with self.connect() as db:
            db.execute('PRAGMA journal_mode=WAL')
            db.execute('CREATE TABLE IF NOT EXISTS chats (id TEXT PRIMARY KEY, owner TEXT NOT NULL, title TEXT NOT NULL, messages TEXT NOT NULL, updated REAL NOT NULL)')
            db.execute('CREATE INDEX IF NOT EXISTS chats_owner ON chats(owner, updated)')

    def connect(self):
        if postgres_enabled():
            return postgres_connection({'chats': 'chat_history'})
        return sqlite3.connect(self.path, timeout=5)

    def list(self, owner):
        with self.connect() as db:
            return [dict(id=i,title=t,updated=u) for i,t,u in db.execute('SELECT id,title,updated FROM chats WHERE owner=? ORDER BY updated DESC LIMIT 100',(owner,))]

    def get(self, owner, id):
        with self.connect() as db:
            row=db.execute('SELECT title,messages FROM chats WHERE owner=? AND id=?',(owner,id)).fetchone()
        if not row: raise KeyError(id)
        return dict(id=id,title=row[0],messages=json.loads(row[1]))

    def save(self, owner, id, title, messages):
        with self.connect() as db:
            db.execute('INSERT INTO chats VALUES (?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET title=excluded.title,messages=excluded.messages,updated=excluded.updated WHERE chats.owner=excluded.owner',(id,owner,title,json.dumps(messages),time()))
            if not db.execute('SELECT 1 FROM chats WHERE id=? AND owner=?',(id,owner)).fetchone(): raise KeyError(id)
        return self.get(owner,id)

    def delete(self, owner, id):
        with self.connect() as db:
            db.execute('DELETE FROM chats WHERE owner=? AND id=?',(owner,id))
