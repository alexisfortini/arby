from app.core.storage import path_exists
import os
import json
import uuid
import shutil
import secrets
import hashlib
import re
import time
from app.core.storage import read_json, write_json, file_lock, transaction
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import UserMixin

class User(UserMixin):
    def __init__(self, id, name, email, password_hash, storage_limit_mb=100, auth_version=0, reset_digest=None, reset_expires=0):
        self.id = id
        self.name = name
        self.email = email
        self.password_hash = password_hash
        self.storage_limit_mb = storage_limit_mb
        self.auth_version = auth_version
        self.reset_digest = reset_digest
        self.reset_expires = reset_expires

    def get_id(self):
        return f'{self.id}:{self.auth_version}'
        
    @staticmethod
    def from_dict(data):
        return User(
            id=data['id'],
            name=data['name'],
            email=data['email'],
            password_hash=data['password_hash'],
            storage_limit_mb=data.get('storage_limit_mb', 100),
            auth_version=data.get('auth_version', 0),
            reset_digest=data.get('reset_digest'),
            reset_expires=data.get('reset_expires', 0)
        )
        
    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "email": self.email,
            "password_hash": self.password_hash,
            "storage_limit_mb": self.storage_limit_mb,
            "auth_version": self.auth_version,
            "reset_digest": self.reset_digest,
            "reset_expires": self.reset_expires
        }

