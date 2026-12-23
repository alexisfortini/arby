"""Keep short Ask suggestions in a private account and kitchen index."""
import os
import re
import time
from collections import Counter

from app.core.model_context import kitchen_scope, saved_sources
from app.core.storage import delete_file, read_json, write_json


# Only these labels can be recorded. Keep the first few useful on a fresh account.
_IDEAS = (
    ('timer', 'Dinner in 20', 'Give me three dinner ideas I can make in 20 minutes.', r'20[- ]?min(?:ute)?s?|quick dinner'),
    ('refrigerator', 'Use leftovers', 'What can I make with these leftovers? ', r'leftovers?|use up|fridge'),
    ('cooking-pot', 'One pot', 'Suggest three dinners I can make in one pot.', r'one[- ](?:pot|pan)|skillet'),
    ('utensils', 'Surprise me', 'Surprise me with a recipe I can make today.', r'surprise me'),
    ('book-heart', 'My recipes', 'What can I make from my saved recipes?', r'my recipes|saved recipes|cookbook|recipe library'),
    ('timer', '15 minutes', 'What can I make in 15 minutes?', r'15[- ]?min(?:ute)?s?|quick meals?'),
    ('egg', 'Breakfast', 'What can I make for breakfast?', r'breakfasts?|brunch|pancakes?|oatmeal'),
    ('sandwich', 'Quick lunch', 'What can I make for lunch in 20 minutes?', r'lunch|sandwich(?:es)?'),
    ('soup', 'Dinner ideas', 'What should I make for dinner tonight?', r'dinner|supper|tonight'),
    ('utensils', 'Dinner for 2', 'Suggest a dinner for two.', r'dinner for (?:two|2)'),
    ('leaf', 'Meatless', 'Suggest a vegetarian dinner.', r'vegetarian|meatless|plant[- ]based'),
    ('cookie', 'Snack ideas', 'Suggest a quick snack to share.', r'snacks?'),
    ('cake-slice', 'Dessert', 'What can I make for dessert?', r'desserts?|cookies?|cake|brownies?'),
    ('calendar-days', 'Plan dinners', 'Plan three dinners starting today.', r'dinners|meal plans?|meal prep|plan (?:my )?week'),
    ('calendar-range', 'Plan lunches', 'Plan five lunches starting tomorrow.', r'lunches|plan (?:my )?lunch'),
    ('glass-water', 'Cool drink', 'Suggest a refreshing drink for one.', r'drinks?|lemonade|juice'),
    ('coffee', 'Coffee break', 'Suggest an iced coffee drink for one.', r'coffee|lattes?|espresso|cold brew'),
    ('milk', 'Smoothie', 'Suggest a fruit smoothie for breakfast.', r'smoothies?|protein shake'),
    ('citrus', 'Mocktail', 'Suggest a citrus mocktail for two.', r'mocktails?'),
    ('utensils', 'Pasta night', 'What pasta recipes can I make tonight?', r'pasta|spaghetti|linguine|rigatoni'),
    ('salad', 'Fresh salad', 'What could I make for a crunchy salad?', r'salads?'),
    ('soup', 'Cozy soup', 'What soups can I make?', r'soups?|stews?'),
)
QUICK_PROMPTS = tuple((icon, label, prompt) for icon, label, prompt, _ in _IDEAS)
_TOPICS = {label: re.compile(r'\b(?:' + pattern + r')\b', re.I) for _, label, _, pattern in _IDEAS}
_NEGATIVE = re.compile(r"\b(?:avoid|no|never|without|dislike|hate|allergic|don['’]t|can['’]t)\b", re.I)
_LIMIT = 24
_WINDOW = 30 * 86400
_IDEA_WINDOW = 7 * 86400
_IDEA_LIMIT = 4


def clean_ideas(values):
    """Treat model suggestions as short, plain text prompts."""
    if not isinstance(values, list):
        return []
    result = []
    seen = set()
    for value in values[:12]:
        if not isinstance(value, str):
            continue
        label = ' '.join(value.split()).strip()
        if not 4 <= len(label) <= 34 or not re.fullmatch(r"[\w][\w\s&?,'’.\-–]*", label):
            continue
        key = label.casefold()
        if key in seen:
            continue
        seen.add(key)
        result.append(label)
        if len(result) == _IDEA_LIMIT:
            break
    return result


