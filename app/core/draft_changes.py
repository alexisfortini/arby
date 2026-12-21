"""Simple no-provider revisions to a *pending* draft, never the saved calendar."""
from copy import deepcopy
from datetime import date
import re

from app.core.inspiration import NUMBER_WORDS, RECIPES, words, suggest, servings_requested
from app.core.recipe_tools import scale_ingredients

ORDINALS = ('zeroth', 'first', 'second', 'third', 'fourth', 'fifth', 'sixth', 'seventh', 'eighth', 'ninth', 'tenth')
DAY = r'(?:today|tomorrow|yesterday|tonight|(?:next )?(?:mon|tues|wednes|thurs|fri|satur|sun)day|\d{4}-\d\d-\d\d)'
CLOCK = r'(?:midnight|noon|\d{1,2}(?::\d\d)?\s*[ap]\.?m\.?|\d{1,2}:\d\d)'


def _dish(row):
    payload = row.get('payload') or {}
    return payload.get('meal_data') or payload.get('recipe') or {}


def _has_date(target):
    return re.search(rf'\b{DAY}\b', target, re.I)


def _indices(target, rows, current, when):
    target = re.sub(r'^(?:the |my |our )', '', target.strip().casefold())
    if target in ('it', 'that', 'this', 'this one', 'that one'):
        return [0] if len(rows) == 1 else []
    position, _, category = target.partition(' ')
    if category and (position in ORDINALS or position == 'last'):
        if category in ('one','entry','dish','meal'):
            target = position
        elif category == 'day':
            available = list(dict.fromkeys(r['payload'].get('date') for r in rows))
            index = len(available) if position=='last' else ORDINALS.index(position)
            if 0 < index <= len(available):
                return [i for i,r in enumerate(rows) if r['payload'].get('date') == available[index-1]]
            return []
        else:
            choices = [i for i,r in enumerate(rows) if category in
                       (str(_dish(r).get('label','')).casefold(), str(_dish(r).get('category','')).casefold())]
            index = len(choices) if position=='last' else ORDINALS.index(position)
            return [choices[index-1]] if 0 < index <= len(choices) else []
    if target == 'last':
        return [len(rows)-1]
    if target in ORDINALS:
        index = ORDINALS.index(target)
        return [index-1] if 0 < index <= len(rows) else []
    numbered = re.fullmatch(r'(?:(day|dish|item|entry|meal|number)\s*)?#?\s*(\d{1,3}|[a-z]+)(?:st|nd|rd|th)?', target)
    dates = list(dict.fromkeys(r['payload'].get('date') for r in rows))
    if numbered:
        label, value = numbered.groups()
        number = int(value) if value.isnumeric() else NUMBER_WORDS.index(value) if value in NUMBER_WORDS else 0
        if label == 'day' and 0 < number <= len(dates):
            return [i for i,r in enumerate(rows) if r['payload'].get('date') == dates[number-1]]
        if 0 < number <= len(rows):
            return [number-1]
    if re.fullmatch(DAY, target):
        chosen = when(target, current)[0].isoformat()
        # A weekday in the draft can also be next week's day.
        if chosen not in dates and target.endswith('day'):
            hits = [v for v in dates if v and date.fromisoformat(v).strftime('%A').casefold() == target]
            if len(hits) == 1:
                chosen = hits[0]
        return [i for i,r in enumerate(rows) if r['payload'].get('date') == chosen]
    return [i for i,row in enumerate(rows) if target and (
        target == str(_dish(row).get('label', '')).casefold() or
        re.search(r'(?<!\w)' + re.escape(target) + r'(?!\w)', str(_dish(row).get('name', '')).casefold()))]


def _resize(dish, count):
    if count and dish.get('servings') and float(dish['servings']) != float(count):
        result = scale_ingredients(dish.get('ingredients') or [], dish['servings'], count)
        dish['ingredients'] = result['ingredients']
    if count:
        dish['servings'] = count


