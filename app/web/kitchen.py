"""Responsive workspace endpoints. Every mutation uses the existing kitchen transaction."""
import copy
import hashlib
import json
import os
import re
import uuid
from datetime import datetime, timedelta, timezone

from flask import Blueprint, jsonify, render_template, request, g
from flask_login import current_user, login_required

from app.core.capture import pantry_items, pantry_item
from app.core.cookbook_manager import Recipe
from app.core.inspiration import starter
from app.core.storage import read_json, write_json


def today():
    """Browser offset is minutes west of UTC. All meal times are wall-clock times."""
    try:
        minutes = int(request.cookies.get('rb-offset', ''))
        if -840 <= minutes <= 840:
            return (datetime.now(timezone.utc) - timedelta(minutes=minutes)).date()
    except (TypeError, ValueError):
        pass
    return datetime.now().date()


def digest(item):
    return hashlib.sha256(json.dumps(item, sort_keys=True).encode()).hexdigest()


def engine_options(manager):
    return [{key: m.get(key) for key in ('name', 'provider', 'id', 'recipient', 'included', 'is_custom')}
            for m in manager.get_available_models() if not m['locked']]


# Short greetings from the original Arby kitchen, plus a chef's sign-off.
CHEF_GREETINGS = (
    ('Chef, the kitchen', 'is yours.'),
    ('What’s on the menu', 'today, Chef?'),
    ('Let’s make something', 'delicious.'),
    ('Taste as you go,', 'Chef.'),
    ('Every great meal starts with', 'a single ingredient.'),
    ('A pinch of this,', 'a dash of that.'),
    ('Fresh ingredients,', 'fresh ideas.'),
    ('“No one is born a great cook,', 'one learns by doing.”', 'Julia Child'),
    ('“Happy', 'cooking.”', 'Jacques Pépin'),
    ('Life is too short for', 'boring meals.'),
    ('Keep calm and', 'sauté on.'),
    ('Your kitchen,', 'your rules.'),
)

QUICK_PROMPTS = (
    ('timer', 'Dinner in 20', 'Give me three dinner ideas I can make in 20 minutes.'),
    ('refrigerator', 'Use leftovers', 'What can I make with these leftovers? '),
    ('cooking-pot', 'One pot', 'Suggest three dinners I can make in one pot.'),
    ('shuffle', 'Surprise me', 'Surprise me with a recipe I can make today.'),
    ('book-heart', 'My recipes', 'What can I make from my saved recipes?'),
    ('timer', '15 minutes', 'What can I make in 15 minutes?'),
    ('egg', 'Breakfast', 'What can I make for breakfast?'),
    ('sandwich', 'Quick lunch', 'What can I make for lunch in 20 minutes?'),
    ('soup', 'Dinner ideas', 'What should I make for dinner tonight?'),
    ('utensils', 'Dinner for 2', 'Suggest a dinner for two.'),
    ('leaf', 'Meatless', 'Suggest a vegetarian dinner.'),
    ('cookie', 'Snack ideas', 'Suggest a quick snack to share.'),
    ('cake-slice', 'Dessert', 'What can I make for dessert?'),
    ('calendar-days', 'Plan dinners', 'Plan three dinners starting today.'),
    ('calendar-range', 'Plan lunches', 'Plan five lunches starting tomorrow.'),
    ('glass-water', 'Cool drink', 'Suggest a refreshing drink for one.'),
    ('coffee', 'Coffee break', 'Suggest an iced coffee drink for one.'),
    ('milk', 'Smoothie', 'Suggest a fruit smoothie for breakfast.'),
    ('citrus', 'Mocktail', 'Suggest a citrus mocktail for two.'),
)


def home(agent=None):
    current_day = today()
    models, engine, next_meal, has_pantry = [], 'builtin', None, False
    if agent:
        models = engine_options(agent.model_manager)
        engine = agent.model_manager.choose()
        upcoming = agent.calendar_manager.get_upcoming_meals(current_day, days_ahead=1)
        next_meal = next((meal for meal in upcoming if not meal['completed']), None)
        context = read_json(agent.pref_file, {}).get('data_context', {})
        if context.get('use_inventory', True):
            has_pantry = any(row.get('quantity', 1) for row in agent.inventory_manager.load_inventory())
    return render_template('chat.html', models=models, default_model=engine, has_pantry=has_pantry,
                           greetings=CHEF_GREETINGS, quick_prompts=QUICK_PROMPTS,
                           next_meal=next_meal, today_iso=current_day.isoformat())


