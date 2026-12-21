"""Reviewable, no-provider commands for entries already in a saved kitchen."""
from copy import deepcopy
from dataclasses import dataclass
from datetime import date, timedelta
import re

from app.core.calendar_manager import CalendarManager
from app.core.draft_changes import CLOCK, ORDINALS, replacement_dish
from app.core.spoken_schedule import DAY as WEEKDAY

PERIOD = rf"(?:day after tomorrow|today|tomorrow|yesterday|tonight|(?:last |next |this )?{WEEKDAY}|(?:this|next|last) week|\d{{4}}-\d\d-\d\d)"
DATE_RE = re.compile(rf"\b{PERIOD}(?:'s)?\b")
TIME_RE = re.compile(rf"\b{CLOCK}(?!\w)")
DISAMBIGUATE = ('I need one matching entry. Try a name and date, like “Move Friday’s iced tea to Monday at noon”, '
                'or choose it in [Plan](/calendar).')
DAY_NAMES = ('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday')
MASS = ('all', 'entire', 'whole', 'everything', 'every', 'both')
LABELS = {'breakfasts':'breakfast', 'lunches':'lunch', 'dinners':'dinner', 'snacks':'snack', 'drinks':'drink'}
COMMAND = re.compile(r'^(move|reschedule|shift|copy|repeat|duplicate|delete|remove|swap|switch|replace|change|mark)\s+(.+)$', re.I)


@dataclass
class Entry:
    day: date
    key: str
    item: dict

    @property
    def name(self):
        return self.item.get('name') or 'Entry'

    @property
    def label(self):
        return CalendarManager.label_for(self.key, self.item) or ''

    @property
    def identity(self):
        return {'date': self.day.isoformat(), 'meal_type': self.key}


def _period(text, today, when):
    match = DATE_RE.search(text)
    if not match:
        return None, 0
    phrase = match[0].removesuffix("'s")
    if phrase.endswith(' week'):
        offset = {'last':-7, 'this':0, 'next':7}[phrase.split()[0]]
        return today + timedelta(days=offset - today.weekday()), 7
    weekday = phrase.split()[-1]
    if weekday in DAY_NAMES and ' ' in phrase:
        offset = {'last':-7, 'this':0, 'next':7}[phrase.split()[0]]
        return today + timedelta(days=offset + DAY_NAMES.index(weekday) - today.weekday()), 1
    return when(phrase, today)[0], 1


def _tidy(text):
    return ' '.join(text.casefold().replace('’', "'").strip(' ,.!?').split())


def _relative_ids(prior):
    if prior.get('status') != 'applied':
        return set()
    ids = set()
    for action in prior.get('actions', []):
        data = action['payload']
        if action['tool'] in ('move_meal', 'add_meal', 'copy_meal', 'set_meal', 'mark_cooked') and data.get('saved_key'):
            ids.add((data.get('saved_date') or data.get('date'), data['saved_key']))
    return ids


