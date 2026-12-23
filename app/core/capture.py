"""No-key kitchen shortcuts. Keep the original text when interpretation is uncertain."""
import re
import json
from copy import deepcopy
from datetime import date, timedelta

from app.core.draft_changes import revise
from app.core.plan_commands import saved_plan_command
from app.core.spoken_schedule import REPEAT, normalize_at, occurrences, repeat_request
from app.core.inspiration import NUMBER_WORDS
from app.core.inspiration import ingredients_in, pantry_terms, suggest, words, RECIPES
from app.core.recipe_tools import QUANTITY, UNITS, UNICODE_FRACTIONS, number, structured_recipe, scale_ingredients

UNITS_EXTRA = 'ct bags bag bunch bunches cans can jar jars bottles bottle gallon gallons slice slices cloves clove package packages pack packs pinch handful box boxes'.split()
UNIT = re.compile('^(' + '|'.join(sorted({*UNITS, *UNITS_EXTRA}, key=len, reverse=True)) + r')\.?\s+(?:of\s+)?(.+)$', re.I)
COUNTS = NUMBER_WORDS
HEADINGS = {
    'ingredients': 'ingredients', 'ingredient': 'ingredients', 'what you need': 'ingredients',
    "you'll need": 'ingredients', 'you’ll need': 'ingredients',
    'method': 'instructions', 'instructions': 'instructions', 'preparation': 'instructions',
    'directions': 'instructions', 'steps': 'instructions', 'how to make it': 'instructions',
    'direction': 'instructions', 'instruction': 'instructions',
    'notes': 'notes', 'note': 'notes',
}
HEADER = re.compile('^(' + '|'.join(HEADINGS) + r')\s*(?::\s*(.*)|$)', re.I)
STEPS = re.compile(r'^(?:step\s*\d+|\d+[.)]\s|add |mix |bring |pour |heat |place |slice |stir |cook |boil |chop |whisk |sauté |blend |preheat |combine |serve |bake |mash |layer |fold |cut |chill |toss |drain |spoon |toast |melt |roast |spread |season |simmer |garnish )', re.I)


def pantry_item(line):
    name = re.sub(r'^[-•*]\s*', '', line.strip())
    name = re.sub(r'^(?:a|an|some)\s+', '', name, flags=re.I)
    quantity, unit = 1, 'ct'
    counted = bool(re.match(r'^(?:a|an)\s+', line.strip(), re.I))
    numeric = ''.join((' ' + UNICODE_FRACTIONS[c]) if c in UNICODE_FRACTIONS else c for c in name)
    count, _, tail = numeric.partition(' ')
    if count.lower() in COUNTS:
        numeric = str(COUNTS.index(count.lower())) + ' ' + tail
    match = QUANTITY.match(numeric)
    if match and match[3].strip() and not match[2]:
        try:
            quantity = float(number(match[1]))
            counted = True
            name = match[3].strip()
        except (ValueError, OverflowError, ZeroDivisionError):
            raise ValueError('Check the quantities in your list.')
    match = UNIT.match(name)
    if match:
        unit, name = match[1].lower(), match[2].strip()
    if not name or len(name) > 200:
        raise ValueError('Use a short name for each ingredient. Separate items with commas or new lines.')
    return {'item': name, 'quantity': quantity, 'unit': unit, **({} if counted else {'unmeasured': True})}


def split_list(text):
    text = re.sub(r"^(?:i have|i’ve got|i've got|i got|i bought|we have|add|we bought)\s+", '', text.strip(), flags=re.I)
    return [s.strip(' .•\t-') for s in re.split(r'[,;\n]+|\s+\band\s+|,\s*and\s+', text, flags=re.I)
            if s.strip(' .•\t-')]


def pantry_items(text):
    entries = [pantry_item(re.sub('^and ', '', s, flags=re.I)) for s in split_list(text)]
    if not 1 <= len(entries) <= 200:
        raise ValueError('Enter a list of up to 200 items at a time.')
    return entries


