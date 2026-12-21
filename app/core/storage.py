"""Atomic UTF-8 persistence and per-file locks across threads and worker processes."""
import json
import os
import tempfile
import threading
import hashlib
from pathlib import Path
import time
from contextlib import contextmanager
from functools import wraps
from app.core import cloud_state
from app.core import document_store

_locks = {}
_guard = threading.Lock()
_held = threading.local()

def transaction(attribute):
    def decorate(method):
        @wraps(method)
        def wrapped(self, *args, **kwargs):
            with file_lock(getattr(self, attribute)):
                return method(self, *args, **kwargs)
        return wrapped
    return decorate

@contextmanager
def file_lock(path):
    with document_store.atomic():
        with _legacy_lock(path):
            yield

@contextmanager
def _legacy_lock(path):
    key = os.path.normcase(os.path.abspath(os.fspath(path)))
    logical = document_store.name_for(path)
    if ((logical and document_store.trial.PREFIX.fullmatch(logical))
            or os.path.basename(key).startswith('trial-')):
        # The in-memory trial store serializes commits and checks read versions.
        yield
        return
    with _guard:
        lock = _locks.setdefault(key, threading.RLock())
    if not lock.acquire(timeout=30):
        raise ValueError('Another operation is still saving. Please try again shortly.')
    active = getattr(_held, 'paths', None)
    if active is None:
        active = _held.paths = set()
    handle = None
    owns = key not in active
    cloud_lease = None
    try:
        if owns:
            if document_store.backend() == 'firestore':
                active.add(key)
                try: yield
                finally: active.discard(key)
                return
            cloud_name = cloud_state.object_name(key)
            if cloud_name is not None:
                cloud_lease = cloud_state.Lease(cloud_name).acquire()
                active.add(key)
                leases = getattr(_held, 'leases', None)
                if leases is None:
                    leases = _held.leases = []
                leases.append(cloud_lease)
                yield
                return
            # Keep locks outside user directories. An open Windows file handle
            # inside a kitchen would prevent deletion of that kitchen.
            directory = os.path.dirname(key)
            if Path(key).is_relative_to(document_store.ROOT):
                directory = os.path.join(document_store.ROOT, '.locks')
            elif os.path.isdir(key):
                directory = key
            os.makedirs(directory, exist_ok=True)
            lock_path = os.path.join(directory, '.lock-' + hashlib.sha256(key.encode()).hexdigest()[:24])
            handle = open(lock_path, 'a+b')
            if os.path.getsize(lock_path) == 0:
                handle.write(b'0'); handle.flush()
            deadline = time.monotonic() + 30
            while True:
                try:
                    handle.seek(0)
                    if os.name == 'nt':
                        import msvcrt
                        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                    else:
                        import fcntl
                        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise ValueError('Another operation is still saving. Please try again shortly.')
                    time.sleep(.05)
            active.add(key)
        yield
    finally:
        if cloud_lease:
            _held.leases.remove(cloud_lease)
            active.discard(key)
            cloud_lease.release()
        if owns and handle:
            if key in active:
                active.remove(key)
                handle.seek(0)
                if os.name == 'nt':
                    import msvcrt
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle, fcntl.LOCK_UN)
            handle.close()
        lock.release()

def read_json(path, default):
    content = read_text(path, None)
    return default if content is None else json.loads(content)

def _legacy_read_text(path):
    try:
        cloud_name = cloud_state.object_name(path)
        if cloud_name is not None:
            return cloud_state.read_text(cloud_name)
        with open(path, encoding='utf-8') as stream:
            return stream.read()
    except FileNotFoundError:
        return None


def read_text(path, default=''):
    name = document_store.name_for(path)
    content = document_store.read(name,lambda: _legacy_read_text(path)) if name else _legacy_read_text(path)
    return default if content is None else content

def path_exists(path):
    if document_store.name_for(path): return read_text(path,None) is not None
    return os.path.exists(path)

def delete_file(path):
    name = document_store.name_for(path)
    if name: document_store.write(name,None)
    elif os.path.exists(path): os.unlink(path)


def write_text(path, content):
    with file_lock(path):
        name = document_store.name_for(path)
        if name:
            document_store.write(name,content)
            return
        cloud_name = cloud_state.object_name(path)
        if cloud_name is not None:
            for lease in getattr(_held, 'leases', []):
                lease.check()
            cloud_state.write_text(cloud_name, content)
            return
        directory = os.path.dirname(os.path.abspath(path))
        descriptor, temporary = tempfile.mkstemp(prefix='.arby-', suffix='.tmp', dir=directory)
        try:
            with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

def write_json(path, data):
    """Replace a complete file; a failed write leaves the previous file intact."""
    if document_store.name_for(path):
        write_text(path,json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False))
        return
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with file_lock(path):
        cloud_name = cloud_state.object_name(path)
        if cloud_name is not None:
            for lease in getattr(_held, 'leases', []):
                lease.check()
            cloud_state.write_text(cloud_name, json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False))
            return
        descriptor, temporary = tempfile.mkstemp(prefix='.arby-', suffix='.tmp', dir=directory)
        try:
            with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
                json.dump(data, stream, ensure_ascii=False, indent=2, allow_nan=False)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
