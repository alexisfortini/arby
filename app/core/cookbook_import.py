"""Split a cookbook or recipe thread into drafts. No uploads, fetching or storage here."""
import json
import re

from app.core.recipe_tools import structured_recipe


MAX_SOURCE = 1_500_000
MAX_DRAFT = 60_000
MAX_RECIPES = 250

_DIVIDER = re.compile(r'^[ \t]*(?:-{3,}|={3,}|\*{3,}|_{3,}|—{2,})[ \t]*$', re.M)
_INGREDIENTS = re.compile(r'^(?:ingredients?|what you need|you(?:’|\')ll need)\s*(?::|$)', re.I)
_STEPS = re.compile(r'^(?:step(?:s|\s*\d+)?|instructions?|directions?|method|how to make it|preparation)\s*(?::|$)', re.I)
_METADATA = re.compile(r'^(?:serves?|servings?|yield|makes|prep(?: time)?|cook(?: time)?|total(?: time)?|time|\d+(?:\.\d+)? servings?)\b', re.I)
_LABEL = re.compile(r'^(?:recipe|dish)\s*(?:#?\d+\s*)?[:.\-–—]\s*', re.I)
_NUMBER = re.compile(r'^(?:(?:\d{1,3}[.)])|(?:#\d{1,3}))\s+')
_INLINE = re.compile(r'\s+(?:ingredients?|what you need)\s*:', re.I)
# Short timestamps or the beginning of a message copied from a group chat.
_SENDER = re.compile(r'^(?:\[[^\]\n]{1,48}\]\s*)?(?:[^\W\d_][\w\'’ .-]{0,28}:\s+)')


def _clean(line):
    return line.strip(' \t#*•_>')


def _title(line, thread):
    """Remove a sender or numbered heading, keeping ordinary titles intact."""
    value = _clean(line)
    if ((thread or value.startswith('[')) and not _LABEL.match(value) and
            not re.match(r'^(?:title|name):', value, re.I) and not _INLINE.search(value[:200])):
        value = _SENDER.sub('', value)
    return _LABEL.sub('', _NUMBER.sub('', value)).strip()


def _record(lines, start, title, stop, thread):
    body = lines[title:stop]
    if not body:
        return None
    if _INGREDIENTS.match(_clean(body[0])) is None:
        body[0] = _title(body[0], thread)
    return '\n'.join(body).strip(), '\n'.join(lines[start:stop]).strip()


def _sections(raw):
    """A repeated ingredient list after a method usually starts a new recipe.

    Preserve subheads such as “For the sauce” and keep every source line, even
    when it looks like a preamble. The user can always choose single mode.
    """
    lines = raw.splitlines()
    thread = sum(bool(_INGREDIENTS.match(_clean(line))) for line in lines)>1
    start = title = 0
    seen_list = seen_steps = False
    for i, line in enumerate(lines):
        s = _clean(line)
        if not s:
            continue
        if _STEPS.match(s):
            seen_steps = True
            continue
        inline = _INLINE.search(s) if len(s) < 4000 else None
        is_list = _INGREDIENTS.match(s) or inline
        if not is_list:
            continue
        candidate = i if inline else i-1
        while candidate >= start:
            fragment = _clean(lines[candidate])
            if fragment and not _METADATA.match(fragment):
                break
            candidate -= 1
        if candidate < start:
            candidate = i
        heading = _clean(lines[candidate])
        if candidate != i and (len(heading) > 200 or _STEPS.match(heading) or
                               heading.endswith(('.', '!', '?')) or heading.lower().startswith('for the ')):
            candidate = i
        labelled = bool(_LABEL.match(heading) or _NUMBER.match(heading) or
                        lines[candidate].lstrip().startswith('#'))
        if seen_list and (seen_steps or labelled) and start < candidate < (i+1 if inline else i):
            draft = _record(lines, start, title, candidate, thread)
            if draft:
                yield draft
            start = title = candidate
        elif not seen_list and (candidate < i or inline):
            title = candidate
        seen_list = True
        seen_steps = bool(inline and re.search(r'\b(?:steps|instructions|method|directions)\s*:', s, re.I))
    draft = _record(lines, start, title, len(lines), thread)
    if draft:
        yield draft