def read_recipe(text):
    raw = text.strip()
    if not raw or len(raw) > 60000:
        raise ValueError('Paste a recipe up to 60,000 characters long.')
    if raw.startswith(('{', '[')):
        try:
            data = structured_recipe(json.loads(raw))
        except (ValueError, RecursionError):
            data = None
        if data:
            return {**data, 'original_text': raw}
    # Handle spoken sections, formatted chat messages and single-line recipes.
    expanded = re.sub(r'[ \t]+', ' ', raw)
    expanded = re.sub(r'\n(?:[ \t]*\n)+', '\n', expanded)
    expanded = re.sub(r'(?i)(?:\s+|[.;]\s*)(ingredients|instructions|directions|method|steps|notes)\s*[:.]\s*', r'\n\1:\n', expanded)
    # Recognize dictated headings without punctuation where both sections are clear.
    if '\n' not in expanded and re.search(r'\bingredients\b.+\b(?:steps|instructions|directions|method)\b', expanded, re.I):
        expanded = re.sub(r'\s+(ingredients|steps|instructions|directions|method)\s+', r'\n\1:\n', expanded, flags=re.I)
    expanded = re.sub(r'(?i)(?:^|\s+)(?=step\s+\d+\s*[:.]\s*)', '\n', expanded)
    lines = [s.strip().lstrip('#*•-> ').rstrip('* ').replace('**', '') for s in expanded.splitlines() if s.strip()]
    result = {'id': 'draft', 'source': 'user', 'category': 'Uncategorized', 'protein': 'Unspecified',
              'ingredients': [], 'instructions': [], 'tags': [], 'notes': '', 'name': ''}
    numeric_title = any(re.match(r'^(?:ingredients?|what you need)\b', s, re.I) for s in lines[1:6])
    if lines and not HEADER.match(lines[0]) and (numeric_title or not QUANTITY.match(lines[0])) and len(lines[0]) <= 200:
        result['name'] = re.sub(r'^(?:(?:save|import|add)(?: this)? )?(?:recipe|title|name):?\s+', '', lines.pop(0), flags=re.I).strip(': ')
    section = None
    for line in lines:
        match = HEADER.match(line)
        if match:
            section = HEADINGS[match[1].casefold()]
            line = (match[2] or '').strip()
        if not line:
            continue
        serves = re.fullmatch(r'(?:serves?|yield|makes|servings?)\s*:?\s*(\d{1,4}(?:\.\d{1,3})?)(?:\s+(?:people|servings?|portions?|cups?|pieces?|cookies?|drinks?|muffins?))?', line, re.I)
        serves = serves or re.fullmatch(r'(\d{1,4}(?:\.\d{1,3})?)\s+(?:servings?|portions?)', line, re.I)
        duration = re.fullmatch(r'(prep|cook)(?:\s*time)?\s*:?\s*(\d{1,4})\s*(?:min(?:ute)?s?)?', line, re.I)
        if re.fullmatch(r'(?:source[: ]+)?https?://\S+', line, re.I):
            result['source_url'] = line[line.lower().index('http'):].rstrip(',.')
        elif serves and 0 < float(serves[1]) <= 1000:
            result['servings'] = float(serves[1]) if '.' in serves[1] else int(serves[1])
        elif duration:
            result[duration[1].lower() + '_minutes'] = int(duration[2])
        elif section == 'notes':
            result['notes'] = (result['notes'] + '\n' + line).strip()
        elif section == 'instructions' or ((STEPS.match(line) or (result['ingredients'] and line.endswith('.'))) and (section != 'ingredients' or re.match(r'^step\s+\d+',line,re.I))):
            section = 'instructions'
            steps = re.split(r'(?:^|\s+)(?:step\s*)?\d+[.:)]\s+', line, flags=re.I)
            result['instructions'].extend(s.strip() for s in steps if s.strip())
        elif section == 'ingredients' or QUANTITY.match(line) or len(line) < 110:
            result['ingredients'].extend(i.strip() for i in re.split(r';|,(?=\s*(?:\d|[¼½¾⅓⅔]|(?:one|two|three|four|five|six)\b))', line) if i.strip())
        else:
            result['notes'] = (result['notes'] + '\n' + line).strip()
    result['name'] = result['name'] or 'My recipe'
    # Keep the entire source available to fix any ambiguities in the editor.
    result['original_text'] = raw
    return result


