"""Read-only search of the active kitchen and this member's own chat threads.

Only index fields shown in the app. Do not stringify entire account documents,
model instructions, signed media URLs or raw tool payloads.
"""
from datetime import date
from urllib.parse import quote, urlencode
import re
import unicodedata

from app.core.assistant_workspace import AssistantWorkspace
from app.core.shopping_view import meal_item_key
from app.core.storage import read_json, read_text

PER_KIND = 8
MAX_RESULTS = 40


def _fold(text):
    text = text.casefold()
    if not text.isascii():
        text = ''.join(c for c in unicodedata.normalize('NFKD', text) if not unicodedata.combining(c))
    return ' '.join(re.findall(r'\w+', text))


def _join(*values):
    return ' · '.join(v.strip() for v in values if isinstance(v, str) and v.strip())


def _dish(item):
    lines = [item.get('notes')]
    if item.get('category') != 'Uncategorized':
        lines.append(item.get('category'))
    if item.get('protein') != 'Unspecified':
        lines.append(item.get('protein'))
    for field in ('tags', 'ingredients', 'instructions'):
        values = item.get(field)
        if isinstance(values, list):
            lines.extend(values)
    return _join(*lines)


def _message_text(message):
    fields = [message.get('content')]
    for choice in message.get('choices') or []:
        if isinstance(choice, dict):
            fields.append(choice.get('name'))
    for action in (message.get('proposal') or {}).get('actions', []):
        payload = action.get('payload') or {}
        if not isinstance(payload, dict):
            continue
        dish = payload.get('recipe') or payload.get('meal_data')
        if isinstance(dish, dict):
            fields.extend((dish.get('name'), _dish(dish)))
    return _join(*fields)


def _pages(guest):
    yield 'Plan', 'Plan', 'Meal calendar', '/calendar'
    yield 'Recipe', 'Recipes', 'Saved recipe library', '/library'
    yield 'Pantry', 'Pantry', 'Kitchen inventory', '/pantry'
    yield 'Shop', 'Shop', 'Shopping list and groceries', '/plan/grocery'
    yield 'Cook', 'Cook', 'Cooking and timers', '/cooking'
    yield 'History', 'Cooking history', 'Meals and notes', '/history'
    yield 'Settings', 'Settings', 'Appearance, light and dark mode', '/settings'
    yield 'Settings', 'Kitchen & data', 'Servings and kitchen sources', '/settings?tab=data'
    yield 'Settings', 'Assistant settings', 'Models, personality and voice', '/settings?tab=models'
    yield 'Settings', 'Connections', 'Providers and API keys', '/settings?tab=connections'
    yield 'Settings', 'About Arby', 'Version and updates', '/settings?tab=system'
    if not guest:
        yield 'Settings', 'Account', 'Name and email', '/settings?tab=account'
        yield 'Settings', 'Passkeys & recovery', 'Sign in and password', '/settings/security'
        yield 'Settings', 'Shared kitchens', 'Household members and invites', '/household'
        yield 'Settings', 'Plan email', 'Notifications', '/settings?tab=notifications'


def _dates(calendar, today):
    """Prioritize the nearest upcoming meal, then the most recent past one."""
    days = []
    for key, entries in calendar.items():
        try:
            day = date.fromisoformat(key)
        except ValueError:
            continue
        if day.isoformat() == key and isinstance(entries, dict):
            days.append(day)
    return sorted(days, key=lambda day: (day < today, abs(day - today)))


