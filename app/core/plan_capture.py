"""Read ordinary notes or RB's shared plan text into reviewable, additive entries."""
from calendar import day_abbr, day_name, month_abbr, month_name
from datetime import date, timedelta
import re

WEEK = {label.casefold(): day for names in (day_abbr, day_name) for day, label in enumerate(names)}
MONTH = {label.casefold(): month for names in (month_abbr, month_name)
         for month, label in enumerate(names) if label}
WEEK.update(tues=1, thur=3, thurs=3)
MONTH['sept'] = 9
WEEKDAY = '|'.join(sorted(WEEK, key=len, reverse=True))
MONTHNAME = '|'.join(sorted(MONTH, key=len, reverse=True))
HEADER = re.compile(
    rf'^(?:(?:(?:{WEEKDAY}),?\s+)?(?P<month>{MONTHNAME})\.?\s+(?P<day>\d{{1,2}})(?:,?\s+(?P<year>\d{{4}}))?'
    rf'|(?P<date>\d{{4}}-\d\d-\d\d)|(?P<short>today|tomorrow|yesterday|day\s+\d{{1,3}}|{WEEKDAY}))'
    r'(?P<sep>\s*[:·—–-]\s*|\s+|$)(?P<rest>.*)$', re.I)
BULLET = re.compile(r'^\s*(?:[•*#>-]+\s*|\d{1,3}[.)]\s+|\[[ xX]?\]\s*)')
CLOCK = r'(?:\d{1,2}(?::\d{2})?\s*[ap]\.?m\.?|\d{1,2}:\d{2}|noon|midnight)'
PREFIX = re.compile(rf'^(?:at\s+)?({CLOCK})(?:\s*[:·—–-]\s*|\s+|$)(.*)$', re.I)
SUFFIX = re.compile(rf'^(.*?)\s+(?:at\s+|@\s*|[–—-]\s*)?({CLOCK})$', re.I)
EXPLICIT = re.compile(r'^(?:paste (?:a |my |this )?plan|(?:my )?(?:meal |weekly )?plan|schedule|add (?:these|to my plan))\s*[:.]?\s*\n', re.I)
SECTION = re.compile(r'\b(?:ingredients|directions|instructions|method|steps)\s*[:.]', re.I)


def header(text):
    match = HEADER.match(text)
    if match and match['short'] and match['rest'] and not match['sep'].strip():
        # “Sunday roast” and “Monday morning coffee” can be the dish name.
        if not PREFIX.match(match['rest']) and not re.match(r'[^:]{1,80}:\s+', match['rest']):
            return None
    return match


def resolve_day(match, start):
    try:
        if match['date']:
            result = date.fromisoformat(match['date'])
        elif match['month']:
            year = int(match['year'] or start.year)
            result = date(year, MONTH[match['month'].casefold()], int(match['day']))
            if not match['year'] and (start-result).days > 180:
                result = result.replace(year=year+1)
        else:
            name = match['short'].casefold()
            if name in WEEK:
                delta = (WEEK[name] - start.weekday()) % 7
            elif name.startswith('day '):
                delta = int(name.split()[1])-1
                if delta < 0:
                    raise ValueError()
            else:
                delta = {'today':0,'tomorrow':1,'yesterday':-1}[name]
            result = start + timedelta(days=delta)
        if 2 <= result.year <= 9998:
            return result
    except (ValueError, KeyError, OverflowError):
        pass
    raise ValueError('Check the dates in your plan. Use a weekday or a date like 2027-01-15.')


def plan_text(message, origin, recipes=()):
    """Return None unless the pasted message looks like a schedule.

    Plain notes are allowed in the explicit Paste a plan flow. In ordinary
    chat require time/day signals, so a pasted recipe keeps its own path.
    """
    # Share adds an optional, clearly separated appendix. It contains recipes,
    # never extra calendar rows. A duplicate title needs manual review.
    schedule, marker, appendix = message.replace('\r\n','\n').replace('\n— Recipes from RB —\n', '\n— Recipes from Arby —\n', 1).partition('\n— Recipes from Arby —\n')
    message = schedule.rstrip()
    explicit = EXPLICIT.match(message)
    text = message[explicit.end():] if explicit else message
    if not explicit and ('\n' not in text or SECTION.search(text) or text.startswith(('[','{'))):
        return None
    lines = [BULLET.sub('', s.strip()).strip() for s in text.splitlines() if s.strip()]
    lines = [line for line in lines if line]
    if not explicit:
        if not lines:
            return None
        days = [i for i, line in enumerate(lines) if header(line)]
        timed = sum(bool(PREFIX.match(line) or SUFFIX.match(line)) for line in lines)
        if not ((days and days[0]==0 and (len(days)>1 or timed or not header(lines[0])['rest']))
                or (timed>=2 and timed>=len(lines)-1)):
            return None
    from app.core.capture import when, read_recipe
    attached = {}
    if marker:
        for block in re.split(r'\n\s*\n',appendix.strip()):
            name, _, body=block.partition('\n')
            if not name or not re.search(r'^(?:Ingredients|Steps)$',body,re.M):
                continue
            # Use the exact first line as a title, even for names such as “2 eggs”.
            recipe = read_recipe('Title: ' + name + '\n'+body)
            recipe.update(name=name,original_text=block)
            recipe.pop('id',None)
            token = name.casefold()
            if token in attached and attached[token] != recipe:
                raise ValueError('Two recipes have the same name. Give each version a different name before pasting.')
            attached[token] = recipe
    by_name = {}
    for recipe in recipes:
        title = recipe.get('name','').casefold()
        by_name[title] = recipe if title not in by_name else None
    current = origin
    entries = []
    for raw in lines:
        match = header(raw)
        if match:
            # Named weekdays progress through the week in reading order.
            # Exact dates, “tomorrow” and numbered days keep their own anchor.
            named = (match['short'] or '').casefold() in WEEK
            current = resolve_day(match, current if named else origin)
            raw = match['rest'].strip()
        for line in re.split(r'\s*;\s*', raw):
            if not line.strip():
                continue
            name = line.strip()
            label = clock = ''
            for _ in range(2):
                prefix = PREFIX.match(name)
                suffix = SUFFIX.match(name)
                if not clock and (prefix or suffix):
                    stamp, name = prefix.groups() if prefix else suffix.groups()[::-1]
                    _, clock = when(stamp, current)
                    name = name.strip()
                elif not label and (pair := re.match(r'^(.{1,80}?)\s*(?:·|:\s+)\s*(.+)$', name)):
                    label, name = (s.strip() for s in pair.groups())
                else:
                    break
            if not name or len(name)>200:
                raise ValueError('Give each line a name of up to 200 characters. Put each item on a new line.')
            recipe = by_name.get(name.casefold())
            dish = {**recipe, 'recipe_id':recipe['id']} if recipe and recipe.get('id') else {'name':name,'source':'user'}
            if name.casefold() in attached:
                dish = dict(attached[name.casefold()])
            dish.update(label=label, time=clock)
            entries.append({'tool':'add_meal','summary':name,'payload':{'date':current.isoformat(),'meal_data':dish}})
    if not 1 <= len(entries) <= 200:
        raise ValueError('Paste between 1 and 200 entries at a time. Use a separate line for each one.')
    return entries
