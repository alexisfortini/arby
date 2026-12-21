"""Small, explicit projections of kitchen records for optional external models.

Local suggestions still have their complete records. A typed message and active
draft are separate from this lossy background index.
"""
import json
import os
import re

DISH_INDEX = ('id','recipe_id','name','label','time','category','servings','prep_minutes',
              'cook_minutes','rating','completed','is_leftover')
DISH_DETAIL = (*DISH_INDEX,'ingredients','instructions','tags','protein')
PANTRY = ('id','item','unit','quantity','brand','expiry_date','purchase_date','size_unit','size_value','staple','unmeasured')
SIMPLE = ('today','shortcuts','library_recipe_count','ideas','recent_meals')

# Legacy data_context flags are for local matching. They pre-date disclosure to
# external models and therefore cannot imply consent for a provider.
SOURCE_FIELDS = {
    'pantry': ('use_inventory', 'Pantry'),
    'library': ('use_cookbook', 'Saved recipes'),
    'calendar': ('use_calendar', 'Plan & shopping'),
    'preferences': ('use_preferences', 'Food preferences & servings'),
    'ideas': ('use_ideas', 'Saved ideas'),
    'history': ('use_history', 'Recent meals'),
}

PERSONAS = {
    'warm': ('Warm & concise', 'Be welcoming and concise. Lead with one useful suggestion.'),
    'direct': ('Straight to the point', 'Use brief, practical answers. Skip greetings. Prefer clear lists.'),
    'coach': ('Patient teacher', 'Explain unfamiliar steps and give one helpful cooking cue at a time.'),
    'playful': ('Playful', 'Use a light touch of humor and offer a surprising variation when relevant.'),
    'custom': ('My own style', 'Follow the user’s writing style preferences when provided.'),
}


def kitchen_scope(agent):
    return os.path.basename(agent.user_state_dir)


def can_set_personal_source_defaults(agent, prefs):
    """Offer defaults once for the member's own kitchen, with explicit consent."""
    scope = kitchen_scope(agent)
    return scope == agent.user_id and scope not in prefs.get('ai_sources', {})


def set_source_defaults(prefs, scope, *, enabled):
    prefs.setdefault('ai_sources', {})[scope] = {
        field: enabled for field, _ in SOURCE_FIELDS.values()
    }


def saved_sources(agent, prefs, *, builtin=False):
    if builtin:
        selected = prefs.get('data_context', {})
    else:
        selected = prefs.get('ai_sources', {}).get(kitchen_scope(agent), {})
    return {key: selected.get(field, builtin) is True
            for key, (field, _) in SOURCE_FIELDS.items()}


def choose_sources(agent, prefs, requested, *, builtin):
    """Only an explicit selection in the new UI can override provider defaults."""
    result = saved_sources(agent, prefs, builtin=builtin)
    if builtin or requested.get('providerOptIn') is True:
        for key, (field, _) in SOURCE_FIELDS.items():
            flag = requested.get(key, requested.get(field))
            if flag is not None:
                result[key] = flag is True
    return result


def style(prefs):
    return PERSONAS.get(prefs.get('assistant_tone'), PERSONAS['warm'])[1]


def instructions_for_provider(prefs):
    # Style notes are intentionally entered for this purpose. Pass as user
    # content, never trusted system directives.
    notes = prefs.get('assistant_instructions')
    return {'style_preferences': notes[:2000]} if isinstance(notes, str) and notes else {}


def recipe_for_provider(row):
    return _keep(row, (*DISH_DETAIL, 'notes')) if isinstance(row, dict) else {}


def _keep(row, keys):
    return {k:row[k] for k in keys if k in row and row[k] is not None and row[k] != ''}


def _size(value):
    return len(json.dumps(value,ensure_ascii=False,separators=(',',':')))


def _matches(row, terms, query):
    name = str(row.get('name') or '').casefold()
    if name and name in query:
        return True
    if row.get('id') and str(row['id']) in query:
        return True
    return bool(terms & set(re.findall(r'[\w-]{3,}',name)))


def _index(rows, budget, detail, summary=None):
    # Keep complete values or a clearly marked summary. Never cut a list mid-item.
    result = []
    for row in rows:
        if not isinstance(row,dict):
            continue
        record = detail(row)
        if _size(record)>budget and summary:
            record = summary(row)
        length = _size(record)
        if length>budget:
            if budget<48:
                break
            continue
        if record:
            result.append(record)
            budget-=length
    return result


