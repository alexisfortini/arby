"""Account recovery uses expiring single-use tokens, never existing passwords."""
import os
import smtplib
import base64
import hashlib
import re
import ssl
from datetime import datetime, timezone
from cryptography.fernet import InvalidToken
from email.message import EmailMessage
from urllib.parse import urlparse
from flask import request, render_template, redirect, flash, url_for, current_app
from app.core.storage import read_json, write_json, file_lock
from app.web.admin_access import is_admin, is_owner, confirm_admin_password

def mail_cipher():
    from cryptography.fernet import Fernet
    secret=current_app.secret_key
    if isinstance(secret,str): secret=secret.encode()
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(secret+b':recovery-mail').digest()))

def saved_mail_config(base_dir):
    config=read_json(os.path.join(base_dir,'state','recovery_mail.json'),{})
    if config:
        return {**config, 'source': 'saved', 'enabled': config.get('enabled', True),
                'username': config.get('username') or config.get('sender', '')}
    return {'sender':os.environ.get('EMAIL_SENDER',''),'password':os.environ.get('EMAIL_PASSWORD',''),
            'username':os.environ.get('SMTP_USERNAME') or os.environ.get('EMAIL_SENDER',''),
            'host':os.environ.get('SMTP_HOST',''),'port':os.environ.get('SMTP_PORT','465'),
            'enabled':True,'source':'environment'}

def mail_config(base_dir):
    config=saved_mail_config(base_dir)
    if config.get('password') and config['source']=='saved':
        config['password']=mail_cipher().decrypt(config['password'].encode()).decode()
    config['host']=config.get('host') or 'smtp.gmail.com'
    config['port']=int(config['port'])
    return config

def recovery_url_ready():
    parsed=urlparse(os.environ.get('ARBY_PUBLIC_URL',''))
    return bool(parsed.scheme in ('http','https') and parsed.netloc and not parsed.username and not parsed.password)

def recovery_status(base_dir):
    try:
        config=mail_config(base_dir)
    except (InvalidToken, ValueError):
        return False
    return bool(config.get('enabled') and config.get('sender') and config.get('password') and recovery_url_ready())

def open_mail_connection(config):
    context=ssl.create_default_context()
    smtp=None
    try:
        if config['port']==465:
            smtp=smtplib.SMTP_SSL(config['host'],465,timeout=15,context=context)
        else:
            smtp=smtplib.SMTP(config['host'],587,timeout=15)
            smtp.starttls(context=context)
        smtp.login(config['username'],config['password'])
        return smtp
    except Exception:
        if smtp:
            smtp.close()
        raise

