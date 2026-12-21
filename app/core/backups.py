"""Portable kitchen snapshots exclude account, provider, and mail credentials."""
import copy
import hashlib
import json
import os
import uuid
from datetime import datetime, timezone
from app.core.storage import read_json, write_json, read_text, write_text, file_lock
from app.core.cookbook_manager import Recipe
from app.core.calendar_manager import CalendarManager

FILES = {'cookbook.json':list,'inventory.json':list,'calendar.json':dict,'history.json':list,'custom_groceries.json':list,
         'recipe_revisions.json':dict,'recipe_trash.json':list,'kitchen_progress.json':dict,'schedule_config.json':dict,'plan_templates.json':list,'blacklist.json':list}

def snapshot(agent):
    data={name:read_json(os.path.join(agent.user_state_dir,name),kind()) for name,kind in FILES.items()}
    data['ideas.txt']=read_text(agent.ideas_file)
    return {'format':'arby-kitchen-v2','created_at':datetime.now(timezone.utc).isoformat(),'data':data}

def fingerprint(agent):
    return hashlib.sha256(json.dumps(snapshot(agent)['data'],sort_keys=True).encode()).hexdigest()

def create(agent,label='Manual backup',daily=False):
    path=os.path.join(agent.user_state_dir,'backups.json')
    with file_lock(path):
        rows=read_json(path,[])
        day=datetime.now(timezone.utc).date().isoformat()
        if daily and any(r.get('daily')==day for r in rows): return
        item={'id':uuid.uuid4().hex,'label':label,'daily':day if daily else None,'snapshot':snapshot(agent)}
        rows=([item]+rows)[:10]
        write_json(path,rows)
        return item

def _validate_day(day, meals):
    CalendarManager.validate_date(day)
    if not isinstance(meals, dict):
        raise ValueError('Invalid calendar day in backup.')
    for key, meal in meals.items():
        CalendarManager.validate_slot(day, key)
        if isinstance(meal, str):
            meals[key] = meal = {'name': meal}
        if not isinstance(meal, dict):
            raise ValueError('The backup contains an invalid entry.')
        CalendarManager.check_timing(meal)
        Recipe.model_validate({**meal, 'id': 'meal'})
        for field in ('completed', 'is_leftover'):
            if field in meal and type(meal[field]) is not bool:
                raise ValueError('The backup contains invalid meal details.')


def validate(payload):
    if not isinstance(payload,dict) or payload.get('format') not in ('arby-kitchen-v1','arby-kitchen-v2') or not isinstance(payload.get('data'),dict):
        raise ValueError('Choose an Arby kitchen export or backup JSON file.')
    data={k:copy.deepcopy(v) for k,v in payload['data'].items() if k in FILES or k=='ideas.txt'}
    if not data: raise ValueError('This backup has no kitchen data.')
    for name,content in data.items():
        if name=='ideas.txt':
            if not isinstance(content,str) or len(content)>30000: raise ValueError('The saved ideas are not valid.')
            continue
        if content is None: data[name]=FILES[name](); continue
        if not isinstance(content,FILES[name]): raise ValueError('Invalid backup field: '+name)
    if 'cookbook.json' in data:
        data['cookbook.json']=[Recipe.model_validate(r).model_dump() for r in data['cookbook.json']]
        identities=[r['id'] for r in data['cookbook.json']]
        if len(set(identities)) != len(identities): raise ValueError('The backup contains duplicate recipe IDs.')
    if 'inventory.json' in data:
        from app.core.inventory_manager import Ingredient
        import math
        validated=[]
        for item in data['inventory.json']:
            if not isinstance(item, dict) or not isinstance(item.get('id', ''), str):
                raise ValueError('Invalid pantry item in backup.')
            row={**item,**Ingredient.model_validate(item).model_dump()}
            if not math.isfinite(row['quantity']) or row['quantity']<0 or not row['item'].strip(): raise ValueError('Invalid pantry quantity or name.')
            row['id']=str(uuid.UUID(row['id'])) if row.get('id') else str(uuid.uuid4())
            validated.append(row)
        data['inventory.json']=validated
    for day, meals in data.get('calendar.json', {}).items():
        _validate_day(day, meals)
    for template in data.get('plan_templates.json', []):
        if (not isinstance(template, dict) or not isinstance(template.get('id'), str)
                or not isinstance(template.get('name'), str) or not isinstance(template.get('days'), list)
                or len(template['days']) != 7):
            raise ValueError('The backup contains an invalid weekly template.')
        for meals in template['days']:
            _validate_day('2000-01-01', meals)
    if 'schedule_config.json' in data:
        config = data['schedule_config.json']
        if 'meal_slots' in config:
            CalendarManager.validate_shortcuts(config['meal_slots'])
        schedule = config.get('schedule', {})
        if not isinstance(schedule, dict) or any(
            not isinstance(values, dict) or any(type(v) is not bool for v in values.values())
            for values in schedule.values()
        ):
            raise ValueError('The backup contains an invalid schedule.')
        if 'run_time' in config:
            CalendarManager.check_timing({'time': config['run_time']})
        if 'duration_days' in config:
            days = config['duration_days']
            if not str(days).isdigit() or not 1 <= int(days) <= 90:
                raise ValueError('The backup contains an invalid planning horizon.')
            config['duration_days'] = int(days)
    if 'history.json' in data:
        if any(not isinstance(row,dict) or not isinstance(row.get('meals',[]),list) or any(not isinstance(meal,dict) for meal in row.get('meals',[])) for row in data['history.json']):
            raise ValueError('The backup contains invalid meal history.')
    if 'custom_groceries.json' in data:
        if any(not isinstance(row,dict) or not isinstance(row.get('name'),str) or not row.get('name','').strip()
               or not isinstance(row.get('id'),str) or not row.get('id') or not isinstance(row.get('category',''),str)
               or type(row.get('checked',False)) is not bool for row in data['custom_groceries.json']):
            raise ValueError('The backup contains invalid shopping items.')
    return data

def restore(agent,data):
    validated=validate({'format':'arby-kitchen-v2','data':data})
    with file_lock(agent.user_state_dir):
        create(agent,'Before restoring a backup')
        for name,content in validated.items():
            path=os.path.join(agent.user_state_dir,name)
            if name=='ideas.txt': write_text(path,content)
            else: write_json(path,content)
        # Entries and schedule labels are independent. Never add hidden UUIDs
        # or retired labels to the user's quick picks when restoring a backup.
        kitchen_id = os.path.basename(agent.user_state_dir)
        write_json(os.path.join(agent.personal_state_dir, 'last_edit_' + kitchen_id + '.json'), {})
        write_json(os.path.join(agent.user_state_dir, 'workspace_undo.json'), None)
