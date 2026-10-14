"""Request protections shared by HTML forms and the JSON workspace APIs."""
import os
import secrets
import time
import threading
import logging
import re
from collections import defaultdict, deque
from pathlib import Path
from flask import request, session, jsonify, render_template, make_response
from flask_login import current_user
from werkzeug.exceptions import HTTPException
from pydantic import ValidationError

def install_security(app, base_dir):
    class RedactRecoveryLinks(logging.Filter):
        def filter(self, record):
            message = record.getMessage()
            if '/reset-password?token=' in message:
                record.msg = re.sub(r'(/reset-password\?token=)[^\s&"]+', r'\1[redacted]', message)
                record.args = ()
            return True
    logging.getLogger('werkzeug').addFilter(RedactRecoveryLinks())
    configured = os.environ.get('FLASK_SECRET', '').strip()
    if configured and configured != 'dev-secret-key-change-me':
        app.secret_key = configured
    else:
        if os.environ.get('K_SERVICE') or os.environ.get('ARBY_ENV') == 'production':
            raise RuntimeError('Set a unique FLASK_SECRET before running Arby in production.')
        path = Path(base_dir) / 'state' / '.session-secret'
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, 'w') as stream:
                stream.write(secrets.token_hex(32))
        except FileExistsError:
            pass
        app.secret_key = path.read_text().strip()
    secure = os.environ.get('ARBY_HTTPS', '').lower() in ('true', '1')
    app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
                      SESSION_COOKIE_SECURE=secure, REMEMBER_COOKIE_HTTPONLY=True,
                      REMEMBER_COOKIE_SAMESITE='Lax', REMEMBER_COOKIE_SECURE=secure,
                      MAX_CONTENT_LENGTH=10 * 1024 * 1024)

    def csrf_token():
        if 'csrf_token' not in session:
            session['csrf_token'] = secrets.token_urlsafe(32)
        return session['csrf_token']
    app.jinja_env.globals['csrf_token'] = csrf_token

    def error_response(message, status):
        if request.path.startswith('/api/') or request.is_json or request.accept_mimetypes.best == 'application/json':
            return jsonify(status='error', message=message, reply=message), status
        return render_template('error.html', message=message, status=status), status

    @app.before_request
    def protect_request():
        from app.core.cloud_state import reset_observations
        from app.core.document_store import begin_request_reads
        reset_observations()
        begin_request_reads()
        if os.environ.get('ARBY_MIGRATING') == 'true' and request.method not in ('GET','HEAD','OPTIONS'):
            response,code=error_response('Arby is upgrading its storage. Saving and sign-in will be available again shortly. Keep this page open to preserve your draft.',503)
            response=make_response(response,code); response.headers['Retry-After']='60'
            return response
        if request.method in ('POST', 'PUT', 'PATCH', 'DELETE'):
            supplied = request.headers.get('X-CSRF-Token') or request.form.get('csrf_token', '')
            expected = session.get('csrf_token', '')
            if not expected or not secrets.compare_digest(str(supplied).encode('utf-8'), str(expected).encode('utf-8')):
                return error_response('Your session changed or expired. Reload this page and try again.', 400)
            if request.endpoint in ('login', 'register', 'admin_login', 'forgot_password', 'reset_password', 'recovery_mail_settings', 'recovery_mail_check', 'passkeys.login_options', 'passkeys.login_verify', 'passkeys.register_options'):
                key = (request.remote_addr, request.endpoint)
                now = time.time()
                from app.core.storage import file_lock, read_json, write_json
                import hashlib
                limit_path=Path(base_dir)/'state'/'security_attempts.json'
                with file_lock(limit_path):
                    saved={k:v for k,v in read_json(limit_path,{}).items() if v and v[-1]>now-900}
                    identity=hashlib.sha256(repr(key).encode()).hexdigest()
                    recent=[t for t in saved.get(identity,[]) if t>now-900]
                    if len(recent) >= (5 if request.endpoint=='forgot_password' else 15):
                        response,code=error_response('Too many attempts. Wait 15 minutes before trying again.',429)
                        response=make_response(response,code); response.headers['Retry-After']='900'
                        return response
                    saved[identity]=recent+[now]
                    write_json(limit_path,saved)

    @app.teardown_request
    def clear_request_reads(error):
        from app.core.document_store import end_request_reads
        end_request_reads()

    @app.after_request
    def security_headers(response):
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'SAMEORIGIN'
        response.headers['Referrer-Policy'] = 'same-origin'
        response.headers['Permissions-Policy'] = 'camera=(self), microphone=(), geolocation=()'
        if current_user.is_authenticated or request.path.startswith('/admin') or request.path in ('/login', '/forgot-password', '/reset-password'):
            response.headers['Cache-Control'] = 'no-store'
        if request.path == '/reset-password':
            response.headers['Referrer-Policy'] = 'no-referrer'
        if secure:
            response.headers['Strict-Transport-Security'] = 'max-age=31536000'
        return response

    @app.errorhandler(HTTPException)
    def http_error(error):
        messages = {404: 'This page or item no longer exists.', 413: 'This file is too large. Choose a file smaller than 10 MB.',
                    400: 'Check the entered values and try again.', 405: 'This action is not available here.'}
        return error_response(messages.get(error.code, error.description), error.code)

    @app.errorhandler(ValueError)
    def validation_error(error):
        if isinstance(error, ValidationError):
            fields = ', '.join('.'.join(str(part) for part in item['loc']) for item in error.errors()[:5])
            return error_response('Check these fields and try again: ' + fields, 400)
        return error_response(str(error), 400)

    @app.errorhandler(500)
    def server_error(error):
        return error_response('Arby could not finish this action. Your last saved data is still available. Try again or report the issue.', 500)
