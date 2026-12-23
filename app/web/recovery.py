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
from flask_login import current_user
from app.core.storage import read_json, write_json, file_lock
from app.web.admin_access import is_admin, is_owner, confirm_admin_password

def mail_cipher():
    from cryptography.fernet import Fernet
    secret=current_app.secret_key
    if isinstance(secret,str): secret=secret.encode()
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(secret+b':recovery-mail').digest()))

def saved_mail_config(base_dir):
    config=read_json(os.path.join(base_dir,'state','recovery_mail.json'),{})
    if config and not config.get('use_environment'):
        return {**config, 'source': 'saved', 'enabled': config.get('enabled', True),
                'username': config.get('username') or config.get('sender', '')}
    return {'sender':os.environ.get('EMAIL_SENDER',''),'password':os.environ.get('EMAIL_PASSWORD',''),
            'username':os.environ.get('SMTP_USERNAME') or os.environ.get('EMAIL_SENDER',''),
            'host':os.environ.get('SMTP_HOST',''),'port':os.environ.get('SMTP_PORT','465'),
            'enabled':config.get('enabled',True),'source':'environment'}

def valid_mailbox(value):
    # Recovery always goes to exactly one bare address, never a display name or list.
    return bool(value and len(value)<=254 and re.fullmatch(
        r"[^\s@,;:<>\[\]()\"\\\x00-\x1f\x7f]+@[A-Za-z0-9.-]+\.[A-Za-z0-9-]+",value))

def valid_smtp(host,port):
    return bool(re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?',host)
                and port in (465,587))

def mail_config(base_dir):
    config=saved_mail_config(base_dir)
    if config.get('password') and config['source']=='saved':
        config['password']=mail_cipher().decrypt(config['password'].encode()).decode()
    config['host']=config.get('host') or 'smtp.gmail.com'
    config['port']=int(config.get('port') or 465)
    if not valid_smtp(config['host'],config['port']):
        raise ValueError('Invalid SMTP configuration.')
    return config

def recovery_url_ready():
    address=os.environ.get('ARBY_PUBLIC_URL','')
    try:
        parsed=urlparse(address)
        if (not parsed.hostname or parsed.port==0 or '@' in parsed.netloc or '?' in address or '#' in address or
                parsed.path not in ('','/') or parsed.params or parsed.query or parsed.fragment or
                any(c.isspace() or c=='\\' for c in address)):
            return False
        return parsed.scheme=='https' or (parsed.scheme=='http' and not os.getenv('K_SERVICE') and
                                          parsed.hostname in ('localhost','127.0.0.1','::1'))
    except ValueError:
        return False

