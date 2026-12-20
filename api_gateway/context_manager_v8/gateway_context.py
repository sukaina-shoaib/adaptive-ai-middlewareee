"""Gateway-owned persistence and V8 selection. No LLM calls or layer changes."""
import asyncio
import json
import os
import sqlite3
from .postgres_storage import postgres_enabled, postgres_connection
from contextlib import closing
from pathlib import Path
from threading import RLock

from . import ContextManager, ConversationMemory, HybridAnalyzer
from .extract import extract_text

class ContextCoordinator:
    def __init__(self, models, db_path, budget=2000, selector=None):
        self.models = models
        self.selector = selector if selector is not None else ContextManager(models, budget)
        self.db_path = str(db_path)
        self.lock = RLock()
        if postgres_enabled():
            return
        with self.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS sources ('
                       'owner TEXT NOT NULL, chat TEXT NOT NULL, id TEXT NOT NULL, '
                       'kind TEXT NOT NULL, filename TEXT NOT NULL, prompt TEXT NOT NULL, '
                       'text TEXT NOT NULL, parents TEXT NOT NULL, error TEXT NOT NULL, '
                       'PRIMARY KEY(owner,chat,id))')
            db.commit()

    @classmethod
    def from_environment(cls):
        import nltk
        import spacy
        from nltk.corpus import wordnet
        from num2words import num2words
        from rank_bm25 import BM25L
        # Offline runtime: dependencies and corpora must already be installed.
        wordnet.ensure_loaded()
        nlp = spacy.load(os.getenv('ASKLY_V8_SPACY_MODEL','en_core_web_sm'), disable=['ner'])
        if not {'parser','tagger','lemmatizer'}.issubset(nlp.pipe_names):
            raise RuntimeError('V8 requires an English spaCy parser, tagger and lemmatizer')
        return cls(HybridAnalyzer(nlp, wordnet, num2words, BM25L),
                   os.getenv('ASKLY_CONTEXT_DB', str(Path(__file__).resolve().parents[1]/'context_v8.sqlite3')),
                   int(os.getenv('ASKLY_V8_CONTEXT_BUDGET','2000')))

    def connect(self):
        if postgres_enabled():
            return postgres_connection({'sources': 'context_sources'})
        return closing(sqlite3.connect(self.db_path, timeout=10))

    @staticmethod
    def scope(c):
        return c.owner, c.chat_id or c.session_id

    def rows(self, c):
        with self.connect() as db:
            return db.execute('SELECT id,kind,filename,prompt,text,parents,error FROM sources '
                              'WHERE owner=? AND chat=? ORDER BY rowid', self.scope(c)).fetchall()

    def save(self, c, id, kind, filename, prompt, text, parents=(), error=''):
        with self.lock, self.connect() as db:
            # Idempotent for clarification, retry, and repeated confirmation.
            db.execute('INSERT OR IGNORE INTO sources VALUES (?,?,?,?,?,?,?,?,?)',
                       (*self.scope(c),id,kind,filename,prompt,text,json.dumps(parents),error))
            db.commit()

    async def ingest(self, c, services):
        known = {row[0] for row in await asyncio.to_thread(self.rows,c)}
        for a in c.processed.get('attachments',[]):
            id = a['attachment_id']
            if id in known:
                continue
            filename = a['filename']
            try:
                raw = await services.fetch_attachment(c,id)
                text = await asyncio.to_thread(extract_text,filename,raw)
                error = ''
            except Exception:
                # Retain upload identity/order but never pass metadata as text.
                text, error = '', 'Text unavailable for this source; upload an extractable version.'
            await asyncio.to_thread(self.save,c,id,'document',filename,'',text,(),error)
            known.add(id)

    def select(self,c):
        with self.lock:
            rows = self.rows(c)
            memory = ConversationMemory(self.models, c.chat_id or c.session_id)
            unavailable = {}
            for id,kind,filename,prompt,text,parents,error in rows:
                if kind == 'document':
                    memory.add_document(id,filename,text)
                    if error: unavailable[id] = filename
                else:
                    memory.add_turn(id,prompt,text,json.loads(parents))
            decision = self.selector.select(memory,c.processed['text'])
            ids = decision.get('selected',[])
            missing = [unavailable[id] for id in ids if id in unavailable]
            if missing:
                decision = dict(status='clarify',selected=[],payload=[],context_tokens=0,
                    reason='Cannot read ' + ', '.join(missing) + '. Please upload an extractable text version.')
            source_types = {
                row[0]: row[1] for row in rows
            }
            decision["source_types"] = {
                key: source_types[key]
                for key in decision.get("selected", [])
                if key in source_types
            }
            return decision

    def record_final_response(self,c,response):
        """Server-only future handoff: call after actual final synthesis, not PE."""
        if not isinstance(response,str) or not response.strip():
            raise ValueError('A nonempty final response is required')
        with self.lock:
            if c.context_decision.get('status') not in {'independent','selected'}:
                raise ValueError('No resolved context decision')
            ids = c.context_decision['selected']
            available = {row[0] for row in self.rows(c)}
            if not available.issuperset(ids):
                raise ValueError('Referenced context no longer exists')
            self.save(c,'reply:'+c.request_id,'message','',c.processed['text'],response,ids)

    def delete(self,owner,chat_id):
        with self.lock, self.connect() as db:
            db.execute('DELETE FROM sources WHERE owner=? AND chat=?',(owner,chat_id))
            db.commit()