def recent_entries(manager, saved, today_value, limit=8):
    """A tap copies the exact version the cook saw. Future entries stay out."""
    picks, seen = [], set()
    for day in sorted((d for d in saved if d<=today_value), reverse=True):
        if not isinstance(saved[day], dict):
            continue
        for key, meal in reversed(manager.ordered(saved[day])):
            name = str(meal.get('name') or '').strip()
            if not name or name.casefold() in seen or meal.get('history_only') or meal.get('is_leftover'):
                continue
            try:
                manager.validate_slot(day, key)
            except ValueError:
                continue
            picks.append({'name':name, 'date':day, 'time':meal.get('time',''), 'key':key,
                          'version':digest(saved[day][key])})
            seen.add(name.casefold())
            if len(picks)>=limit:
                return picks
    return picks


def _undo_path(agent):
    kitchen_id = os.path.basename(agent.user_state_dir)
    return os.path.join(agent.personal_state_dir, 'last_edit_' + kitchen_id + '.json')


def reversible(agent, files, edit):
    """Record only touched kitchen documents, without credentials or conversation data."""
    paths = {name: os.path.join(agent.user_state_dir, name) for name in files}
    before = {name: read_json(path, None) for name, path in paths.items()}
    result = edit()
    after = {name: digest(read_json(path, None)) for name, path in paths.items()}
    token = uuid.uuid4().hex
    write_json(_undo_path(agent), {'before': before, 'after': after, 'token': token})
    return jsonify(status='ok', undo=token, **(result or {}))


def _meal(agent, data):
    if data.get('recipe_id'):
        row = agent.cookbook_manager.get_recipe(data['recipe_id'])
        if not row:
            raise ValueError('This recipe is no longer available. Choose another one.')
        return {**row, 'recipe_id': row['id']}
    if data.get('starter'):
        return starter(data['starter'])
    fields = data.get('recipe') or {'name': data.get('name'), 'source': 'user'}
    if not isinstance(fields, dict):
        raise ValueError('Choose a recipe or type a name.')
    return Recipe.model_validate({**fields, 'id': 'draft'}).model_dump(exclude={'id', 'filename'})


def edit_calendar(agent, data):
    manager = agent.calendar_manager
    day = manager.validate_date(data.get('date'))
    op = data.get('op', 'add')
    key = data.get('key')
    calendar = manager.load_calendar()
    if op == 'add':
        if data.get('quick') and not any(data.get(k) for k in ('time', 'starter', 'recipe_id', 'recipe')):
            from app.core.capture import entry_shortcut
            shortcut = entry_shortcut(data.get('name'), day)
            data = {**data, **shortcut}
            if shortcut.get('time'):
                matches = [r for r in agent.cookbook_manager.load_recipes()
                           if r['name'].casefold() == data['name'].casefold()]
                if len(matches) == 1:
                    data['recipe_id'] = matches[0]['id']
        item = _meal(agent, data)
    else:
        manager.validate_slot(day, key)
        item = calendar.get(day, {}).get(key)
        if not item:
            raise ValueError('This entry has moved or been removed. Reload your plan.')
        if not data.get('version') or data['version'] != digest(item):
            raise ValueError('This entry changed. Reload before editing it again.')
        if op == 'delete':
            manager.remove_meal(day, key)
            return {'date': day}
        if op == 'complete':
            if not manager.mark_meal_completed(day, key, data.get('completed', True)):
                raise ValueError('This item is no longer in your plan.')
            return {'date': day, 'key': key}
        if op in ('up', 'down'):
            ordered = manager.ordered(calendar[day])
            index = next(i for i, row in enumerate(ordered) if row[0] == key)
            other = index + (1 if op == 'down' else -1)
            if not 0 <= other < len(ordered):
                raise ValueError('The entry is already at the edge of the list.')
            ordered[index], ordered[other] = ordered[other], ordered[index]
            calendar[day] = {name: {**meal, 'position': i} for i, (name, meal) in enumerate(ordered)}
            manager.save_calendar(calendar)
            return {'date': day, 'key': key}
        if op == 'swap':
            other = manager.validate_date(data.get('target'))
            other_key = data.get('target_key')
            manager.validate_slot(other, other_key)
            other_item = calendar.get(other, {}).get(other_key)
            if not other_item or data.get('target_version') != digest(other_item):
                raise ValueError('The other entry changed. Reload your plan.')
            calendar[day][key], calendar[other][other_key] = manager.swap_entries(item, other_item)
            manager.save_calendar(calendar)
            return {'date': day, 'key': key}
        if op == 'replace':
            if not data.get('recipe_id'):
                raise ValueError('Choose a replacement recipe.')
            replacement = _meal(agent, data)
            for field in ('time', 'position', 'label'):
                if field in item:
                    replacement[field] = item[field]
            replacement['completed'] = False
            manager.set_meal(day, key, replacement)
            return {'date': day, 'key': key}
        if op not in ('edit', 'copy', 'move'):
            raise ValueError('Choose an available meal action.')
        item = {'name': item} if isinstance(item, str) else dict(item)
        item.setdefault('label', manager.label_for(key, item))
        if 'name' in data:
            item['name'] = data['name']
    target = manager.validate_date(data.get('target') or day)
    item = dict(item)
    for field in ('time', 'label', 'notes', 'is_leftover'):
        if field in data:
            item[field] = data[field]
    if 'is_leftover' in item and not isinstance(item['is_leftover'], bool):
        raise ValueError('Choose whether this is a leftover.')
    manager.check_timing(item)
    if op in ('add', 'copy') or day != target or item.get('time') != calendar.get(day, {}).get(key, {}).get('time'):
        item.pop('position', None)
    Recipe.model_validate({**item, 'id': 'meal'})
    if op in ('edit', 'move'):
        if target != day:
            manager.remove_meal(day, key)
            if not manager.is_entry(key) or key in calendar.get(target, {}):
                key = manager.entry_id()
        manager.set_meal(target, key, item)
        return {'date': target, 'key': key}
    repeat = int(data.get('repeat') or 1)
    interval = int(data.get('interval') or 7)
    if not 1 <= repeat <= 365 or not 1 <= interval <= 365:
        raise ValueError('Choose 1–365 repeats and 1–365 days between them.')
    item.update(completed=False, checked_ingredients=[], checked_steps=[])
    first = None
    for i in range(repeat):
        try:
            date_str = (datetime.fromisoformat(target) + timedelta(days=i * interval)).date().isoformat()
        except OverflowError:
            raise ValueError('Use an earlier start date or fewer repeats.')
        new_id = manager.entry_id()
        first = first or new_id
        calendar.setdefault(date_str, {})[new_id] = copy.deepcopy(item)
    manager.save_calendar(calendar)
    return {'date': target, 'key': first, 'count': repeat}


