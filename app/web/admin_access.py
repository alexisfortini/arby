"""Shared checks for the server administrator and the configured app owner."""
import os
import secrets
import time
from flask import session
from flask_login import current_user


def is_owner():
    return current_user.is_authenticated and current_user.id == os.environ.get('ARBY_OWNER_ID')


def is_admin():
    if not session.get('is_admin'):
        return False
    # A remembered sign-in should never keep privileged actions open for months.
    if session.get('admin_until', 0) <= time.time():
        for key in ('is_admin', 'admin_owner', 'admin_until'):
            session.pop(key, None)
        return False
    owner = session.get('admin_owner')
    return not owner or (is_owner() and current_user.id == owner)


def confirm_admin_password(user_manager, password):
    if not password:
        return False
    if is_owner() and user_manager.verify_login(current_user.email, password):
        return True
    configured = os.environ.get('ADMIN_PASSWORD')
    return bool(configured and secrets.compare_digest(password.encode('utf-8'), configured.encode('utf-8')))
