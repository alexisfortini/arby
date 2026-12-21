"""Short, read-only answers about the sources the cook selected."""
from collections import Counter
from datetime import timedelta
import re
from urllib.parse import quote

from app.core.calendar_manager import CalendarManager


def _phrase(message):
    value = message.casefold().strip(' \n.!?').replace('’', "'")
    return re.sub(r'^(?:(?:can|could|would) you (?:please )?|please )', '', value)


def shopping_question(message):
    text = _phrase(message)
    return bool(re.fullmatch(
        r"(?:(?:show|list|check|open|read|what(?:'s| is)(?: left)?(?: in| on)?|what do (?:i|we) have (?:in|on))(?: me)? (?:my |our |the )?(?:groceries|grocery list|shopping list)"
        r"|what (?:groceries )?(?:do (?:i|we) (?:still )?need|should (?:i|we) buy)(?: to (?:buy|get|pick up|shop for))?(?: (?:at|from) the store)?)"
        r"(?: (?:for )?(?:today|this week|this month|the next (?:3|three|7|seven|14) days))?", text)
        and re.search(r'grocer|shopping|buy|store|pick up|shop for',text))


def shopping_window(message):
    query = _phrase(message)
    if query.endswith('today'):
        return 0
    if query.endswith(('3 days','three days')):
        return 2
    if query.endswith(('this week','7 days','seven days')):
        return 6
    if query.endswith('this month'):
        return 29
    return 13


def _plain(text):
    # User-supplied names must stay plain, even inside Markdown lists.
    return re.sub(r'[*\x60\[\]|\r\n]', ' ', str(text)).strip()


def _clock(value):
    if not value or not re.fullmatch(r'\d\d:\d\d',value):
        return ''
    hour, minute = value.split(':')
    return f"{int(hour)%12 or 12}:{minute} {'AM' if int(hour)<12 else 'PM'}"


def _calendar(text, context, today, when):
    time_or_food = re.search(r'\b(?:breakfast|brunch|lunch|dinner|supper|snack|tea|coffee|drink)s?\b',text)
    specific = time_or_food or re.search(r'\b(?:planned|planning|on (?:the |my |our )?menu|eating|cooking|scheduled|plans?|calendar|schedule|up next)\b',text)
    if time_or_food and not re.search(r"\b(?:when|time|planned|scheduled|my|our|on|is|are|had|eat|have|doing|for|today|yesterday|tonight|tomorrow)\b|'s",text):
        return None
    if not specific and not re.fullmatch(r"what(?:'s| is) next",text):
        return None
    if not re.match(r"^(?:what(?:'s| are| time| do| is| have| am| did)? |when |show |list |check |read |open |do (?:i|we) have |is there |am i |are we )", text):
        return None
    if re.search(r'\b(?:suggest|should|could|can|make|ideas?|create|new|instead|recommend|plan for me|good|easy|fast|best|healthy|quick|simple|random|nice|vegan|vegetarian)\b',text):
        return None
    if 'calendar' not in context:
        return 'Open [Plan](/calendar) or enable Plan & shopping list for this chat.'
    day, _ = when(text,today)
    week = re.search(r'\b(?:week|next (?:seven|7) days)\b', text)
    next_up = bool(re.search(r'\b(?:up next|next$|next (?:meal|drink|snack|breakfast|lunch|dinner))\b',text))
    days = 7 if week else 14 if next_up else 1
    if day.year<2 or day.year>9998:
        raise ValueError('Choose a date between years 2 and 9998.')
    if 'next week' in text:
        day = day + timedelta(days=7-day.weekday())
    title = 'your next entry' if next_up else 'the week' if week else day.strftime('%A, %b ')+str(day.day)
    target = f'[Plan](/calendar?date={day.isoformat()})'
    lines = []
    for offset in range(days):
        current = day+timedelta(days=offset)
        meals = context['calendar'].get(current.isoformat(),{})
        for key, meal in CalendarManager.ordered(meals):
            label = CalendarManager.label_for(key,meal)
            if next_up and meal.get('completed'):
                continue
            if time_or_food:
                term = time_or_food[0].rstrip('s')
                match = ' '.join(str(value or '') for value in (label,meal.get('name'),meal.get('category'))).casefold()
                if term not in match and (term!='supper' or 'dinner' not in match):
                    continue
            parts = [current.strftime('%a') if days>1 else '', _clock(meal.get('time')),
                     _plain(label or ''), _plain(meal.get('name') or ''),'Done' if meal.get('completed') else '']
            lines.append('- '+ ' · '.join(s for s in parts if s))
            if next_up:
                return 'First unfinished item on '+target+'\n\n'+lines[0]
    if not lines:
        # With no matching meal, the casual “what's for dinner?” can lead
        # straight to an idea. Explicit lookups and past dates stay read-only.
        if re.fullmatch(r"what(?:'s| is) for (?:breakfast|brunch|lunch|dinner)(?: today| tonight| tomorrow)?",text):
            return None
        description = time_or_food[0]+' ' if time_or_food else 'anything '
        return f'I don’t see {description}on {target} for {title}. Ask for an idea or add your own.'
    return f'On {target} for {title}\n\n'+'\n'.join(lines[:30])+('\n\nOpen the plan for more.' if len(lines)>30 else '')


