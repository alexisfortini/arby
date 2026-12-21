"""Interpret the time and finite repeat part of a dictated plan. Always preview the result."""
from datetime import timedelta
import re

from app.core.inspiration import NUMBER_WORDS

DAYS = ('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday')
DAY = '(?:' + '|'.join(DAYS) + ')'
HOUR = '(?:' + '|'.join(NUMBER_WORDS[1:]) + r'|\d{1,2})'
MINUTES = {'oh five': 5, 'ten': 10, 'fifteen': 15, 'twenty': 20, 'twenty five': 25,
           'thirty': 30, 'thirty five': 35, 'forty': 40, 'forty five': 45, 'fifty': 50, 'fifty five': 55}
MINUTE = '|'.join(sorted(MINUTES, key=len, reverse=True)).replace(' ', '[ -]')
PERIOD = r'(?:morning|afternoon|evening|night)'
PERIOD_HINT = re.compile(rf'\b(?:every|each|this|tomorrow|today|yesterday|weekday|{DAY}) (?:weekday )?({PERIOD})\b', re.I)
SPOKEN = re.compile(
    rf'\bat\s+(?:(?P<relative>half past|(?:a )?quarter (?:past|to))\s+)?'
    rf"(?P<hour>{HOUR})(?:[: ](?P<minutes>{MINUTE}|\d{{2}})| o['’]?clock)?"
    rf'(?:\s*(?P<half>[ap]\.?m\.?)|(?: in the | at )(?P<period>{PERIOD}))?'
    rf'(?=$|[,.!?;\n]|\s+(?:for|from|and|on|every|daily|tomorrow|tonight|today|yesterday|this|next|{DAY}|starting|each|please|weekly|to|instead|in)\b)', re.I)
REPEAT = re.compile(
    rf'\b(?:(?:each|every) (?P<when>(?:weekday )?{PERIOD}|{DAY}(?:(?:,\s*(?:and )?| and ){DAY})*|weekdays?|weekends?|day|week)'
    rf'|(?:on )?(?P<plural>weekdays|weekends|{DAY}s)|(?P<simple>daily|weekly|repeat))\b', re.I)
DURATION = re.compile(
    r'\b(?:for (?:the next )?|over (?:the )?(?:next )?)?(?P<count>\d{1,3}|a|' + '|'.join(NUMBER_WORDS)
    + r')\s+(?P<unit>times?|days?|weeks?)\b', re.I)


def _integer(token):
    word = token.casefold()
    return int(word) if word.isdecimal() else 1 if word == 'a' else NUMBER_WORDS.index(word)


def normalize_at(text):
    """Only expand a clock after 'at'. Leave measurements, titles and recipe text alone."""
    def expand(match):
        hour = _integer(match['hour'])
        minutes = (match['minutes'] or '00').casefold().replace('-', ' ')
        minute = int(minutes) if minutes.isdecimal() else MINUTES[minutes]
        relative = (match['relative'] or '').casefold()
        period = match['period']
        meridian = (match['half'] or '')[:1].lower()
        if not meridian and not period:
            hint = PERIOD_HINT.search(match.string)
            period = hint[1] if hint else 'evening' if re.search(r'\btonight\b', match.string, re.I) else None
        if not meridian and period and 1 <= hour <= 12:
            meridian = 'a' if period.casefold() == 'morning' else 'p'
        if (meridian and not 1 <= hour <= 12) or hour > 23 or minute > 59:
            raise ValueError('Use a time such as 3 pm or 15:30.')
        if meridian:
            hour = hour % 12 + (12 if meridian == 'p' else 0)
        if relative.endswith('to'):
            hour = (hour-1) % 24
            minute = 45
        elif relative:
            minute = 30 if relative.startswith('half') else 15
        return f'at {hour:02d}:{minute:02d}'
    return SPOKEN.sub(expand, text)


def repeat_request(phrase):
    """Separate the repeat from the dish, leaving its day and clock for the normal parser."""
    repeat = REPEAT.search(phrase)
    if not repeat:
        return phrase, None
    value = (repeat['when'] or repeat['plural'] or repeat['simple']).casefold()
    if value.startswith('weekday'):
        days = {0, 1, 2, 3, 4}
    elif value.startswith('weekend'):
        days = {5, 6}
    else:
        days = {index for index, name in enumerate(DAYS) if name in value}
    weekly = value in ('week', 'weekly')
    phrase = phrase[:repeat.start()] + ' ' + phrase[repeat.end():]
    duration = DURATION.search(phrase)
    if duration:
        phrase = phrase[:duration.start()] + ' ' + phrase[duration.end():]
        count = _integer(duration['count'])
        unit = duration['unit'].casefold()
        if not 1 <= count <= 200:
            raise ValueError('Choose a repeat from 1 to 200, or use Plan to customize a longer one.')
        if unit.startswith('week'):
            count = count if weekly else count * (len(days) or 7)
        elif unit.startswith('day') and weekly:
            count = (count + 6) // 7
    else:
        count = 4 if weekly or len(days) == 1 else len(days) or 7
    if count > 200:
        raise ValueError('Choose up to 200 entries per draft or use Plan for a longer repeat.')
    return phrase, (count, days, weekly)


def occurrences(start, repeat):
    if repeat is None:
        return [start]
    count, days, weekly = repeat
    result = []
    cursor = start
    try:
        while len(result) < count:
            if cursor.year > 9998:
                raise ValueError('Choose an earlier start date or a shorter repeat.')
            if not days or cursor.weekday() in days:
                result.append(cursor)
            cursor += timedelta(days=7 if weekly else 1)
    except OverflowError:
        raise ValueError('Choose an earlier start date or a shorter repeat.')
    return result