def when(message, today):
    text = message.casefold()
    explicit = re.search(r'\b\d{4}-\d{2}-\d{2}\b', text)
    if explicit:
        today = date.fromisoformat(explicit[0])
    elif 'day after tomorrow' in text:
        today += timedelta(days=2)
    elif 'tomorrow' in text:
        today += timedelta(days=1)
    elif 'yesterday' in text:
        today -= timedelta(days=1)
    else:
        for i, day in enumerate(('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday')):
            if day in text:
                today += timedelta(days=(i - today.weekday()) % 7 or (7 if 'next ' in text else 0))
                break
    at = re.search(r'(?:\bat\s+|\b)(\d{1,2})(?::(\d\d))?\s*(a\.?m\.?|p\.?m\.?)(?!\w)|\b(\d{1,2}):(\d\d)\b', text)
    time = '12:00' if re.search(r'\bnoon\b', text) else '00:00' if re.search(r'\bmidnight\b', text) else ''
    if at:
        hour, minute = int(at[1] or at[4]), int(at[2] or at[5] or 0)
        if at[3]:
            if not 1 <= hour <= 12:
                raise ValueError('Use a time such as 3 pm or 15:30.')
            hour = hour % 12 + (12 if at[3].startswith('p') else 0)
        if hour > 23 or minute > 59:
            raise ValueError('Use a time such as 3 pm or 15:30.')
        time = f'{hour:02d}:{minute:02d}'
    return today, time


def entry_shortcut(name, chosen_date):
    '''Recognize an explicit clock at either end of a quick-add line.'''
    if not isinstance(name, str):
        raise ValueError('Give this entry a name.')
    clock = r'(?:\d{1,2}(?::\d{2})?\s*[ap]\.?m\.?|\d{1,2}:\d{2})'
    patterns = [
        rf'^(?P<dish>.+?)\s+(?:at\s+|@\s*|[–—-]\s*)?(?P<clock>{clock})$',
        r'^(?P<dish>.+?)\s+(?:at\s+|@\s*)(?P<clock>midnight|noon)$',
        rf'^(?:at\s+)?(?P<clock>{clock})\s+(?:[–—-]\s*)?(?P<dish>.+)$'
    ]
    normalized = normalize_at(name.strip())
    for pattern in patterns:
        parsed = re.fullmatch(pattern, normalized, re.I)
        if parsed:
            _, at = when(parsed['clock'], date.fromisoformat(chosen_date))
            return {'name': parsed['dish'].strip(), 'time': at}
    return {'name': name.strip()}


def _plan_labels(query, context, first_day, clock):
    """Preserve user order, repetitions and times in explicit lists of labels."""
    duration = r'(?:\d{1,3}|a|few|' + '|'.join(COUNTS) + r')\s+days?|(?:a |this |next )?week'
    first = re.search(rf'\b(?:{duration})(?:\s+(?:of|with|including)\s+|\s*:\s*)(.+)', query)
    last = re.search(rf'^(?:(?:please|can you|could you)\s+)*(?:plan|suggest|organize|give me|make)\s+(.+?)\s+for (?:the next )?(?:{duration})\b', query)
    labels = []
    if first or last:
        portion = (first or last)[1]
        portion = re.split(r'\s+(?:starting|from|for|under|within|tomorrow|today|using|without|with|avoiding)\b',portion,1)[0].strip('.!? ')
        if portion:
            entries = re.split(r'\s*[,;+]\s*(?:and\s+)?|\s+and\s+', portion)
            labels = [entry_shortcut(entry, first_day.isoformat()) for entry in entries if entry.strip()]
            query = query.replace(portion, ' ', 1)
    if not labels:
        # Shorthand such as “three dinners” or “lunch and brunch every weekday”.
        aliases = {name:name for name in ('breakfast','lunch','dinner','snack','drink','brunch','dessert','supper','tea','coffee')}
        aliases.update({s:s for s in context.get('shortcuts',[]) if s})
        aliases.update({name+('es' if name.endswith('ch') else 's'):name for name in list(aliases)})
        pattern = r'\b(?:'+'|'.join(map(re.escape, sorted(aliases,key=len,reverse=True)))+r')\b'
        heading = re.split(r'\s+(?:without|using|with|avoiding|no)\b',query,1)[0]
        labels = [{'name':aliases[match[0]]} for match in re.finditer(pattern,heading)] or [{'name':'dinner'}]
        query = re.sub(pattern, ' ', heading) + query[len(heading):]
    if any(len(row['name']) > 80 for row in labels):
        raise ValueError('Keep each label under 80 characters. Put longer instructions in the plan notes.')
    if any(row.get('time') for row in labels):
        clock = ''
    for row in labels:
        row.setdefault('time', clock)
    return labels, query