def _matches(query, calendar, prior, today, when):
    """Return candidate entries and the anchor for retaining day offsets."""
    text = _tidy(query)
    # The calendar handoff quotes a title so a dish like “Sunday roast” or
    # “Tomorrow's tea” never gets confused with the date being modified.
    quoted = re.search(r'“([^”]+)”|"([^"]+)"', text)
    literal = (quoted[1] or quoted[2]) if quoted else None
    if literal:
        text = text[:quoted.start()] + 'quoted-dish' + text[quoted.end():]
    anchor, span = _period(text, today, when)
    clock_match = TIME_RE.search(text)
    clock = when(clock_match[0], today)[1] if clock_match else ''
    if len(DATE_RE.findall(text)) > 1 or len(TIME_RE.findall(text)) > 1:
        return [], anchor, span, False
    text = re.sub(rf"\b(?:(?:from|on|for|in|during|of) )?{PERIOD}(?:'s)?\b", ' ', text)
    text = re.sub(rf'\b(?:at )?{CLOCK}(?!\w)', ' ', text)
    text = re.sub(r'\b(?:from|in|on|to) (?:my |the |our )?(?:plan|calendar|schedule)\b', ' ', text)
    text = ' '.join(text.strip(' ,').split())
    multi = bool(text.split() and text.split()[0] in MASS)
    text = re.sub(r'^(?:(?:all|entire|whole|both|every|of|my|the|our|saved) +)+', '', text)
    order = None
    if text.split() and text.split()[0] in (*ORDINALS[1:], 'last'):
        ordinal = text.split()[0]
        order = -1 if ordinal == 'last' else ORDINALS.index(ordinal) - 1
        text = text[len(ordinal):].strip()
    relative = text in ('it', 'that', 'this', 'this one', 'that one', 'them', 'these', 'those', 'those entries')
    if text in ('them', 'these', 'those', 'those entries'):
        multi = True
    if literal and text != 'quoted-dish':
        return [], anchor, span, False
    if text in LABELS:
        multi, text = True, LABELS[text]
    if text in ('plan', 'calendar', 'schedule', 'menu', 'everything', 'entries', 'meals', 'all', 'whole day', 'day'):
        multi, text = True, ''
    if text in ('one', 'entry', 'meal') and order is not None:
        text = ''
    if not relative and not anchor and not text:
        # Never turn an incomplete phrase into a proposal for an entire kitchen.
        return [], anchor, span, False
    if span == 7 or (anchor and not text and not clock):
        multi = True
    keys = _relative_ids(prior) if relative else set()
    entries = []
    exact = []
    for day in sorted(calendar):
        day_date = date.fromisoformat(day)
        if anchor and not 0 <= (day_date - anchor).days < span:
            continue
        for key, item in CalendarManager.ordered(calendar[day]):
            if clock and item.get('time') != clock:
                continue
            entry = Entry(day_date, key, item)
            if literal:
                if _tidy(entry.name) != literal:
                    continue
            elif relative:
                if (day, key) not in keys:
                    continue
            elif text:
                name, label = _tidy(entry.name), _tidy(entry.label)
                category = _tidy(item.get('category') or '')
                if text == name:
                    exact.append(entry)
                elif text not in (label, category) and not re.search(r'(?<!\w)' + re.escape(text) + r'(?!\w)', name):
                    continue
            entries.append(entry)
    if exact and not multi:
        entries = exact
    if order is not None:
        # An ordinal needs a date or an unambiguous group.
        if not (anchor or relative) and len({e.day for e in entries}) > 1:
            return [], anchor, span, False
        entries = [entries[order]] if entries and order < len(entries) else []
    return entries, anchor, span, multi


def copy_for_plan(item, label, clock=None):
    recipe = {k: deepcopy(v) for k, v in item.items() if k not in
              ('position', 'checked_ingredients', 'checked_steps', 'completed', 'completed_at', 'progress')}
    recipe['label'] = label or ''
    recipe['time'] = (item.get('time') or '') if clock is None else clock
    return recipe


def _target(text):
    """Prefer an explicit destination over a source introduced by 'on' or 'at'."""
    explicit = re.fullmatch(r'(.+?)\s+to\s+(.+)', text, re.I)
    if explicit:
        return explicit.groups()
    suffix = re.fullmatch(rf'(.+?)\s+(?:(?:for|on|at|starting) )?((?:{PERIOD})(?: at {CLOCK})?|{CLOCK})', text, re.I)
    if suffix and suffix[1].split()[-1].casefold() not in ('from', 'of'):
        return suffix.groups()
    return text, ''