def install_recovery(app, user_manager):
    def mail_available():
        return recovery_status(user_manager.base_dir)

    @app.context_processor
    def recovery_owner():
        return {'recovery_admin':is_owner() or is_admin()}

    @app.route('/admin/recovery-email', methods=['GET','POST'])
    @app.route('/settings/security/mail', methods=['POST'])
    def recovery_mail_settings():
        if not (is_owner() or is_admin()):
            return redirect(url_for('admin_login'))
        error=None
        path=os.path.join(user_manager.state_dir,'recovery_mail.json')
        config=saved_mail_config(user_manager.base_dir)
        fields={key:config.get(key,'') for key in ('sender','username','host','port','enabled')}
        if config.get('password') and not fields['host']:
            fields['host']='smtp.gmail.com'
        if request.method=='POST':
            fields={key:request.form.get(key,'').strip() for key in ('sender','username','host','port')}
            fields['enabled']='enabled' in request.form
            try:
                if not confirm_admin_password(user_manager,request.form.get('password')):
                    raise ValueError('Enter your current owner password or the server administrator password.')
                fields['port']=int(fields['port'] or 465)
                fields['username']=fields['username'] or fields['sender']
                supplied=any(fields[key] for key in ('sender','username','host'))
                if fields['enabled'] or supplied:
                    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',fields['sender']) or len(fields['sender'])>254:
                        raise ValueError('Enter a valid sender email address.')
                    if not re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?',fields['host']) or fields['port'] not in (465,587):
                        raise ValueError('Enter an SMTP hostname and choose port 465 or 587.')
                    if len(fields['username'])>512 or any(ord(c)<32 for c in fields['username']):
                        raise ValueError('Enter the SMTP username supplied by your email service.')
                with file_lock(path):
                    previous=saved_mail_config(user_manager.base_dir)
                    credential=request.form.get('mail_password','')
                    if len(credential)>4096:
                        raise ValueError('The SMTP credential is too long.')
                    if credential:
                        encrypted=mail_cipher().encrypt(credential.encode()).decode()
                    elif previous['source']=='environment' and previous.get('password'):
                        encrypted=mail_cipher().encrypt(previous['password'].encode()).decode()
                    else:
                        encrypted=previous.get('password','')
                    if fields['enabled'] and not encrypted:
                        raise ValueError('Enter a mailbox app password or an SMTP credential from your email service.')
                    if fields['enabled'] and encrypted:
                        try:
                            mail_cipher().decrypt(encrypted.encode())
                        except InvalidToken:
                            raise ValueError('The saved credential can no longer be unlocked. Enter it again.') from None
                    write_json(path,{**fields,'password':encrypted})
                flash('Recovery email settings saved.' if fields['enabled'] else 'Recovery email is turned off. Your saved setup is retained.','success')
                return redirect('/admin/recovery-email')
            except ValueError as exc:
                error=str(exc)
        return render_template('admin_recovery_email.html',mail_fields=fields,
                               credential_saved=bool(config.get('password')),connection_checked=config.get('checked_at'),
                               recovery_ready=mail_available(),public_url_ready=recovery_url_ready(),
                               admin_session=is_admin(),error=error),400 if error else 200

    @app.post('/admin/recovery-email/check')
    def recovery_mail_check():
        if not (is_owner() or is_admin()):
            return redirect(url_for('admin_login'))
        if not confirm_admin_password(user_manager,request.form.get('password')):
            flash('Enter your current owner password or the server administrator password.','error')
            return redirect('/admin/recovery-email')
        path=os.path.join(user_manager.state_dir,'recovery_mail.json')
        try:
            with file_lock(path):
                config=mail_config(user_manager.base_dir)
                if not config.get('password') or not config.get('sender') or config['port'] not in (465,587):
                    raise ValueError('Save your SMTP setup first.')
                with open_mail_connection(config):
                    pass
                saved=read_json(path,{})
                if saved:
                    saved['checked_at']=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
                    write_json(path,saved)
            flash('Secure connection and SMTP sign-in succeeded. No email was sent. Inbox delivery has not been verified.','success')
        except InvalidToken:
            flash('The saved credential can no longer be unlocked. Enter it again and save.','error')
        except (OSError,smtplib.SMTPException,ValueError):
            flash('Could not connect or sign in. Check the saved hostname, port, username, and SMTP credential.','error')
        return redirect('/admin/recovery-email')

    @app.route('/forgot-password', methods=['GET', 'POST'])
    def forgot_password():
        ready = mail_available()
        if request.method == 'POST':
            if ready:
                token = user_manager.create_reset_token(request.form.get('email'))
                if token:
                    config=mail_config(user_manager.base_dir)
                    base = os.environ['ARBY_PUBLIC_URL'].rstrip('/')
                    parsed = urlparse(base)
                    if parsed.scheme not in ('http', 'https') or not parsed.netloc:
                        raise ValueError('The administrator needs to configure the recovery URL.')
                    message = EmailMessage()
                    message['Subject'] = 'Reset your Arby password'
                    message['From'] = config['sender']
                    message['To'] = user_manager.get_user_by_email(request.form.get('email')).email
                    message.set_content(f'Reset your Arby password using this single-use link (expires in 30 minutes):\n\n{base}/reset-password#token={token}\n\nIf you did not request this, ignore this email.')
                    try:
                        with open_mail_connection(config) as smtp:
                            smtp.send_message(message)
                    except (OSError, smtplib.SMTPException):
                        app.logger.warning('Password recovery mail could not be delivered. Check SMTP configuration.')
                flash('If an account matches that address, a recovery link will arrive shortly. If it does not arrive, contact your Arby administrator.', 'success')
            else:
                flash('Email recovery is not configured on this server. Ask the administrator for a one-time recovery link.', 'info')
            return redirect(url_for('forgot_password'))
        return render_template('recovery.html', email_ready=ready, reset=False)

    @app.route('/reset-password', methods=['GET', 'POST'])
    def reset_password():
        if request.args.get('passkey') == '1':
            from app.web.passkeys import recover_with_passkey
            user, error = recover_with_passkey(user_manager)
            if error:
                flash(error, 'error')
                if not user:
                    return redirect(url_for('forgot_password'))
            elif request.method == 'POST':
                flash('Password updated. Sign in with your new password. Previous sessions have been signed out.', 'success')
                return redirect(url_for('login'))
            return render_template('recovery.html', reset=True, passkey_user=user)
        token = request.form.get('token') if request.method == 'POST' else request.args.get('token', '')
        if request.method == 'GET' and not token:
            # The browser copies the fragment into a hidden POST field. Keep
            # accepting previously sent query links until their tokens expire.
            return render_template('recovery.html', reset=True, token='')
        user, error = user_manager.reset_password(token)
        if error:
            flash(error, 'error')
            return redirect(url_for('forgot_password'))
        if request.method == 'POST':
            password = request.form.get('password', '')
            if password != request.form.get('confirm_password'):
                flash('The passwords do not match.', 'error')
            else:
                _, error = user_manager.reset_password(token, password)
                if not error:
                    flash('Password updated. Sign in with your new password. Previous sessions have been signed out.', 'success')
                    return redirect(url_for('login'))
                flash(error, 'error')
        return render_template('recovery.html', reset=True, token=token)
