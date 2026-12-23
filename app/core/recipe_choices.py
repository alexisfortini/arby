"""Rank saved recipes and clearly separate starter ideas for open-ended questions."""
import re

from app.core.inspiration import RECIPES, ingredients_in, matches_preferences, pantry_terms, words


_DISCOVERY = re.compile(
    r"\b(?:"
    r"what (?:else )?(?:can|should|could|shall) (?:i|we) (?:make|cook|eat|have)"
    r"|what(?:['’]s| is) (?:a good|something|for (?:dinner|lunch|breakfast))"
    r"|(?:don['’]t know|not sure|undecided) (?:what|about what) to (?:make|cook|eat|have)"
    r"|(?:ideas?|suggestions?|options?|recommendations?) (?:for|using|from|with|of)\b"
    r"|(?:show|suggest|recommend|find|pick|give) (?:me )?(?:a |some |several |a few |three |3 )?"
    r"(?:recipes?|meals?|ideas?|suggestions?|options?|dinners?|lunch(?:es)?|breakfasts?|snacks?|desserts?|drinks?|something|anything)\b"
    r"|(?:use|cook with) what (?:i|we) have\b"
    r"|(?:what|which) (?:one|recipe|meal) (?:from|in) (?:my|our|the)\b"
    r"|(?:check|look|search|pick) (?:in |through |from )?(?:my|our) (?:pdfs?|cookbook|recipe library)\b"
    r"|^(?:only )?(?:from )?(?:my |our )?(?:pdfs?|saved recipes?)(?: only)?[.!? ]*$"
    r"|recipe for\b"
    r"|(?:dinner|lunch|breakfast|meal|recipe|food|snack|drink|dessert) (?:ideas|options|suggestions|recommendations)\b"
    r"|surprise me\b"
    r")",
    re.I,
)
_OTHER_CHOICES = re.compile(
    r"^(?:(?:please |show me |give me |try |any )+)?(?:"
    r"something (?:else|different)|anything else|what else(?: (?:can|could) (?:i|we) (?:make|cook|have|eat))?"
    r"|another(?: one| recipe| option)?|(?:more|other|different|new)(?: options| choices| ideas| recipes| ones)?"
    r")(?: please)?[?.! ]*$",
    re.I,
)
_CHANGE = re.compile(
    r"^(?:(?:please|can you|could you|would you)\s+)*"
    r"(?:add|plan|prep|schedule|cook|save|log|move|swap|replace|change|remove|delete|update|"
    r"remember|import|cross off|mark|scale|edit|double|halve)\b",
    re.I,
)
_SCHEDULE = re.compile(
    r"\b(?:"
    r"(?:for|over|across) (?:the )?(?:next )?(?:\d{1,3}|a|two|three|four|five|six|seven|few) (?:days?|weeks?|nights?)"
    r"|throughout (?:the |this |next )?week"
    r"|(?:every|each) (?:day|night|weekday|week|(?:mon|tues|wednes|thurs|fri|satur|sun)day)"
    r")\b",
    re.I,
)
_RECIPE_SECTIONS = re.compile(r"(?im)^\s*(?:ingredients|directions|instructions|method)\s*:")
_RUNTIME = re.compile(r"\b(under|less than|in|within|at most|up to)?\s*(\d{1,3})[ -]*(?:min(?:ute)?s?)\b")
_EXCLUDE = re.compile(
    r"\b(?:without|avoid(?:ing)?|allergic to|no)\s+([\w-]+(?:\s+and\s+[\w-]+){0,5})",
    re.I,
)
_PDF_REQUEST = re.compile(r"\bpdfs?\b", re.I)
_SAVED_REQUEST = re.compile(
    r"\b(?:saved recipes?|(?:my|our) (?:recipes?|cookbook|(?:recipe )?library)"
    r"|(?:from|in|using) (?:the )?(?:recipe library|cookbook|library))\b",
    re.I,
)
_NEW_IDEAS = re.compile(
    r"\boutside (?:my |our |the )?saved recipes\b"
    r"|^(?:please )?(?:generate|invent) (?:me )?(?:a |some |new )?(?:recipes?|meal ideas|dinner ideas)\b",
    re.I,
)
_MOMENT = re.compile(r"\b(breakfast|brunch|lunch|dinner|supper|snack|side|dessert|drinks?|beverage)\b")
_EXTRA_STOP = set(
    "about absolute actually anyone anything ask based best can choose choices could cookbook "
    "consider cooking tonight today tomorrow want would like makes make meal some need find "
    "food choose dinner supper lunch breakfast brunch drink beverage side snack dessert really something "
    "right now recommend recommendation show look looked ideas idea quick easy simple fast give "
    "different another else surprise suggest suggestion uncertain undecided sure options option "
    "minutes mins maximum least served servings serving people guest vegan vegetarian gluten-free dairy-free "
    "gluten dairy allergics allergic paste source pdf file folder library recipe saved use using "
    "morning afternoon evening could please bought tried don know got you feel craving "
    "think thinking looking unsure hungry need tell dinner option cafe other hoping "
    "minute minutes under within less than more only list few week weekend weekdays "
    "present available own produce around was were are what whatever works little "
    "not these check browse through search pick scan cookbook recipes".split()
)
_GENERATED = {
    'arby', 'rb', 'r.b.', 'ai', 'chef', 'ai generated', 'generated',
    'arby generated', 'rb generated', 'starter', 'built in', 'llm', 'ai assisted',
    'assistant', 'sous chef', 'head chef', 'gemini', 'openai', 'anthropic', 'grok',
}
_DRINK_WORDS = {'drink', 'beverage', 'smoothie', 'cocktail', 'mocktail', 'latte',
                'tea', 'lemonade', 'juice', 'spritz', 'shake', 'coffee'}