def wants_recipe_plan(message):
    lower = message.strip().casefold()
    repeat = REPEAT.search(lower)
    request_plan = re.match(r'^(?:(?:please|can you|could you)\s+)*(?:plan|suggest|organize|give me|make)\b', lower)
    generic_meal = re.search(r'\b(?:meals?|breakfasts?|(?:br|l)unch(?:es)?|dinners?|snacks?|drinks?|suppers?|desserts?)\b',lower)
    return bool(request_plan and ((repeat and generic_meal) or (not repeat and re.search(r'\b(?:days?(?! after tomorrow)|week|dinners|(?:l|br)unches|breakfasts|snacks|meals|drinks|desserts|suppers)\b', lower))))


def quick_reply(message, context, messages):
    """Built-in mode handles common requests without contacting a provider."""
    text = message.strip()
    lower = text.casefold()
    current = date.fromisoformat(context['today'])

    def action(tool, summary, **payload):
        return {'tool': tool, 'summary': summary, 'payload': payload}

    def reply(copy, *actions):
        return {'reply': copy, 'actions': list(actions)}

    def schedule(dish, date_value, label='', at='', done=False):
        return action('add_meal', dish['name'], date=date_value.isoformat(),
                      meal_data={**dish, 'label': label, 'time': at}, **({'log': True} if done else {}))

    from app.core.kitchen_questions import answer
    result = answer(text, context, current, when)
    if result:
        return reply(result)
    from app.core.plan_capture import plan_text
    parsed = plan_text(text, current, context.get('recipes', []))
    if parsed:
        return reply('Check the dates and choose what to keep. These entries will join your plan without replacing anything.', *parsed)
    use_ingredients = bool(re.search(r"\b(?:what can i|what should i|use what|i have|i’ve got|i've got|from my pantry|in the fridge|in my fridge|make (?:something )?(?:from|with))\b", lower))
    is_list = re.match(r'^(?:add|buy|log|schedule|groceries|pantry|shopping|plan)\b', lower)
    is_recipe = (lower.startswith(('{','[')) or re.search(r'\b(?:ingredients|directions|instructions|method|steps)\s*[:.]', lower)
                 or re.search(r'\bingredients\b.+\b(?:steps|directions|instructions|method)\b', lower, re.S)
                 or (len(text.splitlines()) > 2 and not is_list and not use_ingredients))
    if is_recipe:
        from app.core.cookbook_import import read_cookbook
        drafts = read_cookbook(text)
        if len(drafts) > 100:
            return reply('That’s quite a collection. [Import the cookbook](/library/import-review?kind=text) to review everything together.')
        lead = (f'I found {len(drafts)} recipes. Edit or skip any of them before saving.'
                if len(drafts)>1 else 'Here’s an editable copy. Check the quantities and steps before saving.')
        return reply(lead, *[action('save_recipe', draft['name'], recipe=draft) for draft in drafts])
    items = re.match(r'^(?:please )?(?:add |put )?(.+?)\s+(?:on|to|in|into) (?:my |the )?(pantry|shopping list|groceries|grocery list)[.!]?$', lower, re.S)
    command = re.match(r'^(?:please )?(?:add (?:to (?:my |the )?)?)?(pantry|shopping list|buy|groceries|grocery list)\b\s*:?\s*(.+)$', lower, re.S)
    if (items or command) and not use_ingredients and not (items and re.fullmatch(r'(?:the |these |its |all )?ingredients', items[1]) and messages):
        name, content = (items[2], items[1]) if items else (command[1], command[2])
        if name == 'pantry':
            parts = pantry_items(content)
            return reply('Here’s what I picked up from your list.',
                         *[action('add_pantry', row['item'], **row) for row in parts])
        parts = split_list(content)
        return reply('Ready to add to your shopping list.', action('add_groceries', ', '.join(parts), items=parts))
    text = normalize_at(text)
    lower = text.casefold()
    day, time = when(text, current)
    prior = messages[-1].get('proposal', {}) if messages else {}
    previous = prior.get('actions', []) if prior.get('status') == 'pending' else []
    revised_draft = revise(text, previous, context, current, when)
    if revised_draft:
        return revised_draft
    if previous and re.search(r'\b(?:(?:move|change|make|switch|shift|reschedule) (?:it|this|that|them|all|everything|the plan|the draft)|tomorrow instead|instead at|actually(?: at)? (?:today|tomorrow|\d))\b', lower) and (time or re.search(r'tomorrow|today|\d{4}-|day\b', lower)):
        revised = deepcopy(previous)
        scheduled = [a['payload'] for a in revised if a['tool'] == 'add_meal']
        if scheduled:
            delta = day - date.fromisoformat(scheduled[0]['date'])
            for item in scheduled:
                if re.search(r'tomorrow|today|\d{4}-|day\b', lower):
                    item['date'] = (date.fromisoformat(item['date']) + delta).isoformat()
                if time:
                    item['meal_data']['time'] = time
            if revised != previous:
                return reply('Here’s the revised timing.', *revised)
    adjust = re.fullmatch(r'(?:(?:please )?(?:make|scale|change|adjust|double|halve)(?: it| that| this| them| the recipe)?(?: to| for)?\s*)?(\d{1,3}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)?(?: servings?| people| portions?)?(?: please)?[.!?]*',lower)
    if previous and adjust and (adjust[1] or lower.startswith(('double','halve'))):
        revised = deepcopy(previous)
        for item in revised:
            recipe = item['payload'].get('meal_data') or item['payload'].get('recipe')
            if not recipe or not recipe.get('ingredients'):
                continue
            old = recipe.get('servings') or 1
            value = adjust[1]
            new = (int(value) if value.isnumeric() else COUNTS.index(value)) if value else float(old)*(2 if 'double' in lower else .5)
            scaled = scale_ingredients(recipe['ingredients'],old,new)
            recipe.update(ingredients=scaled['ingredients'], servings=scaled['servings'])
        if revised != previous:
            return reply('Here’s the adjusted recipe. Double-check items without quantities and the cooking times.', *revised)
    if len(previous)==1 and re.fullmatch(r'(?:please )?(?:save|keep)(?: it| this| that| this recipe| the recipe)?(?: to (?:my )?(?:recipes|cookbook|library))?[.! ]*', lower):
        dish = previous[0]['payload'].get('meal_data')
        if dish:
            return reply('Ready to keep in Recipes.', action('save_recipe',dish['name'],recipe=deepcopy(dish)))
    if len(previous)==1 and re.fullmatch(r'(?:please )?(?:add|put|send)(?: the| these| its| all)? ingredients (?:on|to|in) (?:my |the )?(?:list|shopping list|groceries|grocery list)[.! ]*',lower):
        dish = previous[0]['payload'].get('meal_data') or previous[0]['payload'].get('recipe')
        if dish and dish.get('ingredients'):
            return reply('Review the ingredients before adding them.', action('add_groceries',dish['name'],items=dish['ingredients']))
    change = saved_plan_command(text, context, prior, current, when)
    if change:
        return change
    repeat = REPEAT.search(lower)
    if wants_recipe_plan(lower):
        if repeat:
            query, recurrence = repeat_request(lower)
            schedule_days = occurrences(when(query, current)[0], recurrence)
        else:
            query = lower
            duration = re.search(r'\b(\d{1,3}|few|'+'|'.join(COUNTS)+r')\s+(?:days?|meals?|dinners?|(?:br|l)unch(?:es)?|breakfasts?|snacks?|drinks?|desserts?|suppers?)\b', lower)
            amount = duration[1] if duration else ('7' if 'week' in lower else '1' if re.search(r'\ba day\b',lower) else '3')
            count = int(amount) if amount.isnumeric() else COUNTS.index(amount) if amount in COUNTS else 3
            if not 1 <= count <= 200:
                raise ValueError('Use up to 200 entries per draft, or make a repeat in Plan.')
            schedule_days = occurrences(day, (count, set(), False))
        slots, query = _plan_labels(query, context, day, time)
        if len(slots)*len(schedule_days)>200:
            return reply('Try a shorter repeat or use [Plan](/calendar) for a longer one.')
        exclusions = re.findall(r'\b(?:no|without|avoid|avoiding)\s+[\w-]+', query)
        if exclusions:
            prefs = context.get('preferences', {})
            context = {**context, 'preferences':{**prefs,'long_term_preferences':
                       ' '.join([prefs.get('long_term_preferences') or '', *exclusions]).replace('avoiding ','avoid ')}}
            for value in exclusions:
                query = query.replace(value,'')
        from app.core.plan_drafts import saved_plan_meals
        from app.core.recipe_choices import is_saved_recipe

        if any(is_saved_recipe(row) for row in context.get('recipes', [])):
            needs = [(booked, row) for booked in schedule_days for row in slots]
            targets = [{'token': index, 'label': row['name']} for index, (_, row) in enumerate(needs)]
            plan_query = re.sub(
                r'^(?:(?:please|can you|could you)\s+)*(?:plan|suggest|organize|give me|make)\b'
                r'|\b(?:(?:start|starting|beginning) (?:on )?)?(?:today|tomorrow|\d{4}-\d{2}-\d{2})\b'
                r'|\b(?:start|starting|beginning|a|days?|nights?|week|every|few)\b'
                r'|\b(?:' + '|'.join(COUNTS) + r')\b', '', query).strip()
            choices = saved_plan_meals(targets, context, plan_query)
            drafts = [schedule(choices[index], booked, row['name'].capitalize(), row['time'])
                      for index, (booked, row) in enumerate(needs) if index in choices]
            if not drafts:
                return reply('I couldn’t find saved recipes for that plan. Try another meal or open [Plan](/calendar).')
            lead = 'Here’s a draft from your saved recipes.'
            if len(drafts) < len(needs):
                lead += ' I left the entries without a match open.'
            return reply(lead, *drafts)
        drafts = []
        offsets = {}
        for booked in schedule_days:
            for row in slots:
                slot = row['name']
                # Keep a named food or drink specific even across a long repeat.
                rotate = 'offset' if slot in ('breakfast','lunch','dinner','snack','meal','drink','dessert') else 'index'
                dish = suggest(slot + ' ' + query, context, **{rotate: offsets.get(slot,0)})
                offsets[slot] = offsets.get(slot,0) + 1
                drafts.append(schedule(dish, booked, slot.capitalize(), row['time']))
        return reply('A first pass for your plan. Change any dish or date, or skip the ones you don’t want.', *drafts)
    manual = re.match(r'^(?:(?:please|can you|could you)\s+)*(log|add|schedule|put|plan|i had|i drank|i ate)\s+(.+)', text, re.I|re.S)
    if manual:
        done = manual[1].casefold() in ('log','i had','i drank','i ate')
        phrase, recurrence = repeat_request(manual[2])
        segments = re.split(r'\s*(?:;|\n)\s*',phrase)
        if len(segments)==1:
            # A conjunction inside a name ("mac and cheese") belongs to the dish.
            # Split only between two explicit timed entries.
            clock_token = r'(?:\d{1,2}(?::\d{2})?\s*[ap]\.?m\.?|\d{1,2}:\d{2}|noon|midnight)'
            boundary = rf'\b({clock_token})\s*(?:, *(?:and )?|\band\b)\s*(?=[^,\n]*?\b{clock_token}\b)'
            segments = re.sub(boundary, r'\1\n', phrase, flags=re.I).splitlines()
        if (recurrence[0] if recurrence else 1)*len(segments)>200:
            return reply('That’s a long list. Break it into a few messages so it’s easy to review.')
        proposed=[]
        for phrase in segments:
            booked,clock = when(phrase, current if len(segments)==1 or re.search(r'tomorrow|yesterday|day\b',phrase,re.I) else day)
            title = re.sub(r'\b(?:to (?:my |the )?(?:plan|calendar)|(?:for |on |starting |from )?(?:day after tomorrow|tomorrow|today|yesterday|tonight|(?:next )?(?:mon|tues|wednes|thurs|fri|satur|sun)day|\d{4}-\d{2}-\d{2})(?: (?:morning|evening|night|afternoon))?|this (?:morning|evening|night|afternoon)|(?:at )?(?:noon|midnight|\d{1,2}(?::\d{2})?\s*[ap]\.?m\.?|\d{1,2}:\d{2}))\b', '', phrase, flags=re.I)
            title = re.sub(r'^(?:and |add |then |a |an )+|\s+(?:for|at|on|please)$', '', title.strip(' ,.!?'), flags=re.I)
            title = ' '.join(title.split())
            if 0<len(title)<=200:
                match = next((r for r in context.get('recipes', []) if r['name'].casefold() == title.casefold()), None)
                dish = {**match, 'recipe_id': match['id']} if match else {'name': title[:1].upper() + title[1:], 'source': 'user'}
                for occurrence in occurrences(booked, recurrence):
                    proposed.append(schedule(dish, occurrence, at=clock, done=done))
            elif title:
                return reply('That’s longer than a name. Paste the recipe with an “Ingredients” heading or use [the editor](/library/add).')
        if proposed:
            return reply('Log this in your cooking history?' if done else 'Add this to your plan?' if len(proposed)==1 else 'Keep the entries you want. You can change any date or skip an item.', *proposed)
    if re.fullmatch(r'(?:hi|hello|help|hey|what can you do)[!?. ]*', lower):
        return reply('Try “Plan three dinners”, “Add an iced latte tomorrow at 2 pm”, or paste a recipe here. I can also turn “Pantry: eggs, milk, rice” into editable items.')
    turn = sum(1 for msg in messages if msg['role'] == 'assistant')
    query=lower
    if re.search(r'\b(?:another|different|something else|try again)\b',lower) and previous:
        last=previous[0]['payload'].get('meal_data') or previous[0]['payload'].get('recipe') or {}
        if last.get('category','').casefold()=='drink':
            query+=' drink'
        if last.get('name'):
            candidates=[r for r in (context.get('recipes',[]) + RECIPES) if r.get('name')!=last['name']]
        else:
            candidates=None
    else:
        candidates=None
    if re.search(r'\b(?:surprise|random)\b',lower):
        import secrets
        turn += secrets.randbelow(40)
    dish = None
    if use_ingredients and not re.search(r'\b(?:drinks?|beverages?|smoothies?|tea|coffee|cocktail|juice|latte|shake)\b', query):
        # A few ingredients are enough, even if the closest match is a drink.
        pantry, soon = pantry_terms(context)
        named = ingredients_in(query) - {'fridge', 'ingredient', 'need', 'time'}
        def score(item):
            parts = ingredients_in(' '.join(item.get('ingredients') or []))
            return 6 * len(named & parts) + 2 * len(pantry & parts) + 2 * len(soon & parts)
        try:
            food = suggest(query, context, index=turn, pool=candidates)
        except ValueError:
            food = None
        try:
            beverage = suggest('drink ' + query, context, index=turn, pool=candidates)
        except ValueError:
            beverage = None
        dish = beverage if beverage and (not food or score(beverage) > score(food)) else food
    if not dish:
        dish = suggest(query, context, index=turn, pool=candidates)
    generic = re.search(r'\b(?:ideas?|anything|something|surprise|random|another|different|quick|snack|breakfast|brunch|lunch|dinner|drinks?|dessert|easy|pantry|vegan|vegetarian|what i have|what can i|weeknight|hungry)\b',query)
    matches = words(query) & words(' '.join([dish['name'],*dish.get('tags',[]),*dish.get('ingredients',[])])) - {'and','for','the','with','from','that','some','make','have','can','recipe','give','how','like','want','need','serve','time','minute','cup'}
    if not matches and not generic and not use_ingredients:
        title = text
        for _ in range(5):
            title = re.sub(r'^(?:can you |please |could you |i want |i feel like making |i’d like |i would like |make me |give me |suggest |make |save |import |a |an |the |recipe for |how to make |how do i make )', '',title,flags=re.I).strip(' .!?')
        if title and len(title)<=150 and not re.match(r'^(?:what|why|can|do|change|how|are|is|when|where|which|please|tell)\b',title,re.I):
            custom={'name':title[:1].upper()+title[1:], 'source':'user'}
            return reply('That’s outside my built-in recipes. Here’s a blank draft for your idea. Paste the steps, edit it here or [connect AI](/settings?tab=connections) for a new recipe.',
                         action('save_recipe',custom['name'],recipe=custom))
        return reply('Built-in can match recipes, make simple plans and edit lists. Try “Suggest something quick”, paste a recipe or [connect AI](/settings?tab=connections) for a more specific answer.')
    if 'save' in lower and 'recipe' in lower:
        return reply('Here’s a recipe to keep or edit.', action('save_recipe', dish['name'], recipe=dish))
    if use_ingredients:
        parts = ingredients_in(' '.join(dish.get('ingredients', [])))
        pantry, _ = pantry_terms(context)
        mentioned = ingredients_in(query) - {'fridge', 'ingredient', 'need', 'time'}
        common = sorted(mentioned & parts) + sorted((pantry & parts) - mentioned)
        if common:
            # Preserve the cook's own wording (including plurals).
            actual, shared = {}, set(common)
            source = lower + ' ' + ' '.join(row['item'] for row in context.get('pantry', []) if row.get('item'))
            for word in re.findall(r'[\w-]{3,}', source):
                for token in words(word) & shared:
                    actual.setdefault(token, word)
            sample = list(actual.values())[:4] or common[:4]
            label = ', '.join(sample[:-1]) + ' and ' + sample[-1] if len(sample) > 1 else sample[0]
            hint = 'It uses ' + label + '. Check the other ingredients before you start.'
        elif not pantry and 'what i have' in lower:
            hint = 'Your pantry can stay empty. Tell me a couple of ingredients to narrow it down.'
        else:
            hint = 'I couldn’t match those ingredients in the selected recipes. Here’s another idea to adapt.'
        return reply('Try **' + dish['name'] + '**. ' + hint, schedule(dish, day, at=time))
    if re.fullmatch(r"what(?:['’]s| is) for (breakfast|brunch|lunch|dinner)(?: today| tonight| tomorrow)?[!?. ]*",lower):
        slot = re.search(r'\b(breakfast|brunch|lunch|dinner)\b',lower)[0]
        return reply('I don’t see '+slot+' on [Plan](/calendar?date='+day.isoformat()+'). How about **'+dish['name']+'**?',
                     schedule(dish,day,label=slot.capitalize()))
    return reply('Try **' + dish['name'] + '**. You can cook it now, change it, or pick a day.',
                 schedule(dish, day, at=time))
