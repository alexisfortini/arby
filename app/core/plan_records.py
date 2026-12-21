"""Read old keyed days and free-form ordered entries without losing repeated labels."""
from app.core.calendar_manager import CalendarManager


def entries_for_day(day):
    if not isinstance(day,dict):
        return
    for key,value in day.items():
        if key == 'date' or not value:
            continue
        if key in ('entries','meals') and isinstance(value,(list,dict)):
            records = value.items() if isinstance(value,dict) else ((None,item) for item in value)
        elif isinstance(value,dict) and value.get('name'):
            records = [(key,value)]
        else:
            continue
        for original,meal in records:
            if not isinstance(meal,dict) or not str(meal.get('name') or '').strip():
                continue
            entry = dict(meal)
            if original is not None:
                try:
                    CalendarManager.validate_slot(day.get('date'),original)
                    identity = original
                except ValueError:
                    identity = CalendarManager.entry_id()
                if not CalendarManager.is_entry(original):
                    entry.setdefault('label',str(original).capitalize())
            else:
                identity = CalendarManager.entry_id()
                entry.setdefault('label',meal.get('meal_type') or '')
            yield identity,entry


def keyed_plan(plan):
    """Assign a stable key once per entry for calendar, history and optional email."""
    result = {**plan,'days':[]}
    for day in plan.get('days',[]):
        if not isinstance(day,dict):
            continue
        CalendarManager.validate_date(day.get('date'))
        record = {'date':day['date']}
        for key,entry in entries_for_day(day):
            CalendarManager.check_timing(entry)
            record[CalendarManager.entry_id() if key in record else key] = entry
        result['days'].append(record)
    return result