class UserManager:
    def __init__(self, base_dir):
        self.base_dir = base_dir
        self.state_dir = os.path.join(base_dir, 'state')
        self.users_file = os.path.join(self.state_dir, 'users.json')
        self.users_dir = os.path.join(self.state_dir, 'users')
        
        self._ensure_setup()
        
    def _ensure_setup(self):
        if not os.environ.get('ARBY_STATE_BUCKET'):
            os.makedirs(self.users_dir, exist_ok=True)
            
        if read_json(self.users_file, None) is None:
            write_json(self.users_file, [])
                
    def load_users(self):
        return [User.from_dict(u) for u in read_json(self.users_file, [])]
            
    def save_users(self, users):
        write_json(self.users_file, [u.to_dict() for u in users])
            
    def get_user(self, user_id):
        users = self.load_users()
        for u in users:
            if u.id == user_id:
                return u
        return None
        
    def get_user_by_email(self, email):
        email = (email or '').strip().casefold()
        users = self.load_users()
        for u in users:
            if u.email.strip().casefold() == email:
                return u
        return None
        
    @transaction('users_file')
    def create_user(self, name, email, password):
        name, email = (name or '').strip(), (email or '').strip().casefold()
        if not name or len(name) > 120:
            return None, 'Enter your name (up to 120 characters).'
        if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email) or len(email) > 254:
            return None, 'Enter a valid email address.'
        error = self.password_error(password)
        if error:
            return None, error
        if self.get_user_by_email(email):
             return None, "Email already exists"
             
        user_id = str(uuid.uuid4())
        pw_hash = generate_password_hash(password)
        
        new_user = User(
            id=user_id,
            name=name,
            email=email,
            password_hash=pw_hash
        )
        
        users = self.load_users()
        users.append(new_user)
        self.save_users(users)
        
        # Create User Directory
        user_path = os.path.join(self.users_dir, user_id)
        if not os.environ.get('ARBY_STATE_BUCKET'):
            os.makedirs(user_path, exist_ok=True)
        
        return new_user, None
        
    def verify_login(self, email, password):
        user = self.get_user_by_email(email)
        if user and password and check_password_hash(user.password_hash, password):
            return user
        return None

    @transaction('users_file')
    def update_user(self, user_id, name=None, email=None, password=None):
        if name is not None and (not name.strip() or len(name.strip()) > 120):
            return None, 'Enter your name (up to 120 characters).'
        if password and self.password_error(password):
            return None, self.password_error(password)
        if email:
            email = email.strip().casefold()
            if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email) or len(email) > 254:
                return None, 'Enter a valid email address.'
        users = self.load_users()
        user_idx = next((i for i, u in enumerate(users) if u.id == user_id), -1)
        
        if user_idx == -1:
            return None, "User not found"
            
        user = users[user_idx]
        
        if name:
            user.name = name.strip()
        if email:
            # Check for email conflict
            existing = self.get_user_by_email(email)
            if existing and existing.id != user_id:
                return None, "Email already in use"
            if email != user.email:
                user.auth_version += 1
                user.reset_digest = None
                user.reset_expires = 0
            user.email = email
        if password:
            user.password_hash = generate_password_hash(password)
            user.auth_version += 1
            user.reset_digest = None
            user.reset_expires = 0
            
        users[user_idx] = user
        self.save_users(users)
        return user, None

    @staticmethod
    def password_error(password):
        if not isinstance(password, str) or not 12 <= len(password) <= 256:
            return 'Use a password or passphrase with 12–256 characters.'
        return None

    @transaction('users_file')
    def revoke_sessions(self, user_id):
        users = self.load_users()
        user = next((u for u in users if u.id == user_id), None)
        if not user: raise ValueError('Account not found.')
        user.auth_version += 1
        self.save_users(users)
        return user

    def create_reset_token(self, email):
        with file_lock(self.users_file):
            users = self.load_users()
            user = next((u for u in users if u.email.casefold() == (email or '').strip().casefold()), None)
            if not user:
                return None
            token = secrets.token_urlsafe(32)
            user.reset_digest = hashlib.sha256(token.encode()).hexdigest()
            user.reset_expires = time.time() + 1800
            self.save_users(users)
            return f'{user.id}.{token}'

    def reset_password(self, token, password=None):
        """Validate a single-use reset token; consume only when setting a password."""
        with file_lock(self.users_file):
            user_id, _, secret = (token or '').partition('.')
            users = self.load_users()
            user = next((u for u in users if u.id == user_id), None)
            digest = hashlib.sha256(secret.encode()).hexdigest()
            if not user or not user.reset_digest or user.reset_expires < time.time() or not secrets.compare_digest(user.reset_digest, digest):
                return None, 'This recovery link has expired or was already used. Request a new one.'
            if password is None:
                return user, None
            error = self.password_error(password)
            if error:
                return None, error
            user.password_hash = generate_password_hash(password)
            user.auth_version += 1
            user.reset_digest = None
            user.reset_expires = 0
            self.save_users(users)
            return user, None

    @transaction('users_file')
    def delete_user(self, user_id):
        if not self.get_user(user_id) or str(uuid.UUID(user_id)) != user_id:
            return False
        from app.core.document_store import remove_prefix
        remove_prefix('users/'+user_id+'/')
        # Remove authentication and sharing references outside the user's prefix too.
        for file in ('passkeys.json', 'passkey_challenges.json'):
            path = os.path.join(self.state_dir, file)
            rows = read_json(path, {})
            remaining = {k:v for k,v in rows.items() if v.get('user') != user_id}
            if len(remaining) != len(rows):
                write_json(path, remaining)
        path = os.path.join(self.state_dir, 'households.json')
        kitchens = read_json(path, {})
        kitchens.pop(user_id, None)
        for kitchen in kitchens.values():
            kitchen.get('members', {}).pop(user_id, None)
            kitchen['invites'] = [i for i in kitchen.get('invites', []) if i.get('target') != user_id]
        write_json(path, kitchens)
        users = self.load_users()
        users = [u for u in users if u.id != user_id]
        self.save_users(users)
        
        # Delete User Directory
        user_path = os.path.join(self.users_dir, user_id)
        if path_exists(user_path):
            resolved = os.path.realpath(user_path)
            if os.path.dirname(resolved) != os.path.realpath(self.users_dir) or os.path.basename(resolved) != user_id:
                raise ValueError('The account storage path could not be verified.')
            shutil.rmtree(user_path)
            
        return True

    def get_user_storage_usage(self, user_id):
        user_path = os.path.join(self.users_dir, user_id)
        if not path_exists(user_path):
            return 0
        total_size = 0
        for dirpath, dirnames, filenames in os.walk(user_path):
            for f in filenames:
                fp = os.path.join(dirpath, f)
                try:
                    total_size += os.path.getsize(fp)
                except OSError:
                    pass
        return total_size / (1024 * 1024) # MB

    def wipe_user_data(self, user_id):
        if not self.get_user(user_id) or str(uuid.UUID(user_id)) != user_id:
            return False, 'User not found'
        user_path = os.path.join(self.users_dir, user_id)
        resolved = os.path.realpath(user_path)
        if os.path.dirname(resolved) != os.path.realpath(self.users_dir) or os.path.basename(resolved) != user_id:
            raise ValueError('The account storage path could not be verified.')
        
        # Keep essential config, wipe everything else
        from app.core.allowance import period
        files_to_preserve = ['preferences.json', 'model_config.json', 'personal_ai_limits.json',
                             f'ai_usage_{period()}.json']
        from app.core.document_store import remove_prefix
        remove_prefix('users/'+user_id+'/',files_to_preserve)
        
        for item in os.listdir(user_path) if path_exists(user_path) else []:
            item_path = os.path.join(user_path, item)
            if item in files_to_preserve:
                continue
            try:
                if os.path.isfile(item_path) or os.path.islink(item_path):
                    os.unlink(item_path)
                elif os.path.isdir(item_path):
                    shutil.rmtree(item_path)
            except Exception as e:
                raise ValueError("Some files could not be removed. Check storage access before retrying.") from None
        
        return True, None

    @transaction('users_file')
    def set_user_storage_limit(self, user_id, limit_mb):
        if not 1 <= int(limit_mb) <= 100000:
            raise ValueError('Storage limit must be between 1 and 100,000 MB.')
        users = self.load_users()
        for u in users:
            if u.id == user_id:
                u.storage_limit_mb = int(limit_mb)
                self.save_users(users)
                return True
        return False
