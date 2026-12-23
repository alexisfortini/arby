"""Identity checks for revising kitchen proposals and scaling a planned batch."""
from copy import deepcopy
from fractions import Fraction
import re

from app.core.recipe_tools import format_number, scale_ingredients


_REVISION = re.compile(
    r"\b(?:rename|change|edit|revise|correct|adjust|double|triple|halve|scale|instead|"
    r"keep|make sure|move|skip|replace|make (?:it|that)|update (?:it|the|that)|title|don['’]t)\b", re.I
)
_RESIZE = re.compile(
    r"(?:please\s+)?(double|triple|halve|half)\s+(?:it|that|this|the (?:recipe|batch|meal|servings))"
    r"(?:\s+for\s+(?:today|tonight|dinner|lunch|breakfast))?[.!]?", re.I,
)
_YIELD = re.compile(r"\b(\d+)\s+(patties|cakes|cookies|muffins|portions|servings|pieces)\b", re.I)


def dish(action):
    payload = action.get('payload', {})
    return payload.get('meal_data') or payload.get('recipe') or {}


def name_key(value):
    return ' '.join(re.sub(r'\s*\((?:with|without)\b.*$', '', str(value), flags=re.I).lower().split())


def same_destination(before, after, *, rename=False, reschedule=False):
    tool = before.get('tool')
    if tool != after.get('tool'):
        return False
    old, new = before.get('payload', {}), after.get('payload', {})
    if tool == 'set_meal':
        return (old.get('date'), old.get('meal_type')) == (new.get('date'), new.get('meal_type'))
    if tool == 'save_recipe' and old.get('recipe_id'):
        return old['recipe_id'] == new.get('recipe_id')
    if tool not in ('add_meal', 'save_recipe'):
        return False
    if tool == 'add_meal' and not reschedule and old.get('date') != new.get('date'):
        return False
    first, second = dish(before), dish(after)
    if first.get('recipe_id') and second.get('recipe_id'):
        return first['recipe_id'] == second['recipe_id']
    if first.get('name') and name_key(first['name']) == name_key(second.get('name', '')):
        return True
    return rename and bool(first.get('ingredients')) and (
        first['ingredients'] == second.get('ingredients') and first.get('instructions') == second.get('instructions')
    )


def supersede_prior(messages):
    """Derive legacy draft state, and apply the same rules before committing new turns."""
    pending = []
    request = ''
    for msg in messages:
        if msg.get('role') == 'user':
            request = msg.get('content', '')
            continue
        proposal = msg.get('proposal')
        if not proposal:
            continue
        actions = proposal.get('actions', [])
        if actions and proposal.get('status') in ('pending', 'applied', 'dismissed', 'undone'):
            restore = proposal.get('restored_from')
            if restore or proposal.get('revises_draft') or _REVISION.search(request):
                for previous in reversed(pending):
                    if proposal.get('revises_proposal') and proposal['revises_proposal']!=previous['id']:
                        continue
                    moving = bool(re.search(r'(?:move|reschedule).{0,60}(?:to|later|earlier)', request, re.I))
                    # Each earlier action needs its own matching revised action.
                    # A new or unrelated operation stays actionable in its own card.
                    remaining = list(actions)
                    old_actions = previous.get('actions', [])
                    matched = 0
                    for old in old_actions:
                        index = next((i for i, candidate in enumerate(remaining)
                                      if same_destination(old, candidate, rename=True, reschedule=moving)), None)
                        if index is not None:
                            matched += 1
                            remaining.pop(index)
                    # A targeted deletion or replacement inside the latest
                    # plan can leave a smaller set. Require shared entries so
                    # an independently requested plan remains available.
                    revises_batch = (
                        previous is pending[-1] and len(old_actions)>1 and matched>0 and
                        all(a.get('tool')=='add_meal' for a in [*old_actions, *actions]) and
                        bool(re.search(r'\b(?:skip|replace|remove|leave out)\b', request, re.I))
                    )
                    if old_actions and (matched == len(old_actions) or revises_batch):
                        previous.update(status='superseded', superseded_by=proposal['id'])
                        pending.remove(previous)
                        break
            if proposal.get('status') == 'pending':
                pending.append(proposal)


def resize_tonight(message, prior):
    """Handle an exact single-batch scaling request using the visible recipe."""
    match = _RESIZE.fullmatch(message.strip())
    if not match or prior.get('status') != 'pending':
        return None
    actions = deepcopy(prior.get('actions', []))
    entries = [a for a in actions if a.get('tool') in ('add_meal', 'set_meal')]
    if len(entries) != 1:
        return None
    action = entries[0]
    recipe = dish(action)
    if not recipe.get('ingredients') or not recipe.get('servings'):
        return None
    scale = {'double':Fraction(2), 'triple':Fraction(3), 'halve':Fraction(1,2), 'half':Fraction(1,2)}[match[1].lower()]
    try:
        target = Fraction(str(recipe['servings'])) * scale
        result = scale_ingredients(recipe['ingredients'], recipe['servings'], target)
    except (ValueError, OverflowError, ZeroDivisionError):
        return None
    recipe.update(ingredients=result['ingredients'], servings=result['servings'])
    # Yield can change. Temperatures, timings and per-item sizes stay intact.
    recipe['instructions'] = [_YIELD.sub(lambda m: format_number(int(m[1])*scale)+' '+m[2], step)
                              for step in recipe.get('instructions', [])]
    if recipe.get('notes') and _YIELD.search(recipe['notes']):
        recipe['notes'] = _YIELD.sub(lambda m: format_number(int(m[1])*scale)+' '+m[2], recipe['notes'])
    return actions, f"The planned batch serves **{format_number(target)}**."


def recipe_check(action):
    recipe = dish(action)
    ingredients = ' '.join(recipe.get('ingredients') or []).lower()
    steps = ' '.join(recipe.get('instructions') or []).lower()
    parts = r'\begg (?:whites?|yolks?)\b'
    if re.search(parts, steps) and not re.search(parts, ingredients) and re.search(r'\beggs?\b', ingredients):
        if not re.search(r'\bseparat(?:e|ed|ing)\b', ingredients+' '+steps):
            return 'The ingredients list eggs. Check which part of the egg the steps call for.'
    return ''
