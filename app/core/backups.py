"""Portable kitchen snapshots exclude account, provider, and mail credentials."""
import hashlib
import json
import os
import uuid
from datetime import datetime, timezone
from app.core.storage import read_json, write_json, read_text, write_text, file_lock
from app.core.cookbook_manager import Recipe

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

def validate(payload):
    if not isinstance(payload,dict) or payload.get('format') not in ('arby-kitchen-v1','arby-kitchen-v2') or not isinstance(payload.get('data'),dict):
        raise ValueError('Choose an Arby kitchen export or backup JSON file.')
    data={k:v for k,v in payload['data'].items() if k in FILES or k=='ideas.txt'}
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
            row={**item,**Ingredient.model_validate(item).model_dump()}
            if not math.isfinite(row['quantity']) or row['quantity']<0 or not row['item'].strip(): raise ValueError('Invalid pantry quantity or name.')
            row['id']=str(uuid.UUID(row['id'])) if row.get('id') else str(uuid.uuid4())
            validated.append(row)
        data['inventory.json']=validated
    if 'calendar.json' in data:
        from datetime import date
        import re
        for day,meals in data['calendar.json'].items():
            date.fromisoformat(day)
            if not isinstance(meals,dict): raise ValueError('Invalid calendar day in backup.')
            for slot,meal in meals.items():
                if not re.fullmatch(r'[a-z][a-z0-9 _-]{0,29}',slot) or not isinstance(meal,dict): raise ValueError('Invalid meal slot in backup.')
                Recipe.model_validate({'id':'meal',**meal})
    if 'schedule_config.json' in data:
        config=data['schedule_config.json']
        slots=config.get('meal_slots',['breakfast','lunch','dinner','snack'])
        import re
        if not isinstance(slots,list) or not 1<=len(slots)<=12 or len(set(slots))!=len(slots) or any(not isinstance(s,str) or not re.fullmatch(r'[a-z][a-z0-9 _-]{0,29}',s) for s in slots):
            raise ValueError('The backup contains invalid meal slots.')
        if not isinstance(config.get('schedule',{}),dict): raise ValueError('The backup contains an invalid schedule.')
        config['duration_days']=max(1,min(7,int(config.get('duration_days',4))))
    if 'history.json' in data:
        if any(not isinstance(row,dict) or not isinstance(row.get('meals',[]),list) or any(not isinstance(meal,dict) for meal in row.get('meals',[])) for row in data['history.json']):
            raise ValueError('The backup contains invalid meal history.')
    if 'custom_groceries.json' in data:
        if any(not isinstance(row,dict) or not isinstance(row.get('name'),str) or not row.get('id') for row in data['custom_groceries.json']):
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
        config=agent.calendar_manager.load_config()
        used={slot for meals in agent.calendar_manager.load_calendar().values() for slot in meals}
        slots=list(config.get('meal_slots',['breakfast','lunch','dinner','snack']))
        slots.extend(sorted(used-set(slots)))
        if len(slots)>12: raise ValueError('This restore would require more than 12 meal slots.')
        config['meal_slots']=slots
        agent.calendar_manager.save_config(config)
        write_json(os.path.join(agent.user_state_dir,'workspace_undo.json'),None)