def replacement_dish(text, context, servings=None, *, allow_similar=True):
    """An explicit name can be a title-only entry. Never silently invent a matching recipe."""
    title = re.sub('^(?:a|an|some) ', '', text.strip(), flags=re.I)
    size = re.search(r'\s+for (?:\d{1,3}|'+'|'.join(NUMBER_WORDS)+r')(?: servings?| people| portions?)?$', title, re.I)
    if size:
        servings = servings_requested(size[0])
        title = title[:size.start()].strip()
    candidates = context.get('recipes', []) + RECIPES
    exact = next((r for r in candidates if r['name'].casefold() == title.casefold()), None)
    if exact:
        dish = deepcopy(exact)
        if dish.get('id'):
            dish['recipe_id'] = dish.pop('id')
        _resize(dish, servings)
        return dish
    terms = words(title) - {'and','with','the','some','recipe','instead'}
    matched = [r for r in candidates if terms and terms.issubset(words(r['name']))]
    if matched and allow_similar:
        try:
            if servings:
                context = {**context, 'preferences': {**context.get('preferences',{}), 'default_servings':servings}}
            return suggest(title, context, pool=matched)
        except ValueError:
            pass
    return {'name': title[:1].upper() + title[1:], 'source': 'user', **({'servings':servings} if servings else {})}


def _substitution(rows, old, new):
    if not old or not new or old.casefold() == new.casefold():
        return None
    pattern = re.compile(r'(?<!\w)' + re.escape(old) + r'(?!\w)', re.I)
    found = False
    for row in rows:
        dish = _dish(row)
        if not any(pattern.search(line) for line in dish.get('ingredients', [])):
            continue
        found = True
        # This is a literal replacement. Don't infer nutrition or ingredient equivalence.
        for field in ('ingredients', 'instructions'):
            dish[field] = [pattern.sub(lambda _:new, line) for line in dish.get(field,[])]
        def title_case(match):
            return new[:1].upper()+new[1:] if match[0][0].isupper() else new
        dish['name'] = pattern.sub(title_case, dish['name'])
        row['summary'] = dish['name']
        dish.pop('starter', None)
        dish.pop('recipe_id', None)
        dish.pop('id', None)
    if not found:
        return None
    return {'reply': 'I changed the ingredient wording. Check the amounts and directions before cooking.', 'actions': rows}


