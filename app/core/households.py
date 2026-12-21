"""Explicit household membership. Provider credentials remain personal."""
import hashlib
import os
import secrets
import time
from app.core.storage import read_json, write_json, file_lock

class Households:
    def __init__(self, base_dir):
        self.path = os.path.join(base_dir, 'state', 'households.json')

    def load(self):
        return read_json(self.path, {})

    def access(self, user_id, owner_id):
        if user_id == owner_id: return 'owner'
        return self.load().get(owner_id, {}).get('members', {}).get(user_id)

    def kitchens(self, user_id):
        return [{'id':user_id, 'name':'My kitchen', 'role':'owner'}] + [
            {'id':owner, 'name':row.get('name','Shared kitchen'), 'role':row['members'][user_id]}
            for owner,row in self.load().items() if owner != user_id and user_id in row.get('members', {})]

    def invite(self, owner_id, target_id, role, name):
        if owner_id == target_id or role not in ('editor','viewer'):
            raise ValueError('Choose another account and an editor or viewer role.')
        with file_lock(self.path):
            data = self.load()
            row = data.setdefault(owner_id, {'members':{}, 'invites':[]})
            row['name'] = str(name).strip()[:80] or 'Shared kitchen'
            token = secrets.token_urlsafe(32)
            row['invites'] = [i for i in row.get('invites',[]) if i['expires'] > time.time() and i['target'] != target_id]
            row['invites'].append({'digest':hashlib.sha256(token.encode()).hexdigest(), 'target':target_id, 'role':role, 'expires':time.time()+86400})
            write_json(self.path, data)
            return token

    def describe_invitation(self, user_id, token):
        digest = hashlib.sha256(str(token).encode()).hexdigest()
        for row in self.load().values():
            for invite in row.get('invites', []):
                if (secrets.compare_digest(invite['digest'], digest)
                        and invite['target'] == user_id and invite['expires'] > time.time()):
                    return {'name': row.get('name') or 'Shared kitchen', 'role': invite['role']}
        return {'error': 'This link expired, was used or is for another account. Sign in with the invited email or ask for a fresh invitation.'}

    def cancel_invitation(self, owner_id, target_id):
        with file_lock(self.path):
            data = self.load()
            row = data.get(owner_id, {})
            row['invites'] = [item for item in row.get('invites', []) if item['target'] != target_id]
            if owner_id in data:
                write_json(self.path, data)

    def accept(self, user_id, token):
        digest = hashlib.sha256(str(token).encode()).hexdigest()
        with file_lock(self.path):
            data = self.load()
            for owner, row in data.items():
                item = next((i for i in row.get('invites',[]) if secrets.compare_digest(i['digest'], digest) and i['target'] == user_id and i['expires'] > time.time()), None)
                if item:
                    row['members'][user_id] = item['role']
                    row['invites'].remove(item)
                    write_json(self.path, data)
                    return owner
        raise ValueError('This invitation is expired, already used, or belongs to another account.')

    def remove(self, owner_id, member_id):
        with file_lock(self.path):
            data = self.load()
            row = data.get(owner_id,{})
            row.get('members',{}).pop(member_id,None)
            row['invites'] = [i for i in row.get('invites',[]) if i['target'] != member_id]
            if owner_id in data: write_json(self.path,data)