def recovery_status(base_dir):
    try:
        config=mail_config(base_dir)
    except (InvalidToken, ValueError):
        return False
    return bool(config.get('enabled') and valid_mailbox(config.get('sender')) and
                config.get('password') and recovery_url_ready())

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
                    if not valid_mailbox(fields['sender']):
                        raise ValueError('Enter a valid sender email address.')
                    if not valid_smtp(fields['host'],fields['port']):
                        raise ValueError('Enter an SMTP hostname and choose port 465 or 587.')
                    if len(fields['username'])>512 or any(ord(c)<32 for c in fields['username']):
                        raise ValueError('Enter the SMTP username supplied by your email service.')
                with file_lock(path):
                    previous=saved_mail_config(user_manager.base_dir)
                    credential=request.form.get('mail_password','')
                    if len(credential)>4096:
                        raise ValueError('The SMTP credential is too long.')
                    # A saved SMTP secret is scoped to its original connection.
                    # Keep server-managed secrets in the environment for rotation.
                    use_environment=False
                    if credential:
                        encrypted=mail_cipher().encrypt(credential.encode()).decode()
                    else:
                        encrypted=previous.get('password','')
                        if encrypted:
                            if (fields['host'].lower()!=(previous.get('host') or 'smtp.gmail.com').lower()
                                    or str(fields['port'])!=str(previous.get('port') or 465)
                                    or fields['username']!=previous.get('username') or fields['sender']!=previous.get('sender')):
                                raise ValueError('Enter a new SMTP credential when changing the sender or connection.')
                            use_environment=previous['source']=='environment'
                    if fields['enabled'] and not encrypted:
                        raise ValueError('Enter a mailbox app password or an SMTP credential from your email service.')
                    if fields['enabled'] and encrypted and not use_environment:
                        try:
                            mail_cipher().decrypt(encrypted.encode())
                        except InvalidToken:
                            raise ValueError('The saved credential can no longer be unlocked. Enter it again.') from None
                    write_json(path,{'enabled':fields['enabled'],'use_environment':True} if use_environment
                               else {**fields,'password':encrypted})
                flash('Recovery email settings saved.' if fields['enabled'] else 'Recovery email is turned off. Your saved setup is retained.','success')
                return redirect('/admin/recovery-email')
            except ValueError as exc:
                error=str(exc)
        return render_template('admin_recovery_email.html',mail_fields=fields,
                               credential_saved=bool(config.get('password')),connection_checked=config.get('checked_at'),
                               recovery_ready=mail_available(),public_url_ready=recovery_url_ready(),
                               owner_address=current_user.email if is_owner() else None,
                               admin_session=is_admin(),error=error),400 if error else 200

    @app.post('/admin/recovery-email/check')
    def recovery_mail_check():
        if not (is_owner() or is_admin()):
            return redirect(url_for('admin_login'))
        if not confirm_admin_password(user_manager,request.form.get('password')):
            flash('Enter your current owner password or the server administrator password.','error')
            return redirect('/admin/recovery-email')
        path=os.path.join(user_manager.state_dir,'recovery_mail.json')
        delivery=request.form.get('action')=='send-test'
        if delivery and not (is_owner() and valid_mailbox(current_user.email)):
            flash('Sign in as the Arby owner to test delivery.','error')
            return redirect('/admin/recovery-email')
        try:
            config=mail_config(user_manager.base_dir)
            if not config.get('password') or not valid_mailbox(config.get('sender')):
                raise ValueError('Save your SMTP setup first.')
            with open_mail_connection(config) as smtp:
                if delivery:
                    message=EmailMessage()
                    message['From']=config['sender']
                    message['To']=current_user.email
                    message['Subject']='Arby recovery email test'
                    message.set_content('Your Arby recovery sender reached this inbox. Your password is unchanged.')
                    smtp.send_message(message)
            if config['source']=='saved':
                with file_lock(path):
                    saved=read_json(path,{})
                    if saved and config==mail_config(user_manager.base_dir):
                        saved['checked_at']=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
                        write_json(path,saved)
            if delivery:
                flash('The mail service accepted the test. Check your inbox and spam folder.','success')
            else:
                flash('Secure connection and SMTP sign-in succeeded. No email was sent. Inbox delivery has not been verified.','success')
        except InvalidToken:
            flash('The saved credential can no longer be unlocked. Enter it again and save.','error')
        except (OSError,smtplib.SMTPException,ValueError):
            flash('The mail test failed. Check the saved sender, server, port, username and SMTP credential.','error')
        return redirect('/admin/recovery-email')

    @app.route('/forgot-password', methods=['GET', 'POST'])
    def forgot_password():
        ready = mail_available()
        if request.method == 'POST':
            if ready:
                email = request.form.get('email','').strip()
                token = user_manager.create_reset_token(email) if valid_mailbox(email) else None
                if token:
                    config=mail_config(user_manager.base_dir)
                    base = os.environ['ARBY_PUBLIC_URL'].rstrip('/')
                    try:
                        recipient = user_manager.get_user_by_email(email)
                        if not recipient or not valid_mailbox(recipient.email):
                            raise ValueError('Invalid recipient.')
                        message = EmailMessage()
                        message['Subject'] = 'Reset your Arby password'
                        message['From'] = config['sender']
                        message['To'] = recipient.email
                        message.set_content(f'Use this link once within 30 minutes to reset your Arby password.\n\n{base}/reset-password#token={token}\n\nIf you did not request this, you can ignore this email.')
                        with open_mail_connection(config) as smtp:
                            smtp.send_message(message)
                    except (OSError, smtplib.SMTPException, ValueError):
                        app.logger.warning('Password recovery mail could not be delivered. Check SMTP configuration.')
                flash('If you have an account, check your inbox and spam folder. The newest link expires in 30 minutes.', 'success')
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
