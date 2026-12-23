"""Guest access is scoped to an unguessable signed-in trial identity."""
from flask import session, request, jsonify, redirect, url_for, flash, render_template, g
from flask_login import current_user, login_required
from app.core import trial
from app.core.user_manager import User
from app.web.auth_sessions import start_session, safe_next


def guest_user(identity):
    if not trial.active(identity):
        return None
    user = User(identity, 'Guest', '', '')
    user.is_trial = True
    return user


def install_trials(app):
    @app.post('/try')
    def try_rb():
        # Preserve old transfer coverage without accepting new anonymous kitchens.
        if not (app.testing and app.config.get('LEGACY_TRIAL_FIXTURE')):
            return app.login_manager.unauthorized() if not current_user.is_authenticated else redirect('/')

        data = request.get_json(silent=True) or request.form
        target = safe_next(data.get('next', '/'))
        if not current_user.is_authenticated:
            start_session(guest_user(trial.start()))
        if request.is_json:
            from app.web.kitchen import digest
            identity = current_user.id
            owner = g.get('kitchen_owner', identity)
            return jsonify(url=target, scope=digest(['rb-grocery-scope-v1', identity, owner]), csrf_token=app.jinja_env.globals['csrf_token'](),
                           id=current_user.get_id().partition(':')[0])
        return redirect(target)

    @app.before_request
    def guest_access():
        if request.endpoint in ('static', 'manifest', 'site_icon', 'health_check', 'service_worker', 'kitchen.apple_domain'):
            return
        if not getattr(current_user, 'is_trial', False):
            return
        g.trial = True
        if request.method == 'GET' and request.path == '/household':
            return redirect(url_for('login', next='/household'))
        blocked = request.path.startswith(('/household', '/settings/security', '/api/passkeys/register',
            '/settings/account', '/settings/sessions', '/settings/models', '/settings/notifications',
            '/settings/backup', '/settings/data/delete', '/library/sync', '/library/ignored',
            '/library/restore/', '/library/pdf/', '/admin', '/api/models/', '/api/test',
            '/settings/core_model', '/settings/sous_chef_model', '/settings/librarian_model',
            '/pantry/scan', '/media/'))
        if request.method == 'POST':
            blocked |= request.path == '/settings' or bool(request.files.get('image_file'))
            blocked |= request.path == '/library/import-review' and request.form.get('kind') != 'text'
        if blocked:
            message = 'Create an account to use this feature and keep your kitchen.'
            if request.is_json or request.path.startswith('/api/') or request.accept_mimetypes.best == 'application/json':
                return jsonify(status='error', message=message), 403
            flash(message, 'info')
            return redirect(url_for('register'))

    @app.post('/guest/save')
    @login_required
    def guest_import():
        from app.core.guest_import import merge
        from app.web.server import get_agent
        if g.get('trial') or g.get('kitchen_owner') != current_user.id:
            raise ValueError('Switch to your own account to save guest items.')
        discard = request.form.get('action') == 'discard'
        # Only consume the guest snapshot after the full transaction commits.
        with trial.pickup(session.get('guest_import'), current_user.id) as data:
            if not discard:
                merge(get_agent(), data, request.form.getlist('items'))
        session.pop('guest_import', None)
        flash('Guest kitchen discarded.' if discard else 'Guest items saved to your kitchen.', 'success')
        return redirect(safe_next(request.form.get('next')))

    @app.context_processor
    def trial_state():
        options = None
        if session.get('guest_import') and current_user.is_authenticated:
            options = trial.offer(session['guest_import'], current_user.id)
            if not options:
                session.pop('guest_import', None)
        return {'trial_mode': bool(g.get('trial')), 'guest_items': options}