def _objects(value, depth=0):
    """Yield individual recipes. Never interpret imported IDs, files, or app state."""
    if depth > 20:
        return
    if isinstance(value, list):
        for child in value:
            yield from _objects(child, depth + 1)
    elif isinstance(value, dict):
        kinds = value.get('@type', [])
        if not isinstance(kinds, list):
            kinds = [kinds]
        if isinstance(value.get('name'), str) and (any(
                isinstance(kind, str) and kind.rstrip('/').split('/')[-1].lower() == 'recipe'
                for kind in kinds) or 'ingredients' in value or 'recipeIngredient' in value or 'instructions' in value):
            yield value
            return
        for key in ('recipes', 'cookbook', '@graph', 'itemListElement', 'item', 'mainEntity', 'hasPart'):
            if key in value:
                yield from _objects(value[key], depth + 1)


def _json_draft(item):
    # Arby exports store plain text. Preserve fields verbatim, with no markup
    # interpretation. Never copy IDs, revisions, private media paths or ratings.
    if all(isinstance(item.get(k), list) and all(isinstance(s,str) for s in item[k])
           for k in ('ingredients', 'instructions')):
        draft = {k: item[k] for k in ('name', 'ingredients', 'instructions', 'servings',
                 'prep_minutes', 'cook_minutes', 'tags', 'source', 'notes', 'source_url',
                 'protein', 'category', 'original_text') if item.get(k) is not None}
        return {**draft, 'id': 'draft'}
    draft = structured_recipe(item)
    if draft:
        original = json.dumps(item, ensure_ascii=False)
        if len(original) <= MAX_DRAFT:
            draft['original_text'] = original
    return draft


def read_cookbook(source, *, mode='auto', strict_json=False):
    """Return editable drafts. An explicit divider is a line of three dashes."""
    from app.core.capture import read_recipe
    if mode not in ('auto', 'one', 'divider'):
        raise ValueError('Choose how to split the recipes.')
    if not isinstance(source, str) or not source.strip():
        raise ValueError('Paste some recipe text or choose a file with readable text.')
    if len(source) > MAX_SOURCE:
        raise ValueError('Try a smaller section of the cookbook, up to 1.5 million characters.')
    raw = source.strip().lstrip('\ufeff').strip()
    if not raw:
        raise ValueError('Paste some recipe text first.')
    drafts = []
    if strict_json or raw.startswith(('{', '[')):
        try:
            data = json.loads(raw)
        except (ValueError, RecursionError):
            if strict_json:
                raise ValueError('Choose a valid recipe JSON file.') from None
        else:
            for item in _objects(data):
                draft = _json_draft(item)
                if draft:
                    drafts.append(draft)
                if len(drafts) > MAX_RECIPES:
                    break
            if not drafts:
                raise ValueError('Choose an Arby cookbook or a file with schema.org recipes.')
    if not drafts:
        # Normalise CRLF before identifying headings and user-defined breaks.
        raw = raw.replace('\r\n', '\n').replace('\r', '\n')
        blocks = [raw] if mode == 'one' else _DIVIDER.split(raw)
        for block in blocks:
            text = block.strip()
            if not text:
                continue
            pieces = _sections(text) if mode == 'auto' else [(text, text)]
            for body, original in pieces:
                if len(original) > MAX_DRAFT:
                    raise ValueError('One recipe is over 60,000 characters. Put --- between recipes or select fewer pages.')
                draft = read_recipe(body)
                draft['original_text'] = original
                drafts.append(draft)
                if len(drafts) > MAX_RECIPES:
                    break
            if len(drafts) > MAX_RECIPES:
                break
    if len(drafts) > MAX_RECIPES:
        raise ValueError(f'Choose up to {MAX_RECIPES} recipes at once. Try a chapter or a smaller page range.')
    if not drafts:
        raise ValueError('No recipes found. Include a title and some text between dividers.')
    return drafts
