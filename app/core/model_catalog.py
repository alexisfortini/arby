"""Account-local model metadata. Refreshes never submit a prompt or open a custom endpoint."""
import re
import time
from datetime import date

from app.core.storage import file_lock, read_json, write_json


REFRESH_INTERVAL = 24 * 3600
RETRY_INTERVAL = 15 * 60

# The generation number belongs in the display name only.
HELIUM_ID = 'gemini-helium'
HELIUM_LABEL = 'Gemini 4 Helium'

# Display order only. Settings, imports and existing conversations keep access
# to the full connected catalog, including explicitly selected custom models.
CHAT_PICKS = {
    'google': (HELIUM_ID, 'gemini-4-hydrogen', 'gemini-4-neon', 'gemini-4-carbon'),
    'openai': ('gpt-6.3-astra', 'gpt-6.2-sol', 'gpt-6.1-terra'),
    'anthropic': ('claude-sonnet-5-5', 'claude-opus-5-5', 'claude-fable-5-2'),
}


def _grok_version(mid):
    # Only numbered general-purpose releases, never a dated, code, media,
    # or experimental variant. Grok 4.20 was the name of the 4.2 generation.
    if not re.fullmatch(r'grok-\d{1,2}(?:\.\d{1,2}){0,2}', mid):
        return ()
    version = tuple(map(int, mid[5:].split('.')))
    return (4, 2) if version == (4, 20) else version


def chat_picks(models):
    """Filter to usable, provider-owned options and rank in menu order."""
    ready = {m['id']:m['provider'] for m in models
             if not m['locked'] and not m.get('is_custom') and not m.get('included')
             and m['health']['status'] in ('ok', 'unchecked')}
    picks = [mid for provider, ids in CHAT_PICKS.items() for mid in ids
             if ready.get(mid) == provider]
    latest = max((mid for mid, provider in ready.items() if provider == 'xai' and _grok_version(mid)),
                 key=_grok_version, default=None)
    if latest:
        picks.append(latest)
    return picks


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
            title = HELIUM_LABEL if mid == HELIUM_ID else getattr(model, 'display_name', '') or mid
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
