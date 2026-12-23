"""WebAuthn with server-side, expiring, single-use challenges."""
import hashlib
import json
import os
import secrets
import time
from urllib.parse import urlsplit
from flask import Blueprint, request, jsonify, session, render_template, redirect, flash
from flask_login import current_user, login_required
from webauthn import generate_registration_options, verify_registration_response, generate_authentication_options, verify_authentication_response, options_to_json, base64url_to_bytes
from webauthn.helpers import bytes_to_base64url
from webauthn.helpers.structs import AuthenticatorSelectionCriteria, ResidentKeyRequirement, UserVerificationRequirement, PublicKeyCredentialDescriptor
from app.core.storage import read_json, write_json, file_lock
from app.web.auth_sessions import start_session, safe_next


def recover_with_passkey(user_manager):
    """Redeem a fresh WebAuthn approval only for its original account and credential."""
    keys_path = os.path.join(user_manager.state_dir, 'passkeys.json')
    challenges_path = os.path.join(user_manager.state_dir, 'passkey_challenges.json')
    nonce = session.get('passkey_challenge')
    # Check revocation and consume the approval in the same transaction as the
    # password change. A replayed browser cookie alone cannot redeem it twice.
    with file_lock(user_manager.users_file), file_lock(keys_path), file_lock(challenges_path):
        rows = read_json(challenges_path, {})
        approval = rows.get(nonce, {})
        if approval.get('kind') != 'password_reset' or approval['expires'] <= time.time():
            return None, 'Verify your passkey again to reset your password.'
        user = user_manager.get_user(approval['user'])
        key = read_json(keys_path, {}).get(approval['credential'], {})
        if not user or user.auth_version != approval['version'] or key.get('user') != user.id:
            return None, 'Your account changed. Verify your passkey again.'
        if request.method == 'GET':
            return user, None
        # Another tab may have opened the form for a different account.
        if request.form.get('account') != user.id:
            return None, 'Verify the passkey for the account you want to recover.'
        password = request.form.get('password', '')
        if password != request.form.get('confirm_password'):
            return user, 'The passwords do not match.'
        error = user_manager.password_error(password)
        if error:
            return user, error
        updated, error = user_manager.update_user(user.id, password=password)
        if error:
            return None, error
        rows.pop(nonce)
        write_json(challenges_path, rows)
        session.pop('passkey_challenge', None)
        return updated, None