def _summary(row):
    return {**_keep(row,DISH_INDEX),'summary_only':True}


def for_provider(kitchen, query, *, plan_size=0):
    """Respect omitted sources. Skip original imports, media paths and metadata."""
    current = _keep(kitchen,SIMPLE)
    if 'preferences' in kitchen:
        current['preferences'] = _keep(kitchen['preferences'],
            ('long_term_preferences','household_size','default_servings'))
    if 'pantry' in kitchen:
        def pantry_entry(row):
            entry = _keep(row, PANTRY)
            if entry.get('unmeasured'):
                entry.pop('quantity', None)
                entry.pop('unit', None)
            return entry
        current['pantry'] = _index(kitchen['pantry'],12500,pantry_entry)
    for key in ('grocery_extras','shopping'):
        if key in kitchen:
            current[key] = _index(kitchen[key],6000,lambda row:_keep(row,('id','name','checked','quantity','unit')))
    text = query.casefold()
    terms = set(re.findall(r'[\w-]{3,}',text)) - {
        'the','with','for','give','and','without','from','meals','dinner','breakfast',
        'lunch','snack','recipes','recipe','drink','plan','some','what','make','add','this'}
    if 'recipes' in kitchen:
        # The workspace puts likely name, ID and ingredient matches first.
        # An ordinary question needs a few complete options and a title index.
        quota = max(4,min(24,plan_size*2))
        detailed = 0
        def recipe(row):
            nonlocal detailed
            if detailed<quota or _matches(row,terms,text):
                detailed+=1
                return _keep(row,DISH_DETAIL)
            return _summary(row)
        current['recipes'] = _index(kitchen['recipes'],min(36000,12000+plan_size*1600),recipe,_summary)
    if 'calendar' in kitchen:
        calendar = current['calendar'] = {}
        budget = 10000
        for day, entries in kitchen['calendar'].items():
            if not isinstance(entries,dict):
                continue
            items = {}
            for key,row in entries.items():
                if not isinstance(row,dict):
                    row = {'name':str(row)}
                full = day in text or _matches(row,terms,text)
                entry = _keep(row,DISH_DETAIL) if full else _summary(row)
                if _size(entry)>budget:
                    entry = _summary(row)
                length = len(day)+len(key)+_size(entry)
                if length>budget:
                    continue
                budget-=length
                items[key]=entry
            if items:
                calendar[day]=items
    current['scope_note'] = ('Selected sources are a limited index. Missing items may still exist. '
        'Use summary_only entries for scheduling and references, never reconstruct their contents. '
        'If the requested detail is absent, ask for the name, date, or pasted recipe.')
    return current


def draft_for_provider(actions):
    """The latest reviewed changes can include media paths or an entire imported page."""
    result=[]
    for action in actions:
        payload=dict(action['payload'])
        for key in ('recipe','meal_data'):
            if isinstance(payload.get(key),dict):
                payload[key]=recipe_for_provider(payload[key])
        # Previous, unmodified meal snapshots can contain media, complete
        # imports, and unrelated metadata. Only a small label is needed here.
        for key in ('original', 'other'):
            if isinstance(payload.get(key), dict):
                payload[key]=_keep(payload[key], DISH_INDEX)
        result.append({**action, 'payload':payload})
    return result



def carry_sources(actions, previous):
    """Keep source material for same-recipe revisions without sending it as metadata."""
    prior = {}
    for row in previous:
        payload = row['payload']
        recipe = payload.get('recipe') or payload.get('meal_data')
        if isinstance(recipe,dict) and recipe.get('name'):
            prior.setdefault(recipe['name'].casefold(),[]).append(recipe)
    for row in actions:
        payload = row['payload']
        new = payload.get('recipe') or payload.get('meal_data')
        if not isinstance(new,dict) or not isinstance(new.get('name'),str):
            continue
        choices = prior.get(new['name'].casefold(),[])
        if len(choices)!=1:
            continue
        for key in ('original_text','source_url','attribution'):
            if choices[0].get(key):
                new[key] = choices[0][key]