def _shopping(agent, days=13):
    from app.web.server import get_progress
    from app.core.shopping_view import shopping_rows
    return shopping_rows(agent, today(), days, get_progress('checked_groceries'))


def mark_pantry(agent, data):
    from app.web.server import get_progress, set_progress
    items = _shopping(agent, None)
    added = set(get_progress('stocked_groceries'))
    raw = data.get('ids')
    if not isinstance(raw, list) or any(not isinstance(item, str) for item in raw):
        raise ValueError('Select the groceries to add.')
    selected = set(raw)
    moved = []
    for row in items:
        if row['id'] in added or row['id'] not in selected:
            continue
        item = pantry_item(row['name'])
        if not agent.inventory_manager.add_item(item):
            raise ValueError('Check the item names before adding them to the pantry.')
        added.add(row['id'])
        moved.append(row['id'])
    active = {item['id'] for item in items}
    set_progress('stocked_groceries', sorted(added & active))
    return {'moved': moved, 'count': len(moved)}


def match_pantry(agent, groceries=None):
    """Match ingredient names only. No quantities or purchases are assumed."""
    def canonical(line):
        return re.sub(r'\s+', ' ', line.casefold().split(',')[0]).strip().rstrip('s')
    names = {canonical(row['item']) for row in agent.inventory_manager.load_inventory() if row['quantity'] > 0}
    found = []
    for row in groceries if groceries is not None else _shopping(agent, None):
        try:
            item = pantry_item(row['name'])
        except ValueError:
            continue
        if groceries is not None:
            term = item['item'].split(',')[0].strip()
            if term and term != row['name']:
                row['search_term'] = term
        if canonical(item['item']) in names:
            found.append(row['id'])
    return found


