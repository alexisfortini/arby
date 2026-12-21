"""Atomic, optimistic transactions over existing named kitchen documents.

Local installations use SQLite; Cloud Run uses Firestore. Legacy files are read
only when a document has never been migrated. Tombstones prevent resurrection.
No provider call or browser wait holds a database transaction open.
"""
import hashlib
import os
import sqlite3
import threading
import uuid
import zlib
from app.core import trial
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

from app.core.paths import data_home, COLLECTION, BETA

ROOT = data_home() / 'state'
_local = threading.local()
CHUNK = 600_000

def name_for(path):
    # These are logical document names. Resolving symlinks would stat every
    # component on the remote media mount for every database read.
    try: name = Path(os.path.abspath(path)).relative_to(ROOT).as_posix()
    except ValueError: return None
    return name if name.endswith(('.json','.txt')) else None

def begin_request_reads():
    _local.request_reads = {}

def end_request_reads():
    _local.request_reads = None

def backend():
    return os.environ.get('ARBY_DATABASE','sqlite')

@lru_cache(maxsize=1)
def client():
    from google.cloud import firestore
    return firestore.Client(database=os.environ.get('ARBY_FIRESTORE_DATABASE','arby'))

def ref(name):
    return client().collection(COLLECTION).document(hashlib.sha256(name.encode()).hexdigest())

@contextmanager
def connection():
    ROOT.mkdir(parents=True,exist_ok=True)
    db = sqlite3.connect(str(ROOT/'arby.sqlite3'),timeout=30)
    db.execute('PRAGMA journal_mode=WAL')
    db.execute('CREATE TABLE IF NOT EXISTS documents (name TEXT PRIMARY KEY, version TEXT NOT NULL, content BLOB)')
    db.commit()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

def load(name):
    guest = trial.PREFIX.fullmatch(name)
    if guest:
        return trial.load(guest)
    if backend() == 'firestore':
        snapshot = ref(name).get(timeout=20)
        if not snapshot.exists: return None,None,None
        meta = snapshot.to_dict()
        if meta.get('deleted'): return meta['version'],None,meta
        packed = meta.get('content')
        if packed is None:
            parts = list(client().get_all([ref(name).collection('chunks').document(key) for key in meta['chunks']]))
            indexed = {p.id:p.to_dict()['content'] for p in parts if p.exists}
            if len(indexed) != len(meta['chunks']): raise ValueError('A saved document needs repair. No changes were made.')
            packed = b''.join(indexed[key] for key in meta['chunks'])
        return meta['version'],zlib.decompress(packed).decode('utf-8'),meta
    with connection() as db:
        row = db.execute('SELECT version,content FROM documents WHERE name=?',(name,)).fetchone()
    return (row[0],zlib.decompress(row[1]).decode('utf-8') if row[1] is not None else None,None) if row else (None,None,None)

class WriteConflict(ValueError):
    """The atomic operation stopped before writing anything."""


class UnitOfWork:
    def __init__(self):
        self.reads = {}; self.pending = {}; self.failed = False

    def read(self,name,legacy):
        if name in self.pending: return self.pending[name]
        if name not in self.reads:
            version, content, meta = load(name)
            if version is None and not BETA: content = legacy()
            self.reads[name] = (version,content,meta)
        return self.reads[name][1]

    def write(self,name,content):
        if name not in self.reads:
            self.reads[name] = load(name)
        self.pending[name] = content

    def commit(self):
        if self.failed or not self.pending or trial.commit(self): return
        conflict = 'This kitchen changed in another window. Reload before retrying. Unsaved editor drafts remain in this browser.'
        if backend() == 'firestore':
            from google.cloud import firestore
            @firestore.transactional
            def apply(transaction):
                for name,(version,_,_) in self.reads.items():
                    snapshot = ref(name).get(transaction=transaction)
                    actual = snapshot.to_dict().get('version') if snapshot.exists else None
                    if actual != version: raise WriteConflict(conflict)
                total = 0
                for name,content in self.pending.items():
                    version = uuid.uuid4().hex
                    packed = zlib.compress(content.encode('utf-8')) if content is not None else b''
                    total += len(packed)
                    if total > 7_000_000: raise ValueError('This change is too large for one transaction. Import a smaller batch.')
                    metadata = {'name':name,'version':version,'deleted':content is None}
                    if len(packed) <= CHUNK: metadata['content'] = packed
                    else:
                        metadata['chunks'] = []
                        for index,start in enumerate(range(0,len(packed),CHUNK)):
                            key = version+'-'+str(index); metadata['chunks'].append(key)
                            transaction.set(ref(name).collection('chunks').document(key),{'content':packed[start:start+CHUNK]})
                    transaction.set(ref(name),metadata)
                    for old in (self.reads[name][2] or {}).get('chunks',[]):
                        transaction.delete(ref(name).collection('chunks').document(old))
            apply(client().transaction(max_attempts=3))
        else:
            with connection() as db:
                db.execute('BEGIN IMMEDIATE')
                for name,(version,_,_) in self.reads.items():
                    row = db.execute('SELECT version FROM documents WHERE name=?',(name,)).fetchone()
                    if (row[0] if row else None) != version: raise WriteConflict(conflict)
                for name,content in self.pending.items():
                    db.execute('INSERT OR REPLACE INTO documents VALUES (?,?,?)',(name,uuid.uuid4().hex,zlib.compress(content.encode('utf-8')) if content is not None else None))

@contextmanager
def atomic():
    active = getattr(_local,'work',None)
    if active:
        yield active
        return
    work = _local.work = UnitOfWork()
    try:
        yield work
        work.commit()
    finally:
        _local.work = None
        cached = getattr(_local,'request_reads',None)
        if cached is not None:
            for name in work.pending:
                cached.pop(name,None)

def read(name,legacy):
    active = getattr(_local,'work',None)
    if active: return active.read(name,legacy)
    cached = getattr(_local,'request_reads',None)
    if cached is not None and name in cached:
        return cached[name]
    version,content,_ = load(name)
    content = legacy() if version is None and not BETA else content
    if cached is not None:
        cached[name] = content
    return content

def write(name,content):
    with atomic() as work: work.write(name,content)

def discard():
    active = getattr(_local,'work',None)
    if active: active.failed = True

def remove_prefix(prefix,preserve=()):
    """Tombstone database documents as part of an explicitly requested data wipe."""
    if backend() == 'firestore':
        from google.cloud.firestore_v1.base_query import FieldFilter
        query=client().collection(COLLECTION).where(filter=FieldFilter('name','>=',prefix)).where(filter=FieldFilter('name','<',prefix+'\uf8ff'))
        names=[row.to_dict()['name'] for row in query.stream()]
    else:
        with connection() as db: names=[row[0] for row in db.execute('SELECT name FROM documents WHERE name LIKE ?',(prefix+'%',))]
    with atomic():
        for name in names:
            if name[len(prefix):] not in preserve: write(name,None)
