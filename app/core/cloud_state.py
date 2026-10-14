"""Cloud Storage object writes and renewable leases for the existing state bucket.

The mounted volume remains available for media. JSON uses the object API so an
update replaces one complete object, without relying on FUSE rename or flock.
"""
import hashlib
import json
import os
import threading
import time
import uuid
from functools import lru_cache
from pathlib import Path

_observed = threading.local()


def reset_observations():
    _observed.generations = {}


def generations():
    if not hasattr(_observed, 'generations'):
        reset_observations()
    return _observed.generations


def object_name(path):
    if not os.environ.get('ARBY_STATE_BUCKET'):
        return None
    root = Path(os.path.abspath(os.environ.get('ARBY_STATE_ROOT', '/app/state')))
    try:
        return Path(os.path.abspath(path)).relative_to(root).as_posix()
    except ValueError:
        return None


@lru_cache(maxsize=1)
def bucket():
    from google.cloud import storage
    return storage.Client().bucket(os.environ['ARBY_STATE_BUCKET'])


def read_text(name):
    from google.api_core.exceptions import NotFound, PreconditionFailed
    for attempt in range(3):
        blob = bucket().blob(name)
        try:
            blob.reload(timeout=15)
            content = blob.download_as_text(if_generation_match=blob.generation, timeout=15)
            generations()[name] = blob.generation
            return content
        except NotFound as error:
            generations()[name] = 0
            raise FileNotFoundError(name) from error
        except PreconditionFailed:
            if attempt == 2:
                raise ValueError('This data is being updated. Please retry in a moment.')


def write_text(name, content):
    from google.api_core.exceptions import NotFound, PreconditionFailed
    blob = bucket().blob(name)
    generation = generations().get(name)
    if generation is None:
        try:
            blob.reload(timeout=15)
            generation = blob.generation
        except NotFound:
            generation = 0
    try:
        blob.upload_from_string(content, content_type='application/json' if name.endswith('.json') else 'text/plain; charset=utf-8',
                                if_generation_match=generation, timeout=15)
        generations()[name] = blob.generation
    except PreconditionFailed as error:
        raise ValueError('This data changed while saving. Reload and try again; your draft is preserved.') from error


class Lease:
    """Generation-conditional lease; expired or unrenewable owners stop writing."""
    ttl = 120

    def __init__(self, name):
        self.blob = bucket().blob('.arby-locks/' + hashlib.sha256(name.encode()).hexdigest())
        self.owner = uuid.uuid4().hex
        self.generation = None
        self.expires = 0
        self.lost = False
        self.mutex = threading.Lock()
        self.stop = threading.Event()

    def _claim(self, generation):
        expires = time.time() + self.ttl
        self.blob.upload_from_string(json.dumps({'owner': self.owner, 'expires': expires}),
                                     if_generation_match=generation, timeout=10, retry=None)
        self.generation = self.blob.generation
        self.expires = expires

    def acquire(self):
        from google.api_core.exceptions import NotFound, PreconditionFailed
        deadline = time.monotonic() + 30
        while True:
            try:
                try:
                    self.blob.reload(timeout=10)
                    generation = self.blob.generation
                    previous = json.loads(self.blob.download_as_text(if_generation_match=generation, timeout=10))
                    if previous.get('expires', 0) > time.time():
                        raise BlockingIOError()
                except NotFound:
                    generation = 0
                self._claim(generation)
                break
            except (PreconditionFailed, BlockingIOError):
                if time.monotonic() >= deadline:
                    raise ValueError('Another operation is saving. Please retry in a moment.')
                time.sleep(.25)
        self.worker = threading.Thread(target=self._renew, daemon=True)
        self.worker.start()
        return self

    def _renew(self):
        while not self.stop.wait(20):
            with self.mutex:
                if self.stop.is_set():
                    return
                try:
                    self.check()
                    self._claim(self.generation)
                except Exception:
                    self.lost = True
                    return

    def check(self):
        if self.lost or time.time() >= self.expires - 20:
            raise ValueError('The connection to storage was interrupted. Retry before saving more changes.')

    def release(self):
        self.stop.set()
        with self.mutex:
            try:
                self.blob.delete(if_generation_match=self.generation, timeout=10, retry=None)
            except Exception:
                # The lease expires if release fails. Never delete another owner.
                pass