def answer(message, context, today, when):
    text = _phrase(message)
    if '\n' in text or len(text)>370:
        return None
    if shopping_question(text):
        if 'shopping' not in context and 'grocery_extras' not in context:
            return 'Open [Shopping](/plan/grocery) or enable Plan & shopping list in this chat.'
        rows = context.get('shopping',context.get('grocery_extras',[]))
        items = Counter(_plain(row.get('name','')) for row in rows if not row.get('checked') and row.get('name'))
        days = shopping_window(text)+1
        period = 'today' if days==1 else f'the next {days} days'
        if not items:
            return f'Nothing is unchecked for {period} in [Shopping](/plan/grocery).'
        lines = [f'- {name}'+(f' × {n}' if n>1 else '') for name,n in items.items()]
        return f'On [Shopping](/plan/grocery) for {period}, including extras\n\n'+'\n'.join(lines[:30])+('\n\nOpen Shopping for more.' if len(lines)>30 else '')
    if re.fullmatch(r"(?:show|list|check|open|read|what(?:'s| is)(?: in| on)?|what do (?:i|we) have in)(?: me)? (?:my |our |the )?pantry",text):
        if 'pantry' not in context:
            return 'Open [Pantry](/pantry) or enable it for this chat.'
        lines=[]
        for item in context['pantry']:
            if not item.get('quantity',1) or not item.get('item'):
                continue
            amount = item.get('quantity',1)
            qty = f'{amount:g}' if isinstance(amount,(int,float)) else ''
            unit = _plain(item.get('unit') or '')
            amount = ' '.join(part for part in (qty,unit if unit!='ct' else '') if part)
            lines.append('- '+_plain(item['item'])+(' · '+amount if amount else ''))
        if not lines:
            return 'Your pantry is empty. Tell me a couple of ingredients or ask for a surprise.'
        return 'In your [Pantry](/pantry)\n\n'+'\n'.join(lines[:30])+('\n\nSee Pantry for more.' if len(lines)>30 else '')
    lookup = re.fullmatch(r'(?:show|list|open|find|search)(?: me)? (?:my |our |the )?(?:saved )?(?:recipes?|cookbook)(?: (?:for|with|using|called|named|containing) (.+))?', text)
    if lookup:
        if 'recipes' not in context:
            return 'Open [Recipes](/library) or enable Recipes for this chat.'
        term = lookup[1] or ''
        lines = ['- ['+(_plain(r['name']) or 'Recipe')+'](/library/view/'+quote(r['id'],safe='')+')'
                 for r in context['recipes'] if r.get('id') and r.get('name') and
                 term in ' '.join([r['name'],*(r.get('ingredients') or []),*(r.get('tags') or [])]).casefold()]
        if lines:
            return 'In [Recipes](/library)\n\n'+'\n'.join(lines[:10])+('\n\nOpen Recipes for more.' if len(lines)>10 else '')
        return 'No matches in the selected [Recipes](/library). Try another name or paste one here.'
    return _calendar(text,context,today,when)