def register_kitchen(app, get_agent):
    bp = Blueprint('kitchen', __name__)

    from app.core.recipe_choices import recipe_photo
    app.jinja_env.filters['recipe_photo'] = recipe_photo
    from app.web.plan_edits import install_batch
    install_batch(bp, get_agent)
    from app.web.phone import install_phone
    install_phone(bp, get_agent)
    app.jinja_env.filters['version'] = digest

    @app.get('/welcome')
    @login_required
    def welcome():
        return home(get_agent())

    @app.get('/privacy')
    def privacy():
        return render_template('privacy.html')

    @app.get('/terms')
    def terms():
        return render_template('terms.html')

    @bp.get('/inspiration/<key>')
    @login_required
    def inspiration(key):
        dish = starter(key)
        return render_template('recipe_detail.html', recipe=dish, sample=True,
                               user=current_user)

    @bp.post('/api/kitchen/plan/paste')
    @login_required
    def paste_plan():
        from app.core.assistant_workspace import AssistantWorkspace
        agent = get_agent()
        data = request.get_json() or {}
        text = data.get('text')
        if not isinstance(text, str) or not text.strip():
            raise ValueError('Paste a plan with one entry on each line.')
        start = agent.calendar_manager.validate_date(data.get('start'))
        # Even a connected kitchen can use this manual path without sending
        # the pasted text or the recipe library to an external provider.
        draft = AssistantWorkspace(agent).chat('new', 'Paste plan:\n'+text.strip(), 'builtin',
            {'today':start, 'calendar':False, 'pantry':False, 'preferences':False,
             'ideas':False, 'history':False, 'library':data.get('match') is True})
        return jsonify(status='ok', url='/chat?id='+draft['id'])

    @bp.post('/api/kitchen/plan')
    @login_required
    def make_plan():
        from app.core.plan_drafts import prepare_plan
        data = request.get_json() or {}
        labels = None if data.get('schedule') else [label.strip() for label in str(data.get('labels', '')).split(',') if label.strip()]
        preferences = {key: data[key] for key in ('use_inventory', 'use_history', 'use_cookbook', 'use_ideas', 'use_calendar', 'use_preferences', 'providerOptIn') if key in data}
        agent = get_agent()
        if 'recipient' in data:
            selected = agent.model_manager.choose(data.get('model'))
            current = next((m['recipient'] for m in engine_options(agent.model_manager) if m['id']==selected), '')
            if data.get('recipient') != current:
                raise ValueError('This connection changed. Reload the plan to review the new model.')
        url = prepare_plan(agent, data.get('model'), data.get('start'), data.get('duration', 3),
                           data.get('mix', 50), data.get('ideas', ''), labels, data.get('replace') is True,
                           sources=preferences, legacy=False, today=today().isoformat())
        return jsonify(status='ok', url=url)

    @bp.post('/api/kitchen/entry')
    @login_required
    def entry():
        agent = get_agent()
        data = request.get_json() or {}
        files = ['calendar.json']
        if data.get('op') in ('complete', 'log'):
            files.append('history.json')
        if data.get('op') == 'log':
            def cook_now():
                day = today().isoformat()
                result = edit_calendar(agent, {'date': day, 'recipe': data.get('recipe'), 'time': data.get('time')})
                agent.calendar_manager.mark_meal_completed(day, result['key'])
                return result
            return reversible(agent, files, cook_now)
        return reversible(agent, files, lambda: edit_calendar(agent, data))

    @bp.post('/api/kitchen/undo')
    @login_required
    def undo():
        agent = get_agent()
        path = _undo_path(agent)
        record = read_json(path, {})
        if not record or record['token'] != (request.get_json() or {}).get('token'):
            raise ValueError('Only your latest change can be undone.')
        for name, version in record['after'].items():
            if digest(read_json(os.path.join(agent.user_state_dir, name), None)) != version:
                raise ValueError('Your kitchen has changed. The newer edits are still in place.')
        from app.core.storage import delete_file
        for name, content in record['before'].items():
            target = os.path.join(agent.user_state_dir, name)
            if content is None:
                delete_file(target)
            else:
                write_json(target, content)
        write_json(path, {})
        return jsonify(status='ok')

    @bp.post('/api/kitchen/recipe')
    @login_required
    def recipe():
        agent = get_agent()
        data = request.get_json() or {}
        def save():
            dish = _meal(agent, data)
            for key in ('id', 'recipe_id', 'revision', 'filename', 'completed', 'checked_ingredients',
                        'checked_steps', 'time', 'position', 'label', 'is_leftover'):
                dish.pop(key, None)
            if dish.get('starter'):
                found = next((r for r in agent.cookbook_manager.load_recipes()
                              if r.get('starter') == dish['starter']), None)
                if found:
                    return {'id': found['id'], 'exists': True}
            return {'id': agent.cookbook_manager.add_recipe(dish).id}
        return reversible(agent, ['cookbook.json'], save)

    @bp.post('/api/kitchen/pantry')
    @login_required
    def pantry():
        agent = get_agent()
        data = request.get_json() or {}
        def save():
            manager = agent.inventory_manager
            fields = ('item', 'quantity', 'unit', 'staple', 'unmeasured', 'size_value', 'size_unit', 'purchase_date', 'expiry_date', 'brand')
            def capture(raw):
                if not isinstance(raw, dict):
                    raise ValueError('Check the item details.')
                return manager.validate_item({k: raw[k] for k in fields if k in raw})
            if data.get('id'):
                identity = data['id']
                if not isinstance(identity, str):
                    raise ValueError('Choose an item in the pantry.')
                if data.get('item'):
                    success = manager.update_item(identity, capture(data['item']))
                else:
                    success = manager.delete_item(identity)
                if not success:
                    raise ValueError('That item was already removed.')
                return {'count': 1}
            if 'items' in data:
                if not isinstance(data['items'], list) or not 1 <= len(data['items']) <= 200:
                    raise ValueError('Choose 1 to 200 items.')
                items = [capture(raw) for raw in data['items']]
            elif 'lines' in data:
                lines = data['lines']
                if not isinstance(lines, list) or not 1 <= len(lines) <= 200 or any(
                        not isinstance(s, str) or not s.strip() or len(s) > 500 for s in lines):
                    raise ValueError('Enter 1–200 ingredients, one per line.')
                # A receipt is already separated. Keep "mac and cheese" together.
                items = [pantry_item(s) for s in lines]
            else:
                items = pantry_items(str(data.get('text', '')))
            for item in items:
                if not item.get('purchase_date'):
                    item['purchase_date'] = today().isoformat()
                if not manager.add_item(item):
                    raise ValueError('Check ingredient names and quantities.')
            return {'count': len(items)}
        return reversible(agent, ['inventory.json'], save)

    @bp.post('/api/kitchen/shop')
    @login_required
    def shopping():
        agent = get_agent()
        data = request.get_json() or {}
        if data.get('stock'):
            return reversible(agent, ['inventory.json', 'kitchen_progress.json'], lambda: mark_pantry(agent, data))
        if 'checked' in data:
            from app.web.phone import update_checks
            ids = data.get('ids')
            if not isinstance(ids, list) or not ids or any(not isinstance(i, str) for i in ids):
                raise ValueError('Select groceries to update.')
            update_checks(agent, dict.fromkeys(ids, data['checked']), _shopping(agent, None))
            return jsonify(status='ok', count=len(ids))
        def edit():
            if data.get('edit'):
                rows = agent.load_custom_groceries()
                row = next((r for r in rows if r['id'] == data['edit']), None)
                name = data.get('name')
                category = data.get('category', '')
                if not row or not isinstance(name, str) or not 1 <= len(name.strip()) <= 500:
                    raise ValueError('Select an item and give it a name.')
                if not isinstance(category, str) or len(category)>80:
                    raise ValueError('Choose an aisle.')
                row.update(name=name.strip(), category=category)
                agent.save_custom_groceries(rows)
                return {'count': 1}
            if data.get('remove'):
                rows = agent.load_custom_groceries()
                updated = [row for row in rows if row['id'] != data['remove']]
                if len(rows) == len(updated):
                    raise ValueError('That item was already removed.')
                agent.save_custom_groceries(updated)
                return {'count': 1}
            names = data.get('items')
            if not isinstance(names, list) or not 1 <= len(names) <= 500 or any(
                    not isinstance(s, str) or not s.strip() or len(s) > 500 for s in names):
                raise ValueError('Enter 1–500 items with a short name for each.')
            agent.add_custom_groceries(names)
            return {'count': len(names)}
        return reversible(agent, ['custom_groceries.json'], edit)

    @bp.post('/settings/assistant')
    @login_required
    def assistant_settings():
        manager = get_agent().model_manager
        config = manager.load_config()
        data = request.get_json() or {}
        allowed = {m['id'] for m in engine_options(manager)} | {'auto', 'builtin'}
        for key in ('core_model', 'sous_chef_model', 'librarian_model'):
            # A disabled unavailable choice is omitted by FormData. Keep that
            # pin until the member explicitly chooses a replacement.
            if key not in data:
                continue
            value = data[key]
            if value not in allowed:
                raise ValueError('Choose an available connection.')
            if value == 'auto':
                config.pop(key, None)
            else:
                config[key] = value
        manager.save_config(config)
        return jsonify(status='ok')

    app.register_blueprint(bp)