def saved_plan_command(message, context, prior, today, when):
    if len(message) > 500:
        return
    phrase = re.sub(r'^(?:(?:please|actually|can you|could you|would you)[ ,]+)+', '', message, flags=re.I)
    phrase = re.sub(r'\s+please[.!?]*$', '', phrase.strip(' .!?'), flags=re.I)
    command = COMMAND.fullmatch(phrase)
    if not command:
        return

    def reply(text, actions=None):
        return {'reply': text, 'actions': actions or []}

    def action(tool, summary, **payload):
        return {'tool': tool, 'summary': summary, 'payload': payload}

    if 'calendar' not in context:
        return reply('Include your plan in this chat or open [Plan](/calendar) to choose a saved entry.')
    calendar = context['calendar']
    verb = command[1].casefold()
    query = command[2]
    target = ''
    complete = None
    if verb in ('swap', 'switch'):
        pair = re.fullmatch(r'(.+?)\s+(?:with|and)\s+(.+)', query, re.I)
        if not pair:
            return reply('Which two entries? Try “Swap today’s lunch with tomorrow’s dinner”.')
        left, right = [_matches(side, calendar, prior, today, when)[0] for side in pair.groups()]
        if len(left) == len(right) == 1 and left[0].identity != right[0].identity:
            first, second = left[0], right[0]
            return reply('Swap these two dishes? The times and labels stay in place.', [
                action('swap_meals', f'{first.name} ↔ {second.name}', date1=first.day.isoformat(), meal1=first.key,
                       date2=second.day.isoformat(), meal2=second.key)])
        return reply('I need two distinct entries. Add the day, time or name for each, or swap them in [Plan](/calendar).')
    if verb == 'mark':
        status = re.fullmatch(r'(.+?)\s+(?:as )?(done|cooked|complete|completed|not done|uncooked|incomplete|undone|unfinished)', query, re.I)
        if not status:
            return reply('Try “Mark today’s lunch as done” or open [Plan](/calendar) to check off an item.')
        query, value = status.groups()
        complete = value.casefold() in ('done', 'cooked', 'complete', 'completed')
    elif verb in ('replace', 'change'):
        parts = re.fullmatch(r'((?:the )?(?:[a-z]+ )?(?:“[^”]+”|"[^"]+") on \d{4}-\d\d-\d\d(?: at \d\d:\d\d)?) to (.+)', query, re.I)
        if not parts:
            parts = re.fullmatch(r'(.+?)\s+(?:with|to|for)\s+(.+)', query, re.I)
        if not parts:
            return reply('Try “Replace Friday’s dinner with tacos” or choose an entry in [Plan](/calendar).')
        query, target = parts.groups()
        if re.fullmatch(rf'(?:{PERIOD}(?: at {CLOCK})?|(?:at )?{CLOCK})', target, re.I):
            verb = 'move'
        elif len(target) > 200 or re.fullmatch(r'\d+ (?:servings|people)', target, re.I):
            return reply('Select the entry in [Plan](/calendar) to edit its portions or details.')
    elif verb in ('move', 'shift', 'reschedule', 'copy', 'repeat', 'duplicate'):
        if re.fullmatch(r'(?:this|last) week(?:[’\']s (?:menu|plan|meals|dinners|lunches))?', query, re.I) and verb == 'repeat':
            target = 'next week' if query.casefold().startswith('this') else 'this week'
        else:
            query, target = _target(query)
    entries, anchor, span, multi = _matches(query, calendar, prior, today, when)
    if not entries:
        return reply('I couldn’t find that saved entry. Check the day and name in [Plan](/calendar), or try “Move today’s lunch to Friday”.')
    if len(entries) > 200:
        return reply('Choose a shorter date range, or select the entries in [Plan](/calendar).')
    if len(entries) > 1 and not multi:
        return reply(DISAMBIGUATE)

    actions = []
    if verb in ('delete', 'remove'):
        for entry in entries:
            actions.append(action('remove_meal', 'Remove ' + entry.name, **entry.identity))
        return reply('Check what to remove from your plan. Your saved recipes stay in Recipes.', actions)
    if verb == 'mark':
        for entry in entries:
            if bool(entry.item.get('completed')) != complete:
                actions.append(action('mark_cooked', entry.name, completed=complete, **entry.identity))
        return reply(('Log these as done?' if complete else 'Mark these as unfinished? This keeps your cooking history.')
                     if actions else 'Those entries already match.', actions)
    if verb in ('replace', 'change'):
        for entry in entries:
            dish = replacement_dish(target, context, entry.item.get('servings'), allow_similar=verb == 'replace')
            dish['label'] = entry.label
            for field in ('time', 'position'):
                if field in entry.item:
                    dish[field] = entry.item[field]
            dish.update(completed=False, checked_steps=[], checked_ingredients=[])
            actions.append(action('set_meal', dish['name'], **entry.identity, meal_data=dish))
        return reply('Review the replacement. Other entries and saved recipes will stay as they are.', actions)
    if not target:
        return reply('Which day or time? Try “Copy today’s plan to Friday” or “Move today’s lunch to noon”.')
    dest = _tidy(target)
    if not re.fullmatch(rf'(?:(?:on |starting )?{PERIOD}(?: (?:at )?{CLOCK})?|(?:at )?{CLOCK})', dest):
        return reply('Choose a day or time, like “tomorrow at noon” or “Friday”.')
    start, dest_span = _period(dest, today, when)
    clock = when(dest, today)[1]
    if dest_span == 7 and span != 7:
        return reply('Which day of the week? Try a weekday like “next Tuesday” or enter a date in [Plan](/calendar).')
    copying = verb in ('copy', 'duplicate', 'repeat')
    first = anchor or entries[0].day
    for entry in entries:
        scheduled = start + (entry.day - first) if start else entry.day
        if copying:
            dish = copy_for_plan(entry.item, entry.label, clock or None)
            actions.append(action('add_meal', entry.name, date=scheduled.isoformat(), meal_data=dish))
        elif entry.day != scheduled or (clock and entry.item.get('time') != clock):
            actions.append(action('move_meal', 'Move ' + entry.name, **entry.identity,
                                  to_date=scheduled.isoformat(), time=clock or entry.item.get('time') or ''))
    if not actions:
        return reply('The matching entries are already at that date and time. See [Plan](/calendar).')
    timing = ' Weeks run Monday through Sunday.' if span == 7 else ''
    return reply(('Keep the copies you want. Your originals stay in place.' if copying else
                  'Move the selected entries? Anything already there will stay.') + timing, actions)