def revise(text, previous, context, current, when):
    """Use unambiguous references. Return None when the user may mean a saved plan."""
    if (not previous or len(text) > 500 or
            any(a['tool'] not in ('add_meal', 'save_recipe') or not _dish(a) for a in previous)):
        return None
    phrase = re.sub(r'^(?:(?:please|actually|can you|could you)[ ,]+)+', '', text, flags=re.I).strip(' .!?')
    rows = deepcopy(previous)
    def say(message):
        return {'reply': message, 'actions': rows}

    def indices(name):
        return _indices(name, rows, current, when)

    use = re.fullmatch(r'(?:use|try|put in) (.{1,120}?) (?:in place of|instead of) (.{1,120})', phrase, re.I)
    if use:
        return _substitution(rows, use[2], use[1]) or {
            'reply': 'I couldn’t find that ingredient in this draft. Use the wording in the recipe or edit it directly.',
            'actions': rows}
    swap = re.fullmatch(r'(?:switch|swap) (.+?) (?:and|with) (.+)', phrase, re.I)
    if swap and len(rows)>1:
        first, second = indices(swap[1]), indices(swap[2])
        if len(first) == len(second) == 1 and first != second and all(r['tool']=='add_meal' for r in rows):
            a, b = rows[first[0]], rows[second[0]]
            left, right = _dish(a), _dish(b)
            for field in ('time','label'):
                left[field], right[field] = right.get(field,''), left.get(field,'')
            a['payload']['meal_data'], b['payload']['meal_data'] = right, left
            a['summary'], b['summary'] = right['name'], left['name']
            return say('Swapped those dishes and kept the rest of your draft.')
    omit = re.fullmatch(r'(?:skip|drop|leave out|remove from (?:this |the )?draft) (.+)',phrase,re.I)
    if omit:
        skipped = set(indices(omit[1]))
        if 0 < len(skipped) < len(rows):
            rows = [row for i,row in enumerate(rows) if i not in skipped]
            return say('Here’s what’s left in the draft.')
        if len(skipped) == len(rows):
            return {'reply': 'You can dismiss the whole draft or ask for another idea.', 'actions': []}
    resize = re.fullmatch(r'(?:make|change|scale|resize|adjust) (.+?) (?:to|for) (\d{1,3}|'
                          + '|'.join(NUMBER_WORDS) + r')(?: servings?| people| portions?)?',phrase,re.I)
    if resize and len(rows)>1 and resize[1].casefold() not in ('them','all','it','everything','the plan','the draft'):
        selected = indices(resize[1])
        if selected:
            servings = servings_requested('for '+resize[2])
            for index in selected:
                _resize(_dish(rows[index]), servings)
            return say('I changed the serving count for the selected entries. Check the quantities and cook times.')
    change = re.fullmatch(r'(?:change|replace|swap|switch|make|turn) (.+?) (?:to|into|with|for) (.{1,200})', phrase, re.I)
    if change:
        target, value = change.groups()
        # Let the serving and time handlers process "make it for four" and "change it to 3 pm".
        clock_or_size = re.fullmatch(rf'(?:{DAY}(?: at {CLOCK})?|{CLOCK}|\d+(?: servings?| people)?|(?:{"|".join(NUMBER_WORDS)})(?: servings?| people)?)',value,re.I)
        positions = indices(target)
        if not clock_or_size and phrase.casefold().startswith(('swap ','replace ','switch ')) and not any(
                _dish(r).get('name','').casefold() == target.casefold() for r in rows):
            replaced = _substitution(rows, target, value)
            if replaced:
                return replaced
        if not clock_or_size and len(positions)==1:
            row = rows[positions[0]]
            original = _dish(row)
            dish = replacement_dish(value, context, original.get('servings'), allow_similar=not phrase.casefold().startswith('change '))
            for field in ('label', 'time'):
                if field in original:
                    dish[field] = original[field]
            row['payload']['meal_data' if row['tool']=='add_meal' else 'recipe'] = dish
            row['summary'] = dish['name']
            return say('Here’s the revised draft. The other entries are unchanged.' if len(rows)>1 else 'Here’s the replacement.')
        if not clock_or_size and not positions:
            return _substitution(rows, target, value)
    move = re.fullmatch(r'(?:move|reschedule|change|shift) (.+?) (?:to|on|at|for) (.+)',phrase,re.I)
    if move and len(rows)>1 and move[1].lower() not in ('it','this','that','all','them','everything'):
        chosen = indices(move[1])
        if chosen and all(rows[i]['tool']=='add_meal' for i in chosen):
            day, clock = when(move[2], current)
            if not _has_date(move[2]) and not clock:
                return None
            for i in chosen:
                if _has_date(move[2]):
                    rows[i]['payload']['date'] = day.isoformat()
                if clock:
                    _dish(rows[i])['time']=clock
            return say('Only those draft entries moved. Check the times before saving.')
        if re.search(r'\b(?:first|second|third|last|day \d+)\b', move[1],re.I):
            return say('Which entry did you mean? Try its name, or change the day in the draft.')
    book = re.fullmatch(r'(?:add|schedule|put|plan|log|make) (it|that|this|this recipe|that recipe|this one)(?: (.*))?',phrase,re.I)
    if book and len(rows)==1 and not re.fullmatch(r'(?:for )?(?:\d+|'+'|'.join(NUMBER_WORDS)+r')(?: servings?| people| portions?)?',book[2] or '',re.I):
        suffix = book[2] or ''
        if suffix and not _has_date(suffix) and not re.search(rf'\b{CLOCK}\b|\b(?:plan|calendar)\b',suffix,re.I):
            return None
        old = rows[0]
        if old['tool']=='save_recipe' or phrase.casefold().startswith(('log','put','add','schedule')):
            day,clock = when(suffix, current)
            dish = _dish(old)
            if clock:
                dish['time'] = clock
            payload = {'date': day.isoformat() if _has_date(suffix) else old['payload'].get('date',day.isoformat()), 'meal_data':dish}
            if phrase.casefold().startswith('log'):
                payload['log'] = True
            rows = [{'tool':'add_meal','payload':payload,'summary':dish['name']}]
            return say('Here it is, ready to add.')
    return None
