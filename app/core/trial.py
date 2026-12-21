"""Small, bounded, process-local kitchens for trying RB without an account.

Trials never share an account, live in Firestore, or read legacy files. A restart
can end a trial. Creating an account copies only portable kitchen documents.
"""
import contextlib
import re
import secrets
import threading
import time

PREFIX = re.compile(r"^users/(trial-[0-9a-f]{32})/([^/]+)$")
TTL = 2 * 60 * 60
MAX_TRIALS = 64
MAX_BYTES = 1_000_000
TRANSFER = {'calendar.json', 'cookbook.json', 'custom_groceries.json', 'inventory.json',
            'preferences.json', 'ideas.txt', 'conversations.json', 'history.json',
            'plan_templates.json', 'kitchen_progress.json', 'schedule_config.json',
            'recipe_revisions.json', 'recipe_trash.json'}
_lock = threading.RLock()
_sessions = {}


def start():
    with _lock:
        now = time.monotonic()
        for key in [key for key, row in _sessions.items() if row['until'] <= now]:
            del _sessions[key]
        if len(_sessions) >= MAX_TRIALS:
            raise ValueError('All guest kitchens are in use. Sign in or try again later.')
        key = 'trial-' + secrets.token_hex(16)
        _sessions[key] = {'until': now + TTL, 'docs': {}}
        return key


def active(identity):
    with _lock:
        row = _sessions.get(identity, {})
        return 'docs' in row and row.get('until', 0) > time.monotonic()


def end(identity):
    with _lock:
        _sessions.pop(identity, None)


def _documents(identity):
    if not active(identity):
        raise ValueError('This temporary kitchen ended. Start another or sign in to save your work.')
    return _sessions[identity]['docs']


def load(match):
    with _lock:
        identity, name = match.groups()
        return _documents(identity).get(name, (0, None, None))


def commit(work):
    """Commit all trial writes together, enforcing the normal version checks."""
    keys = [PREFIX.fullmatch(name) for name in work.pending]
    if not any(keys):
        return False
    if not all(keys) or len({k[1] for k in keys}) > 1:
        raise ValueError('Guest changes can only update your temporary kitchen.')
    with _lock:
        docs = _documents(keys[0][1])
        for name, row in work.reads.items():
            key = PREFIX.fullmatch(name)
            if key and load(key)[0] != row[0]:
                raise ValueError('Your kitchen changed. Reload and try again.')
        new = dict(docs)
        for name, value in work.pending.items():
            filename = PREFIX.fullmatch(name)[2]
            new[filename] = (work.reads[name][0] + 1, value, None)
        if sum(len((row[1] or '').encode()) for row in new.values()) > MAX_BYTES:
            raise ValueError('Your temporary kitchen is full. Create an account to save more.')
        docs.update(new)
        return True


def transfer(identity, destination):
    from app.core.storage import write_text
    import os
    with _lock:
        snapshot = dict(_documents(identity))
    for filename, (_, content, _) in snapshot.items():
        if filename in TRANSFER and content is not None:
            write_text(os.path.join(destination, filename), content)


def claim(identity, user_id):
    """Freeze a guest's work on sign-in. Old guest cookies can no longer read it."""
    from app.core.guest_import import unpack, choices
    with _lock:
        if not active(identity):
            return None
        row = _sessions[identity]
        pending = unpack(row['docs'])
        options = choices(pending)
        if not options:
            end(identity)
            return None
        row.pop('docs')
        row.update(destination=user_id, pending=pending, options=options)
        return identity


def offer(identity, user_id):
    with _lock:
        row = _sessions.get(identity, {})
        if row.get('destination') == user_id and row.get('until', 0) > time.monotonic():
            return row.get('options')


@contextlib.contextmanager
def pickup(identity, user_id):
    """Hold one reservation until the destination transaction has committed."""
    with _lock:
        if not offer(identity, user_id):
            raise ValueError('This guest kitchen is no longer available.')
        row = _sessions[identity]
        if row.get('busy'):
            raise ValueError('Guest items are already being saved.')
        row['busy'] = True
    try:
        yield row['pending']
    except BaseException:
        with _lock:
            row.pop('busy', None)
        raise
    else:
        end(identity)
