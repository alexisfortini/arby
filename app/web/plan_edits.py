"""Multi-entry changes preserve day spacing and never overwrite another entry."""
import copy
from datetime import date, timedelta

from flask import jsonify, request, render_template, g, redirect
from flask_login import login_required

from app.core.cookbook_manager import Recipe


def selected_entries(manager, calendar, selection):
    from app.web.kitchen import digest
    if not isinstance(selection, list) or not selection:
        raise ValueError('Select at least one entry.')
    seen = set()
    result = []
    for row in selection:
        if not isinstance(row, dict):
            raise ValueError('Choose entries from the plan.')
        day = manager.validate_date(row.get('date'))
        key = row.get('key')
        manager.validate_slot(day, key)
        item = calendar.get(day, {}).get(key)
        if not item or row.get('version') != digest(item):
            raise ValueError('An entry changed. Refresh your selection before continuing.')
        if (day, key) in seen:
            raise ValueError('Only select each entry once.')
        seen.add((day, key))
        meal = {'name': item} if isinstance(item, str) else copy.deepcopy(item)
        meal.setdefault('label', manager.label_for(key, meal))
        result.append((day, key, meal))
    return sorted(result, key=lambda row: row[0])


def edit_many(agent, data):
    from app.web.kitchen import _meal
    manager = agent.calendar_manager
    calendar = manager.load_calendar()
    selection = selected_entries(manager, calendar, data.get('entries'))
    op = data.get('op')
    if op not in ('move', 'copy', 'delete', 'edit', 'replace'):
        raise ValueError('Choose an edit to make.')
    first = selection[0][0]
    offset = timedelta()
    if op in ('move', 'copy'):
        offset = date.fromisoformat(manager.validate_date(data.get('target'))) - date.fromisoformat(first)
    if op == 'replace':
        if not data.get('recipe_id'):
            raise ValueError('Choose a recipe.')
        replacement = _meal(agent, {'recipe_id': data['recipe_id']})
    if op == 'edit' and not any(k in data for k in ('time', 'label', 'name')):
        raise ValueError('Choose a field to change.')

    # Detach the full selection first. This lets a shift overlap the old dates.
    if op in ('move', 'delete'):
        for day, key, _ in selection:
            del calendar[day][key]
            if not calendar[day]:
                del calendar[day]

    targets = []
    for day, key, meal in selection:
        if op == 'delete':
            continue
        try:
            target = (date.fromisoformat(day) + offset).isoformat()
        except OverflowError:
            raise ValueError('Choose a date closer to the original plan.') from None
        target_day = calendar.setdefault(target, {})
        if op == 'replace':
            meal = {**copy.deepcopy(replacement),
                    **{field: meal[field] for field in ('time', 'position', 'label') if field in meal}}
        if op == 'edit':
            for field in ('time', 'label', 'name'):
                if field in data:
                    meal[field] = data[field]
            if 'time' in data:
                meal.pop('position', None)
        if op in ('copy', 'replace'):
            meal.update(completed=False, checked_ingredients=[], checked_steps=[])
        if op in ('copy', 'move'):
            if target_day and day != target:
                meal.pop('position', None)
            if op == 'copy' or key in target_day or not manager.is_entry(key):
                key = manager.entry_id()
        manager.check_timing(meal)
        meal['name'] = Recipe.model_validate({**meal, 'id': 'meal'}).name
        target_day[key] = meal
        targets.append(target)
    manager.save_calendar(calendar)
    return {'date': min(targets) if targets else first, 'count': len(selection)}


def rearrange(agent, changes):
    # Resolve every reference against the same starting calendar. A dish can be
    # copied several times, even if its original is also moved or removed.
    manager = agent.calendar_manager
    if not isinstance(changes, list) or not changes or len(changes) > 500:
        raise ValueError('Save between 1 and 500 changes at a time.')
    calendar = manager.load_calendar()
    writes, removed, touched = [], set(), []
    for change in changes:
        if not isinstance(change, dict) or change.get('op') not in ('edit', 'duplicate', 'delete', 'new'):
            raise ValueError('Choose a valid change to the plan.')
        action = change['op']
        if action == 'new':
            meal = {'source': 'user'}
            day = key = None
        else:
            (day, key, meal), = selected_entries(manager, calendar, [change])
            if action != 'duplicate':
                if (day, key) in removed:
                    raise ValueError('Each existing entry can only be changed once.')
                removed.add((day, key))
                if action == 'delete':
                    touched.append(day)
                    continue
        target = manager.validate_date(change.get('target'))
        if target != day or change.get('time') != meal.get('time') or action != 'edit':
            meal.pop('position', None)
        for field in ('name','label','time'):
            if field in change:
                meal[field] = change[field]
        if action in ('new', 'duplicate'):
            meal.update(completed=False, checked_ingredients=[], checked_steps=[])
        if not isinstance(meal.get('name'), str) or not meal['name'].strip():
            raise ValueError('Enter a name or remove the blank entry.')
        meal['name'] = meal['name'].strip()
        manager.check_timing(meal)
        Recipe.model_validate({**meal, 'id':'meal'})
        # A unique key for a move protects older named slots and occupied days.
        dest_key = key if action == 'edit' and target == day else manager.entry_id()
        writes.append((target, dest_key, meal))
        touched.append(target)
    for day, key in removed:
        del calendar[day][key]
        if not calendar[day]:
            del calendar[day]
    for day, key, meal in writes:
        calendar.setdefault(day, {})[key] = meal
    manager.save_calendar(calendar)
    return {'count': len(changes), 'date': min(touched)}


def install_batch(bp, get_agent):
    from app.web.kitchen import digest, reversible

    @bp.get('/calendar/organize')
    @login_required
    def organize():
        from app.web.kitchen import today
        if g.get('kitchen_role') == 'viewer':
            return redirect('/calendar')
        manager = get_agent().calendar_manager
        start = manager.validate_date(request.args.get('date') or today().isoformat())
        span = int(request.args.get('days') or 7)
        if not 1 <= span <= 365 or date.fromisoformat(start).year > 9998:
            raise ValueError('Choose a start date and up to a year of entries.')
        return render_template('organize.html', start=start, span=span)

    @bp.post('/api/kitchen/rearrange')
    @login_required
    def save_organizer():
        agent = get_agent()
        changes = (request.get_json() or {}).get('changes')
        return reversible(agent, ['calendar.json'], lambda: rearrange(agent, changes))

    @bp.get('/api/kitchen/entries')
    @login_required
    def entries():
        manager = get_agent().calendar_manager
        start = manager.validate_date(request.args.get('start'))
        end = manager.validate_date(request.args.get('end'))
        if end < start:
            raise ValueError('Choose an end date on or after the start.')
        calendar = manager.load_calendar()
        rows = []
        for day in sorted(calendar):
            if not start <= day <= end:
                continue
            for key, meal in manager.ordered(calendar[day]):
                rows.append({'date': day, 'key': key, 'name': meal['name'],
                             'time': meal.get('time'), 'label': manager.label_for(key, meal),
                             'completed': meal.get('completed', False),
                             'has_recipe': bool(meal.get('ingredients') or meal.get('instructions')),
                             'version': digest(calendar[day][key])})
                if request.args.get('recipes')=='1' and rows[-1]['has_recipe']:
                    rows[-1]['details'] = {name:meal[name] for name in ('servings','ingredients','instructions') if meal.get(name)}
        return jsonify(entries=rows)

    @bp.post('/api/kitchen/batch')
    @login_required
    def batch():
        agent = get_agent()
        data = request.get_json() or {}
        return reversible(agent, ['calendar.json'], lambda: edit_many(agent, data))
