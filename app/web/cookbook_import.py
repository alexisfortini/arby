"""Review a cookbook on demand, then add a chosen batch in one reversible write."""
import json
import uuid

from flask import Blueprint, Response, jsonify, request
from flask_login import login_required
from pydantic import ValidationError

from app.core.cookbook_import import MAX_RECIPES, read_cookbook
from app.core.cookbook_manager import RecipeDraft
from app.web.kitchen import reversible

_FIELDS = ('name', 'ingredients', 'instructions', 'servings', 'prep_minutes', 'cook_minutes',
           'tags', 'source', 'notes', 'source_url', 'protein', 'category', 'original_text')


def _checked(item, index, identity='draft'):
    if not isinstance(item, dict):
        raise ValueError(f'Check recipe {index}.')
    fields = {k: item[k] for k in _FIELDS if k in item}
    try:
        obj = RecipeDraft.model_validate({'id': identity, **fields})
        if len(obj.ingredients) + len(obj.instructions) > 4000 or len(obj.tags) > 100:
            raise ValueError(f'Check the number of ingredients, steps and tags in recipe {index}.')
        return obj.model_dump(exclude_unset=identity == 'draft')
    except ValidationError as err:
        field = err.errors(include_input=False)[0]['loc'][0]
        name = {'source_url':'source link','prep_minutes':'prep time','cook_minutes':'cook time'}.get(field,field)
        raise ValueError(f'Check the {name} in recipe {index} before continuing.') from None


def _body():
    data = request.get_json()
    if not isinstance(data, dict):
        raise ValueError('Choose a cookbook or paste recipe text.')
    return data


def register_cookbook_import(app, get_agent):
    bp = Blueprint('cookbook_import', __name__)

    @bp.post('/api/recipes/import-review')
    @login_required
    def review():
        data = _body()
        items = read_cookbook(data.get('text'), mode=data.get('mode', 'auto'),
                              strict_json=data.get('json') is True)
        existing = {r['name'].casefold() for r in get_agent().cookbook_manager.load_recipes()}
        seen = set()
        rows = []
        for index, item in enumerate(items, 1):
            draft = _checked(item, index)
            name = draft['name'].casefold()
            conflict = 'Already in Recipes' if name in existing else 'Repeated name' if name in seen else ''
            rows.append({'recipe':draft, 'conflict':conflict, 'original_name':draft['name']})
            seen.add(name)
        return jsonify(rows=rows, batch=uuid.uuid4().hex)

    @bp.post('/api/recipes/import-save')
    @login_required
    def save():
        data = _body()
        batch = data.get('batch')
        rows = data.get('recipes')
        if not isinstance(batch, str) or len(batch) != 32 or any(c not in '0123456789abcdef' for c in batch):
            raise ValueError('Review your recipes again before saving.')
        if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_RECIPES:
            raise ValueError(f'Select between 1 and {MAX_RECIPES} recipes.')
        agent = get_agent()
        manager = agent.cookbook_manager
        current = manager.load_recipes()
        existing = {row['id'] for row in current}
        # A retry after lost connectivity cannot silently append the same batch twice.
        additions = [_checked(row, i, uuid.uuid5(uuid.UUID(hex=batch), str(i)).hex)
                     for i, row in enumerate(rows, 1)]
        if any(row['id'] in existing for row in additions):
            raise ValueError('This batch was already saved. Check Recipes before importing again.')
        approved = data.get('copies', [])
        if not isinstance(approved, list) or any(not isinstance(s,str) for s in approved):
            raise ValueError('Check the selected recipe names.')
        names = {r['name'].casefold() for r in current}
        conflicts = []
        for row in additions:
            name = row['name'].casefold()
            if name in names and row['name'] not in approved:
                conflicts.append(row['name'])
            names.add(name)
        if conflicts:
            return jsonify(status='review', conflicts=conflicts)

        def append():
            manager.save_recipes([*current, *additions])
            return {'count':len(additions)}

        return reversible(agent, ['cookbook.json'], append)

    @bp.post('/library/cookbook/export')
    @login_required
    def export():
        # Export only what the user saw. Another member can add a recipe
        # between opening the chooser and downloading the file.
        selected = set(request.form.get('ids','').split(','))
        if not selected or '' in selected:
            raise ValueError('Select some recipes to export.')
        keys = set(_FIELDS)
        for optional in ('notes', 'original_text'):
            if not request.form.get(optional):
                keys.remove(optional)
        records = [{k:v for k,v in r.items() if k in keys and v is not None}
                   for r in get_agent().cookbook_manager.load_recipes() if r['id'] in selected]
        if len(records) != len(selected):
            raise ValueError('Recipes changed in another tab. Reload before exporting.')
        contents = json.dumps({'format':'arby.cookbook.v1','recipes':records},
                              ensure_ascii=False, separators=(',',':'))
        return Response(contents, mimetype='application/json',
                        headers={'Content-Disposition':'attachment; filename="Arby-cookbook.json"',
                                 'Cache-Control':'private, no-store'})

    app.register_blueprint(bp)