def install_passkeys(app,user_manager,base_dir):
    bp = Blueprint('passkeys',__name__)
    keys_path = os.path.join(base_dir,'state','passkeys.json')
    challenges_path = os.path.join(base_dir,'state','passkey_challenges.json')

    def origin():
        value = os.environ.get('ARBY_PUBLIC_URL') or 'http://localhost:5005'
        parsed = urlsplit(value)
        if parsed.scheme != 'https' and parsed.hostname not in ('127.0.0.1','localhost'):
            raise ValueError('Passkeys require HTTPS. Open the cloud app to use them.')
        return value.rstrip('/'),parsed.hostname

    @app.context_processor
    def local_passkeys():
        public = os.getenv('ARBY_PUBLIC_URL', '').rstrip('/')
        local = (os.getenv('ARBY_ENV') == 'development' and not os.getenv('K_SERVICE') and
                 request.host.split(':')[0] == '127.0.0.1' and public.startswith('http://localhost:'))
        return {'local_passkey_url': public if local else None}

    def autofill_binding():
        # The app's CSRF token is unique to this session and rotates at sign-in.
        return hashlib.sha256(session['csrf_token'].encode()).hexdigest()

    def issue(kind, challenge=None, user=None, credential=None, *, autofill=False):
        with file_lock(challenges_path):
            rows = {k:v for k,v in read_json(challenges_path,{}).items() if v['expires']>time.time()}
            nonce = secrets.token_urlsafe(32)
            if len(rows)>2000: raise ValueError('Too many sign-in requests. Try again shortly.')
            rows[nonce] = {'kind':kind, 'expires':time.time()+300, 'user':user.id if user else None,
                           'version':user.auth_version if user else None}
            if challenge is not None:
                rows[nonce]['challenge'] = bytes_to_base64url(challenge)
            if credential is not None:
                rows[nonce]['credential'] = credential
            if autofill:
                # A background options request must not set a cookie. It can
                # finish after a password login or a recovery in another tab.
                rows[nonce]['autofill_for'] = autofill_binding()
            else:
                session['passkey_challenge']=nonce
            write_json(challenges_path,rows)
            return nonce

    def consume(kind, autofill_id=None):
        if autofill_id is not None and (kind != 'login' or not isinstance(autofill_id, str)):
            raise ValueError('This passkey request expired. Start again.')
        nonce = autofill_id if autofill_id is not None else session.pop('passkey_challenge',None)
        with file_lock(challenges_path):
            rows = read_json(challenges_path,{})
            if autofill_id is not None and rows.get(nonce, {}).get('autofill_for') != autofill_binding():
                raise ValueError('This passkey request expired. Start again.')
            row = rows.pop(nonce,None); write_json(challenges_path,rows)
        if not row or row['expires'] < time.time() or row['kind'] != kind:
            raise ValueError('This passkey request expired. Start again.')
        return row

    @bp.get('/settings/security')
    @login_required
    def security_page():
        keys = [dict(id=key,name=row['name'],created=row['created']) for key,row in read_json(keys_path,{}).items() if row['user']==current_user.id]
        from app.web.recovery import recovery_status
        return render_template('security_settings.html',passkeys=keys,recovery_ready=recovery_status(base_dir))

    @bp.post('/api/passkeys/register/options')
    @login_required
    def register_options():
        data=request.get_json() or {}
        if not user_manager.verify_login(current_user.email,data.get('password')): raise ValueError('Enter your current password to add a passkey.')
        _,rp=origin()
        keys = read_json(keys_path,{})
        existing=[PublicKeyCredentialDescriptor(id=base64url_to_bytes(row['credential_id'])) for row in keys.values() if row['user']==current_user.id]
        if len(existing)>=10: raise ValueError('Remove an old passkey before adding more than ten.')
        options=generate_registration_options(rp_id=rp,rp_name='Arby',user_id=current_user.id.encode(),user_name=current_user.email,
            user_display_name=current_user.name,exclude_credentials=existing,
            authenticator_selection=AuthenticatorSelectionCriteria(resident_key=ResidentKeyRequirement.REQUIRED,user_verification=UserVerificationRequirement.REQUIRED))
        issue('register',options.challenge,current_user)
        return jsonify(json.loads(options_to_json(options)))

    @bp.post('/api/passkeys/register/verify')
    @login_required
    def register_verify():
        row=consume('register'); data=request.get_json() or {}; expected,rp=origin()
        if row['user'] != current_user.id or row['version'] != current_user.auth_version: raise ValueError('Your account changed. Start again.')
        try:
            verified=verify_registration_response(credential=data.get('credential'),expected_challenge=base64url_to_bytes(row['challenge']),expected_rp_id=rp,expected_origin=expected,require_user_verification=True)
        except Exception: raise ValueError('Passkey verification failed. Use the same browser and try again.')
        with file_lock(keys_path):
            keys=read_json(keys_path,{}); identifier=hashlib.sha256(verified.credential_id).hexdigest()
            if identifier in keys: raise ValueError('This passkey is already registered.')
            keys[identifier]={'user':current_user.id,'credential_id':bytes_to_base64url(verified.credential_id),'public_key':bytes_to_base64url(verified.credential_public_key),'sign_count':verified.sign_count,'name':str(data.get('name') or 'My passkey')[:80],'created':time.strftime('%Y-%m-%d')}
            write_json(keys_path,keys)
        return jsonify(status='ok')

    # Keep both purposes under the existing passkey rate limits. Their
    # challenges are never interchangeable, even in the same browser.
    @bp.post('/api/passkeys/<any(login,recover):purpose>/options')
    def login_options(purpose):
        _,rp=origin()
        options=generate_authentication_options(rp_id=rp,user_verification=UserVerificationRequirement.REQUIRED)
        data = json.loads(options_to_json(options))
        autofill = purpose == 'login' and (request.get_json(silent=True) or {}).get('autofill') is True
        nonce = issue(purpose,options.challenge,autofill=autofill)
        if autofill:
            data['autofillId'] = nonce
        return jsonify(data)

    @bp.post('/api/passkeys/<any(login,recover):purpose>/verify')
    def login_verify(purpose):
        data=request.get_json() or {}
        row=consume(purpose, data.get('autofillId')); expected,rp=origin()
        credential=data.get('credential',{})
        try: identifier=hashlib.sha256(base64url_to_bytes(credential.get('id',''))).hexdigest()
        except Exception: raise ValueError('This passkey could not be read.')
        with file_lock(keys_path):
            keys=read_json(keys_path,{}); key=keys.get(identifier)
            if not key: raise ValueError('This passkey is not registered with Arby.')
            user=user_manager.get_user(key['user'])
            if not user: raise ValueError('This account is no longer available.')
            try:
                verified=verify_authentication_response(credential=credential,expected_challenge=base64url_to_bytes(row['challenge']),expected_rp_id=rp,expected_origin=expected,
                    credential_public_key=base64url_to_bytes(key['public_key']),credential_current_sign_count=key['sign_count'],require_user_verification=True)
            except Exception: raise ValueError('Passkey verification failed. Try again or sign in with your password.')
            if purpose == 'recover':
                # A discoverable assertion must identify the registered owner.
                handle = credential['response'].get('userHandle')
                if (not verified.user_verified or bytes_to_base64url(verified.credential_id) != key['credential_id']
                        or handle != bytes_to_base64url(user.id.encode())):
                    raise ValueError('Check that you chose your Arby passkey and try again.')
            key['sign_count']=verified.new_sign_count; write_json(keys_path,keys)
        if purpose == 'recover':
            # No login, email link or transferable reset token. Keep the grant
            # in the challenge store, referenced by this browser's signed cookie.
            issue('password_reset', user=user, credential=identifier)
            return jsonify(status='ok', url='/reset-password?passkey=1')
        start_session(user,remember=data.get('remember') is True)
        return jsonify(status='ok',url=safe_next(data.get('next')))

    @bp.post('/settings/security/passkey/remove')
    @login_required
    def remove():
        if not user_manager.verify_login(current_user.email,request.form.get('password')): raise ValueError('Enter your current password to remove a passkey.')
        with file_lock(keys_path):
            keys=read_json(keys_path,{}); key=request.form.get('id')
            if key in keys and keys[key]['user']==current_user.id:
                del keys[key]; write_json(keys_path,keys)
        flash('Passkey removed. Password sign-in is still available.','success')
        return redirect('/settings/security')

    app.register_blueprint(bp)
