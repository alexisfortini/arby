"""Add a reviewed guest selection to its owner's existing kitchen, atomically."""
import copy
import json
from pathlib import Path
import uuid

from app.core import backups
from app.core.calendar_manager import CalendarManager
from app.core.storage import file_lock, read_json, read_text, write_json, write_text

GROUPS = {
    'cookbook.json': 'Recipes', 'calendar.json': 'Plan entries', 'plan_templates.json': 'Weekly templates',
    'inventory.json': 'Pantry items', 'custom_groceries.json': 'Extra groceries', 'history.json': 'Cooking history',
    'ideas.txt': 'Ideas', 'conversations.json': 'Private chats',
}


def unpack(docs):
    data = {}
    for name in (*GROUPS, 'kitchen_progress.json'):
        raw = docs.get(name, (0, None, None))[1]
        if raw:
            data[name] = raw.strip() if name == 'ideas.txt' else json.loads(raw)
    if 'conversations.json' in data:
        data['conversations.json'] = [row for row in data['conversations.json'] if row.get('messages')]
    return data


def choices(data):
    counts = {}
    for name, label in GROUPS.items():
        if not data.get(name):
            continue
        count = len(data[name])
        if name == 'calendar.json':
            count = sum(len(value) for value in data[name].values())
        elif name == 'ideas.txt':
            count = 1
        if count:
            counts[name] = {'label': label, 'count': count}
    return counts


def _combine_recipes(agent, incoming):
    """Collapse exact copies, keeping edited versions even with the same name."""
    recipes = agent.cookbook_manager.load_recipes()
    seen = {row['id'] for row in recipes}
    starters = {r['starter'] for r in recipes if r.get('starter')}

    def key(row):
        return json.dumps({k: v for k, v in row.items() if k not in ('id', 'revision', 'updated_at')}, sort_keys=True)

    existing = {key(row): row['id'] for row in recipes}
    result = {}
    for row in incoming:
        before, content = row['id'], key(row)
        if content not in existing:
            row['id'] = str(uuid.uuid4()) if before in seen else before
            if row.get('starter') in starters:
                row.pop('starter')
            row['revision'] = 1
            recipes.append(row)
            seen.add(row['id'])
            existing[content] = row['id']
        result[before] = existing[content]
    agent.cookbook_manager.save_recipes(recipes)
    return result


def merge(agent, guest, selected):
    available = choices(guest)
    if not selected or not set(selected) <= set(available):
        raise ValueError('Select the guest items to keep or discard the guest kitchen.')
    root = Path(agent.user_state_dir)
    if root != Path(agent.personal_state_dir):
        raise ValueError('Switch to your own kitchen to save guest items.')
    data = {name: copy.deepcopy(guest[name]) for name in selected}
    calendar = 'calendar.json'
    with file_lock(str(root)):
        if set(selected) - {'conversations.json'}:
            backups.create(agent, 'Before saving guest items')
        ids = _combine_recipes(agent, data['cookbook.json']) if 'cookbook.json' in data else {}
        progress_ids = {}
        entry_keys = {}

        def relink(meal):
            if isinstance(meal, dict) and meal.get('recipe_id'):
                old = meal['recipe_id']
                if meal.get('id') == old:
                    meal['id'] = ids.get(old, 'meal')
                meal['recipe_id'] = ids.get(old)

        if calendar in data:
            current = agent.calendar_manager.load_calendar()
            for day, entries in data[calendar].items():
                target = current.setdefault(day, {})
                offset = 1 + max((m['position'] for _, m in CalendarManager.ordered(target)
                                  if type(m.get('position')) is int), default=-1)
                for old, meal in CalendarManager.ordered(entries):
                    relink(meal)
                    key = CalendarManager.entry_id()
                    meal.setdefault('label', CalendarManager.label_for(old, meal))
                    if type(meal.get('position')) is int:
                        meal['position'] += offset
                    target[key] = meal
                    entry_keys[day, old] = key
            agent.calendar_manager.save_calendar(current)
        for row in data.get('history.json', []):
            for meal in row.get('meals', []):
                relink(meal)
                pair = (meal.get('scheduled_date'), meal.get('meal_type'))
                if pair in entry_keys:
                    meal['meal_type'] = entry_keys[pair]
        for template in data.get('plan_templates.json', []):
            for entries in template['days']:
                for meal in entries.values():
                    relink(meal)
        if 'ideas.txt' in data:
            text = read_text(agent.ideas_file).strip()
            write_text(agent.ideas_file, '\n\n'.join(filter(bool, [text, data['ideas.txt']])))
        for name in ('plan_templates.json', 'inventory.json', 'custom_groceries.json',
                     'history.json', 'conversations.json'):
            if name not in data:
                continue
            rows = read_json(root / name, [])
            seen = {row['id'] for row in rows if row.get('id')}
            for row in data[name]:
                old = row.get('id')
                if name == 'custom_groceries.json':
                    row['id'] = 'custom-' + uuid.uuid4().hex[:12]
                    progress_ids[old] = row['id']
                elif old in seen:
                    row['id'] = str(uuid.uuid4())
                if row.get('id'):
                    seen.add(row['id'])
            combined = data[name] + rows if name == 'conversations.json' else rows + data[name]
            write_json(root / name, combined)
        if (entry_keys or progress_ids) and guest.get('kitchen_progress.json'):
            path = root / 'kitchen_progress.json'
            progress = read_json(path, {})
            prefixes = {f'{day}-{old}-': f'{day}-{new}-' for (day, old), new in entry_keys.items()}
            for field in ('checked_cooking_steps', 'checked_cooking_ingredients', 'checked_groceries', 'stocked_groceries'):
                if field == 'stocked_groceries' and 'inventory.json' not in data:
                    continue
                for old in guest['kitchen_progress.json'].get(field, []):
                    if not isinstance(old, str):
                        continue
                    prefix = old.rsplit('-', 2)[0] + '-'
                    new = progress_ids.get(old)
                    if prefix in prefixes:
                        new = prefixes[prefix] + old[len(prefix):]
                    if new:
                        progress.setdefault(field, []).append(new)
            write_json(path, progress)