def topic_labels(text, *, note=False):
    # Don't translate negatives, exclusions, or a pasted recipe into preferences.
    if not isinstance(text, str):
        return []
    if not note and (len(text) > 500 or '://' in text or text.count('\n') >= 2):
        return []
    clauses = [part for part in re.split(r'[.!?;\n]|\bbut\b', text[:20000]) if not _NEGATIVE.search(part)]
    return [label for label, pattern in _TOPICS.items() if any(pattern.search(part) for part in clauses)]


def _path(agent):
    # Never write an individual's activity into a shared kitchen document.
    return os.path.join(agent.personal_state_dir, 'quick_topics_' + kitchen_scope(agent) + '.json')


def _recent(agent):
    try:
        rows = read_json(_path(agent), [])
    except ValueError:
        # A malformed derived file is safe to rebuild from new messages.
        return []
    except Exception:
        # A temporary storage failure must not interrupt Ask or overwrite history.
        return None
    if not isinstance(rows, list):
        return []
    now = time.time()
    return [row for row in rows[:_LIMIT] if isinstance(row, dict)
            and isinstance(row.get('thread'), str) and isinstance(row.get('at'), int)
            and now - _WINDOW < row['at'] <= now and isinstance(row.get('topics'), list)
            and len(row['topics']) <= len(_TOPICS)
            and all(isinstance(t, str) and t in _TOPICS for t in row['topics'])]


def should_request_ideas(agent, prefs, sources, thread):
    """Ask for one small batch alongside an existing reply per conversation."""
    if not sources['history'] or not saved_sources(agent, prefs, builtin=True)['history']:
        return False
    recent = _recent(agent)
    return recent is not None and not any(
        row['thread'] == thread and row.get('ideas') for row in recent
    )


def remember_topics(agent, thread, message, selection, ideas=None):
    """Called once inside the existing successful turn commit, never on page load."""
    if selection.get('history', selection.get('use_history', True)) is not True:
        return
    topics = topic_labels(message)
    ideas = clean_ideas(ideas)
    if not topics and not ideas:
        return
    try:
        if not saved_sources(agent, read_json(agent.pref_file, {}), builtin=True)['history']:
            return
        recent = _recent(agent)
        if recent is not None:
            row = {'thread': thread, 'at': int(time.time()), 'topics': topics}
            if ideas:
                row['ideas'] = ideas
            write_json(_path(agent), [row, *recent[:_LIMIT - 1]])
    except Exception:
        # This derived ranking is optional. Never retry or lose a paid response for it.
        return


def clear_topics(agent):
    delete_file(_path(agent))


def forget_topics(agent, thread):
    # Always purge stale entries during deletion, even for old or unparseable files.
    kept = [row for row in _recent(agent) or [] if row['thread'] != thread]
    if kept:
        write_json(_path(agent), kept)
    else:
        clear_topics(agent)


def ranked_prompts(agent, prefs, *, include_ideas=False):
    """A fixed menu ordered by recurring topics, recency and saved tastes."""
    enabled = saved_sources(agent, prefs, builtin=True)
    scores = Counter()
    if enabled['preferences']:
        for label in topic_labels(prefs.get('long_term_preferences', ''), note=True):
            scores[label] += 2
    recent = (_recent(agent) or []) if enabled['history'] else []
    if recent:
        for pos, row in enumerate(recent):
            for label in row['topics']:
                scores[label] += 1 + 1 / (1 + pos)
    # Prefer a specific request to a generic meal mentioned in the same sentence.
    for generic in ('Dinner ideas', 'Breakfast', 'Quick lunch', 'Cool drink'):
        if generic in scores:
            scores[generic] *= .85
    ranked = sorted(QUICK_PROMPTS, key=lambda idea: scores[idea[1]], reverse=True)
    if include_ideas:
        cutoff = time.time() - _IDEA_WINDOW
        ideas = dict.fromkeys(idea for row in recent if row['at'] > cutoff
                              for idea in clean_ideas(row.get('ideas')))
        return ranked, len(scores), list(ideas)[:12]
    return ranked, len(scores)
