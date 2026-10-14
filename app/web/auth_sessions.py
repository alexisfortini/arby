"""Consistent password and passkey sessions, including explicit opt-out."""
from datetime import timedelta
from flask import session
from flask_login import login_user, logout_user, user_loaded_from_cookie

REMEMBER_DAYS = 90


def configure_sessions(app):
    app.config.update(
        REMEMBER_COOKIE_DURATION=timedelta(days=REMEMBER_DAYS),
        PERMANENT_SESSION_LIFETIME=timedelta(days=REMEMBER_DAYS),
        REMEMBER_COOKIE_REFRESH_EACH_REQUEST=False,
        SESSION_REFRESH_EACH_REQUEST=False,
    )
    @user_loaded_from_cookie.connect_via(app)
    def remembered_sign_in(sender, user):
        session['remember_me'] = True


def start_session(user, remember=False):
    session.clear()
    remember = bool(remember)
    session.permanent = remember
    session['remember_me'] = remember
    login_user(user, remember=remember)
    if not remember:
        # A previous persistent cookie must not silently undo this opt-out.
        session['_remember'] = 'clear'


def end_session():
    # logout_user sets the marker that expires the persistent cookie. Clearing
    # the session after logout_user would erase it and sign the user back in.
    session.clear()
    logout_user()


def safe_next(target):
    if not isinstance(target,str) or not target.startswith('/') or target.startswith('//') or '\\' in target or any(ord(c)<32 for c in target):
        return '/'
    return target
