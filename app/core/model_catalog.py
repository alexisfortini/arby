"""Account-local model metadata. Refreshes never submit a prompt or open a custom endpoint."""
import re
import time
from datetime import date

from app.core.storage import file_lock, read_json, write_json


REFRESH_INTERVAL = 24 * 3600
RETRY_INTERVAL = 15 * 60
_PREFIXES = {
    'google': ('gemini-',),
    'openai': ('gpt-', 'o1', 'o3', 'o4'),
    'anthropic': ('claude-',),
    'xai': ('grok-',),
}
_SPECIALIZED = re.compile(
    r'(?:^|[._-])(?:image|imagine|audio|music|embed\w*|live|realtime|video|tts|transcrib\w*|'
    r'search|codex|moderation|research|computer|robotics|translate|voice|nano-banana|'
    r'web|browser|agent|diarize|vision-preview|instruct|chat-latest)(?:[._-]|$)'
)


def _model_id(provider, model):
    if provider == 'google':
        mid = (getattr(model, 'name', '') or '').removeprefix('models/')
        actions = getattr(model, 'supported_actions', None)
        if actions is not None and 'generateContent' not in actions:
            return None
        if mid == 'gemini-4-argon':
            # Deprecated and automatically redirected to Carbon at a different price.
            return None
    else:
        mid = getattr(model, 'id', '')
    if not isinstance(mid, str) or not mid.startswith(_PREFIXES[provider]):
        return None
    if not re.fullmatch(r'[a-z0-9][a-z0-9._-]{1,159}', mid) or _SPECIALIZED.search(mid):
        return None
    if re.search(r'\d{4}-\d{2}-\d{2}|\d{8}$', mid):
        return None
    if getattr(model, 'lifecycle', 'active') != 'active':
        return None
    sunset = getattr(model, 'shutdown_date', None)
    if sunset and str(sunset)[:10] <= date.today().isoformat():
        return None
    structured = getattr(getattr(model, 'capabilities', None), 'structured_outputs', None)
    return None if getattr(structured, 'supported', True) is False else mid


def fetch_models(name, provider):
    """SDK pagers supply subsequent pages, with a short timeout on every GET."""
    api = provider.client.models
    if name == 'google':
        pages = api.list(config={'page_size': 100, 'http_options': {'timeout': 5000}})
    elif name == 'anthropic':
        pages = api.list(limit=100, lifecycle=['active'], timeout=5)
    else:
        pages = api.list(timeout=5)
    models = {}
    for index, model in enumerate(pages):
        if index >= 500 or len(models) >= 100:
            break
        mid = _model_id(name, model)
        if mid:
            title = getattr(model, 'display_name', '') or mid
            models[mid] = ' '.join(title.split())[:128]
    return models


def refresh_due(entry, now, automatic=True):
    """Coalesce simultaneous page loads and throttle manual refreshes briefly."""
    interval = REFRESH_INTERVAL if entry.get('success') else RETRY_INTERVAL
    return 'started' not in entry or now - entry['started'] >= (interval if automatic else 30)


def claim_refresh(path, providers, automatic):
    # Release the transaction before talking to providers. A subsequent key
    # change clears that provider's claim, invalidating any pending results.
    with file_lock(path):
        cache = read_json(path, {})
        now = time.time()
        names = [name for name in providers if refresh_due(cache.get(name, {}), now, automatic)]
        if names:
            for name in names:
                cache.setdefault(name, {}).update(started=now, success=False)
            write_json(path, cache)
        return now, names


def finish_refresh(path, started, fetched):
    if not fetched:
        return
    with file_lock(path):
        cache = read_json(path, {})
        changed = False
        for name, models in fetched.items():
            if cache.get(name, {}).get('started') == started:
                cache[name].update(success=True, models=models)
                changed = True
        if changed:
            write_json(path, cache)