_DESSERT_WORDS = {'dessert', 'cake', 'cookie', 'brownie', 'pudding', 'icecream'}
_MOMENT_LABELS = {
    'breakfast': {'breakfast', 'brunch', 'pancake', 'waffle', 'omelette', 'frittata',
                  'granola', 'porridge'},
    'main': {'main', 'dinner', 'lunch', 'supper', 'entrée', 'entree', 'soup',
             'sandwich', 'stew', 'salad', 'pasta'},
    'side': {'side', 'snack', 'appetizer', 'starter', 'dip'},
    'dessert': _DESSERT_WORDS,
    'drink': _DRINK_WORDS,
}
_CATEGORY = {
    'brunch':'breakfast', 'dinner':'main', 'lunch':'main', 'supper':'main',
    'snack':'side', 'drinks':'drink', 'beverage':'drink',
}


def is_recipe_discovery(message, *, following_choices=False):
    """Recognize suggestions while leaving explicit edits and plans to their handlers."""
    text = message.strip()
    if not text or len(text) > 800 or _RECIPE_SECTIONS.search(text):
        return False
    if _CHANGE.match(text) or _SCHEDULE.search(text):
        return False
    return bool(_DISCOVERY.search(text) or (following_choices and _OTHER_CHOICES.fullmatch(text)))


def asks_for_other_choices(message):
    return bool(_OTHER_CHOICES.fullmatch(message.strip()))


def asks_for_saved_recipes(message):
    return bool(_PDF_REQUEST.search(message) or _SAVED_REQUEST.search(message))


def asks_for_new_ideas(message):
    return bool(_NEW_IDEAS.search(message))


def is_saved_recipe(row):
    """Skip generated suggestions and incomplete drafts in the cookbook."""
    source = re.sub(r"[_-]+", ' ', (row.get('source') or '').casefold()).strip()
    return bool(
        row.get('id') and row.get('name') and not row.get('starter') and source not in _GENERATED
        and any(line.strip() for line in row.get('ingredients') or ())
        and any(line.strip() for line in row.get('instructions') or ())
    )


def is_pdf_recipe(row):
    source = (row.get('source') or '').strip().casefold()
    filename = row.get('filename') or ''
    return source == 'pdf' or filename.casefold().endswith('.pdf')


def _normalized_name(name):
    return ' '.join(re.findall(r'\w+', name.casefold()))


def _terms(text):
    return ingredients_in(text) - _EXTRA_STOP


def _labels(recipe):
    category = recipe.get('category') or ''
    tags = ' '.join([category, recipe.get('protein') or '', *(recipe.get('tags') or ())])
    explicit = words(tags)
    name = words(recipe['name'])
    combined = explicit | name
    for diet in ('gluten', 'dairy'):
        if re.search(rf'{diet}[ -]free', tags, re.I):
            explicit.add(diet + '-free')
    return explicit, name, combined


def _suitable_moment(moment, labels):
    if not moment:
        return True
    fit = labels & _MOMENT_LABELS[moment]
    if moment == 'main':
        # Old PDFs are not consistently categorized. An unclassified savory
        # recipe can still be a meal, while a known dessert or drink stays out.
        return bool(fit or not labels & (_DRINK_WORDS | _DESSERT_WORDS
                                         | _MOMENT_LABELS['breakfast'] | _MOMENT_LABELS['side']))
    return bool(fit)


