"""Resolve suggested reply buttons to actions already available in the app."""
import re

from pydantic import BaseModel


PAGES = {
    'browse_recipes': ('Browse recipes', '/library'),
    'open_plan': ('Open plan', '/calendar'),
    'open_shopping': ('Shopping list', '/plan/grocery'),
    'open_pantry': ('Open pantry', '/pantry'),
    'open_cooking': ('Open Cooking', '/cooking'),
    'model_connections': ('Model connections', '/settings?tab=connections'),
}
EDITORS = {
    'write_recipe': ('Write a recipe', '/library/add'),
    'paste_recipe': ('Paste a recipe', '/library/import-review?kind=text'),
    'import_link': ('Import a recipe link', '/library/import-review?kind=link'),
    'import_pdf': ('Import PDF', '/library/import-review?kind=file'),
    'import_photo': ('Read a recipe photo', '/library/import-review?kind=photo'),
    'paste_plan': ('Paste a plan', '/calendar?paste=1'),
    'add_to_pantry': ('Add pantry items', '/pantry?add=1'),
    'add_to_shopping': ('Add to shopping list', '/plan/grocery?add=1'),
}
SHEETS = {
    'kitchen_sources': ('Kitchen sources', 'chatSources'),
    'food_preferences': ('Food preferences', 'foodPreferences'),
    'kitchen_timers': ('Kitchen timers', 'timerSheet'),
}
RECIPE_PAGES = {'view_recipe': ('View', 'view'), 'cook_recipe': ('Cook', 'cook')}


class WireButton(BaseModel):
    action: str
    value: str = ''
    label: str = ''


def button_instructions(can_edit):
    names = ', '.join((*PAGES, *SHEETS, *EDITORS) if can_edit else (*PAGES, *SHEETS))
    return (
        '\nYou may include up to four buttons when they help the user act on this reply. '
        'Buttons open an app screen or prepare a follow-up that the user can edit before sending. '
        'Keep kitchen changes in actions for review. Return an empty buttons list when text or a draft is enough. '
        f'For these action IDs leave label and value empty: {names}. '
        'For search_recipes put search words in value. For view_recipe or cook_recipe put an exact '
        'saved recipe ID from the supplied context in value. For follow_up put a short button label in label '
        'and a ready-to-edit follow-up message in value. Use action IDs, never URLs or markup.'
    )


def resolve_buttons(choices, *, recipes=(), can_edit=True):
    pages = {**PAGES, **EDITORS} if can_edit else PAGES
    names = {row['id']: row['name'] for row in recipes if row.get('id') and row.get('name')}
    buttons = []
    seen = set()
    for choice in choices[:12]:
        action = choice['action']
        value = choice.get('value', '').strip()
        if action in pages:
            label, url = pages[action]
            button = {'label': label, 'url': url}
            if action in EDITORS:
                button['requires_edit'] = True
        elif action in SHEETS:
            label, sheet = SHEETS[action]
            button = {'label': label, 'sheet': sheet}
        elif action == 'search_recipes' and 0 < len(value) <= 120:
            button = {'label': 'Search recipes', 'search': ' '.join(value.split())}
        elif action in RECIPE_PAGES and value in names and re.fullmatch(r'[A-Za-z0-9_-]{1,100}', value):
            verb, route = RECIPE_PAGES[action]
            button = {'label': f'{verb} {names[value]}', 'url': f'/library/{route}/{value}'}
        elif action == 'follow_up' and 0 < len(value) <= 1000:
            label = ' '.join(choice.get('label', '').split())
            if not 0 < len(label) <= 48:
                continue
            button = {'label': label, 'prompt': value}
        else:
            continue
        target = tuple((key, button[key]) for key in ('url', 'sheet', 'search', 'prompt') if key in button)
        if target not in seen:
            seen.add(target)
            buttons.append(button)
        if len(buttons) == 4:
            break
    return buttons
