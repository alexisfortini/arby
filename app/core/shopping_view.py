"""One definition of a grocery item for Shopping, chat and the phone's offline copy."""
import hashlib
import os

from app.core.storage import read_json


def meal_item_key(meal, index, kind='ingredients'):
    value = str(meal.get(kind, [])[index])
    digest = hashlib.sha256((meal.get('name', '') + '\0' + value).encode()).hexdigest()[:12]
    return f"{meal['date']}-{meal['meal_type']}-{index}-{digest}"


def shopping_rows(agent, start, days=13, checked=None):
    """Days is an inclusive offset from start. Use None for all upcoming meals."""
    if checked is None:
        path = os.path.join(agent.user_state_dir,'kitchen_progress.json')
        checked = read_json(path, {}).get('checked_groceries', [])
    checked = set(checked)
    items = []
    for meal in agent.calendar_manager.get_upcoming_meals(start, days_ahead=days):
        if meal['completed'] or meal['meal'].get('is_leftover'):
            continue
        for index, ingredient in enumerate(meal.get('ingredients', [])):
            identity = meal_item_key(meal, index)
            items.append({'id': identity, 'name': ingredient, 'checked': identity in checked,
                          'meal_name': meal['name'], 'date': meal['date'], 'meal_type': meal['meal_type']})
    items.extend({**item, 'custom': True, 'checked': item['id'] in checked or item.get('checked', False)}
                 for item in agent.load_custom_groceries())
    return items