def recipe_choices(message, context, *, exclude=(), limit=3):
    """Return the exact stored recipes that suit the request in ranked order."""
    saved = (row for row in context.get('recipes', ()) if is_saved_recipe(row))
    return _rank_choices(message, context, saved, exclude, limit)


def starter_choices(message, context, *, exclude=(), limit=3):
    """A separate source for Built-in on a fresh account. Never invent library IDs."""
    if asks_for_saved_recipes(message):
        return []
    ideas = ({**row, 'id': 'starter:' + row['starter']} for row in RECIPES)
    return _rank_choices(message, context, ideas, exclude, limit, starter=True)


def _rank_choices(message, context, candidates, exclude, limit, *, starter=False):
    if limit <= 0:
        return []
    query = re.sub(r'\bone pot\b', 'one-pot', message.casefold())
    moment_match = _MOMENT.search(query)
    moment = _CATEGORY.get(moment_match[1], moment_match[1]) if moment_match else None
    if not moment and re.search(r'\b(?:tonight|this evening)\b', query):
        moment = 'main'
    time = _RUNTIME.search(query)
    minutes_limit = int(time[2]) - int(time[1] in ('under', 'less than')) if time else None
    requested = _terms(_EXCLUDE.sub(' ', query))
    if starter and not moment and not requested:
        moment = 'main'
    forbidden = set().union(*(_terms(match[1]) for match in _EXCLUDE.finditer(query)))
    pantry, soon = pantry_terms(context)
    preference = (context.get('preferences', {}).get('long_term_preferences') or '').casefold()
    liked = _terms(_EXCLUDE.sub(' ', preference))
    excluded = {identity.casefold() for identity in exclude}
    previous = {_normalized_name(name) for name in context.get('recent_meals', ()) if name}
    pdf_only = bool(_PDF_REQUEST.search(query))

    ranked = []
    for row in candidates:
        name_key = _normalized_name(row['name'])
        if row['id'].casefold() in excluded or row['name'].casefold() in excluded:
            continue
        pdf = is_pdf_recipe(row)
        if pdf_only and not pdf:
            continue
        tags, names, labels = _labels(row)
        if not _suitable_moment(moment, labels):
            continue
        foods = ingredients_in(' '.join(row['ingredients']))
        if forbidden & (foods | names) or not matches_preferences(query + ' ' + preference, tags, foods | names):
            continue
        minutes = row.get('prep_minutes', 0) + row.get('cook_minutes', 0)
        if minutes_limit is not None and not 0 < minutes <= minutes_limit:
            continue
        named = len(requested & names)
        ingredient = len(requested & (foods | tags))
        if requested and not (named or ingredient):
            continue
        # A shared word like ginger alone doesn't make a smoothie a match for
        # a request to use rice, mushrooms and ginger.
        if starter and not requested.issubset(names | foods | tags):
            continue
        # The complete request comes first. Favor matching PDFs, then pantry
        # fit, dishes that use up ingredients soon, and variety across meals.
        score = (
            len(requested & (names | foods | tags)), named, pdf,
            2 * len(pantry & foods) + len(soon & foods), name_key not in previous,
            len(liked & (foods | names | tags)), row.get('rating') or 0,
        )
        ranked.append((score, name_key, row))

    choices, seen = [], set()
    for _, name_key, row in sorted(ranked, key=lambda entry: entry[0], reverse=True):
        if name_key in seen:
            continue
        seen.add(name_key)
        choices.append(row)
        if len(choices) == limit:
            break
    return choices


def recipe_photo(url):
    """Use attached photos only. Previously stored suggestions may contain generated art."""
    if not isinstance(url, str):
        return None
    if url.startswith(('/media/recipe_images/', 'https://', 'http://')):
        return url
    return None


def choice_card(row, recipe_url):
    """Expose only the fields needed to preview an existing recipe."""
    label = (
        'Starter recipe' if row.get('starter')
        else 'From your PDF library' if is_pdf_recipe(row)
        else 'From your saved links' if row.get('source_url')
        else 'From your recipes'
    )
    return {
        'id':row['id'], 'name':row['name'], 'recipe_url':recipe_url, 'source_label':label,
        'servings':row.get('servings'), 'prep_minutes':row.get('prep_minutes', 0),
        'cook_minutes':row.get('cook_minutes', 0),
        'cook_url':None if row.get('starter') else '/library/cook/' + row['id'],
        'image_url':recipe_photo(row.get('image_url')),
    }