def _rows(agent, today, guest):
    # kind, local identity, title, secondary label, destination and searchable text
    for kind, name, label, url in _pages(guest):
        yield kind, 'page-' + url, name, label, url, ''

    for chat in AssistantWorkspace(agent).conversations():
        url = '/chat?' + urlencode({'id': chat['id']})
        title = chat.get('title') or 'New chat'
        yield 'Chat', chat['id'], title, 'Conversation', url, ''
        for msg in reversed(chat.get('messages', [])):
            if msg.get('role') in ('user', 'assistant'):
                anchor = '#message=' + quote(msg['id'], safe='') if msg.get('id') else ''
                yield 'Chat', chat['id'], title, '', url + anchor, _message_text(msg)

    for recipe in reversed(agent.cookbook_manager.load_recipes()):
        url = '/library/view/' + quote(recipe['id'], safe='')
        label = _join(recipe.get('category') if recipe.get('category') != 'Uncategorized' else '',
                      'PDF' if recipe.get('source') == 'pdf' else 'Saved recipe')
        yield 'Recipe', recipe['id'], recipe['name'], label, url, _dish(recipe)

    # Reading the raw pantry avoids migrating legacy item IDs on each query.
    for index, row in enumerate(read_json(agent.inventory_manager.inventory_file, [])):
        key = row.get('id')
        url = '/pantry' + ('#item=' + quote(key, safe='') if key else '')
        qty = row.get('quantity')
        if isinstance(qty, float):
            qty = f'{qty:g}'
        amount = '' if row.get('unmeasured') or qty is None else f"{qty} {row.get('unit') or ''}"
        yield 'Pantry', key or index, row.get('item'), _join(row.get('brand'), amount), url, ''

    for row in agent.load_custom_groceries():
        url = '/plan/grocery#item=' + quote(row['id'], safe='')
        yield 'Shop', row['id'], row['name'], row.get('category') or 'My items', url, ''

    manager = agent.calendar_manager
    calendar = manager.load_calendar()
    for meal_date in _dates(calendar, today):
        day = meal_date.isoformat()
        for key, meal in manager.ordered(calendar[day]):
            name = meal.get('name')
            if not name or meal.get('history_only'):
                continue
            identity = day + '-' + key
            label = _join(day, manager.label_for(key, meal), meal.get('time'))
            url = f'/calendar?date={day}&view=day#entry=' + quote(key, safe='')
            body = _dish(meal)
            yield 'Plan', identity, name, label, url, body
            if meal_date < today or meal.get('completed'):
                continue
            url = '/plan/cook?' + urlencode({'date': day, 'key': key})
            yield 'Cook', identity, name, label, url, body
            if not meal.get('is_leftover'):
                for i, ingredient in enumerate(meal.get('ingredients') or []):
                    item = meal_item_key({**meal, 'date': day, 'meal_type': key}, i)
                    url = '/plan/grocery#item=' + quote(item, safe='')
                    yield 'Shop', item, ingredient, _join(name, day), url, ''

    history = agent.load_history()
    for i in range(len(history) - 1, -1, -1):
        entry = history[i]
        meals = entry.get('meals') or []
        title = _join(*(meal.get('name') for meal in meals)) or entry.get('summary') or 'Cooking history'
        body = _join(entry.get('feedback'), entry.get('summary'), *(_dish(meal) for meal in meals))
        yield 'History', i, title, entry.get('date') or '', f'/history#history={i}', body

    yield 'Idea', 'ideas', 'Kitchen ideas', '', '/ideas#ideas', read_text(agent.ideas_file)
    preferences = read_json(agent.pref_file, {}).get('long_term_preferences') or ''
    yield 'Settings', 'preferences', 'Food preferences', '', '/ideas#long_term_preferences', preferences


def _clip(text, limit, start=0):
    return ('…' if start else '') + text[start:start+limit].strip() + ('…' if len(text) > start+limit else '')


def search_kitchen(agent, query, today, *, guest=False):
    """Rank exact names before prefixes and snippets. A chat appears only once."""
    phrase = _fold(query)
    if not phrase:
        return []
    words = tuple(dict.fromkeys(phrase.split()))
    groups = {}
    for kind, key, title, label, url, body in _rows(agent, today, guest):
        if not title:
            continue
        title = ' '.join(title.split())
        name = _fold(title)
        detail = label
        if name == phrase:
            score = 0
        elif name.startswith(phrase):
            score = 1
        elif all(term in name for term in words):
            score = 2
        else:
            heading = name + ' ' + _fold(label)
            if all(term in heading for term in words):
                score = 3
            else:
                if not body:
                    continue
                text = ' '.join(body.split())
                folded = _fold(text)
                missing = [term for term in words if term not in heading]
                if not all(term in folded for term in missing):
                    continue
                score = 4 if phrase in folded else 5
                needle = phrase if score == 4 else missing[0]
                pos = text.casefold().find(needle)
                if pos < 0:
                    pos = folded.find(needle)
                snippet = _clip(text, 94, max(0, pos - 30))
                detail = _join(label if kind in ('Plan', 'Cook', 'History') else '', snippet)

        # Keep only the best hits while traversing. Arbitrarily many matches in
        # a single chat or repeated plan cannot crowd out other destinations.
        identity = f'{kind}:{key}'
        hits = groups.setdefault(kind, {})
        if identity in hits and hits[identity][0] <= score:
            continue
        row = dict(id=identity, kind=kind, title=_clip(title, 110), detail=_clip(detail, 140), url=url)
        hits[identity] = (score, row)
        if len(hits) > PER_KIND:
            del hits[max(reversed(hits), key=lambda k: hits[k][0])]
    ranked = sorted((hit for group in groups.values() for hit in group.values()), key=lambda hit: hit[0])
    # Reserve one spot per matching section even for broad searches.
    selected = {min(group, key=lambda k: group[k][0]) for group in groups.values()}
    for _, row in ranked:
        if len(selected) >= MAX_RESULTS:
            break
        selected.add(row['id'])
    return [row for _, row in ranked if row['id'] in selected]
