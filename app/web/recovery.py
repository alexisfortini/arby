"""Account recovery uses expiring single-use tokens, never existing passwords."""
import os
import smtplib
import base64
import hashlib
import re
import ssl
from email.message import EmailMessage
from urllib.parse import urlparse
from flask import request, render_template, redirect, flash, url_for, current_app, abort
from flask_login import current_user, login_required
from app.core.storage import read_json, write_json

def mail_cipher():
    from cryptography.fernet import Fernet
    secret=current_app.secret_key
    if isinstance(secret,str): secret=secret.encode()
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(secret+b':recovery-mail').digest()))

def mail_config(base_dir):
    config=read_json(os.path.join(base_dir,'state','recovery_mail.json'),{})
    if config.get('password'):
        config['password']=mail_cipher().decrypt(config['password'].encode()).decode()
        return config
    return {'sender':os.environ.get('EMAIL_SENDER'),'password':os.environ.get('EMAIL_PASSWORD'),
            'host':os.environ.get('SMTP_HOST','smtp.gmail.com'),'port':int(os.environ.get('SMTP_PORT','465'))}

def recovery_status(base_dir):
    parsed=urlparse(os.environ.get('ARBY_PUBLIC_URL',''))
    config=mail_config(base_dir)
    return bool(config.get('sender') and config.get('password') and parsed.scheme in ('http','https') and parsed.netloc and not parsed.username and not parsed.password)

def install_recovery(app, user_manager):
    def mail_available():
        return recovery_status(user_manager.base_dir)

    @app.context_processor
    def recovery_owner():
        return {'recovery_admin':current_user.is_authenticated and current_user.id == os.environ.get('ARBY_OWNER_ID')}

    @app.route('/settings/security/mail', methods=['POST'])
    @login_required
    def recovery_mail_settings():
        if current_user.id != os.environ.get('ARBY_OWNER_ID'): abort(403)
        if not user_manager.verify_login(current_user.email,request.form.get('password')): raise ValueError('Enter your current Arby password.')
        sender=request.form.get('sender','').strip(); host=request.form.get('host','').strip(); port=int(request.form.get('port',465))
        if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',sender) or not re.fullmatch(r'[A-Za-z0-9.-]+',host) or port not in (465,587): raise ValueError('Enter a sender email, SMTP hostname, and port 465 or 587.')
        path=os.path.join(user_manager.state_dir,'recovery_mail.json'); previous=read_json(path,{})
        credential=request.form.get('mail_password','')
        if not credential and not previous.get('password'): raise ValueError('Enter a mailbox app password or SMTP key.')
        password=mail_cipher().encrypt(credential.encode()).decode() if credential else previous['password']
        write_json(path,{'sender':sender,'host':host,'port':port,'password':password})
        flash('Recovery mailbox saved. Users can request a link from Forgot password.','success')
        return redirect('/settings/security')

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
                    message.set_content(f'Reset your Arby password using this single-use link (expires in 30 minutes):\n\n{base}/reset-password?token={token}\n\nIf you did not request this, ignore this email.')
                    try:
                        smtp_class=smtplib.SMTP_SSL if config['port']==465 else smtplib.SMTP
                        with smtp_class(config['host'], config['port'], timeout=15) as smtp:
                            if config['port']==587: smtp.starttls(context=ssl.create_default_context())
                            smtp.login(config['sender'], config['password'])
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
        token = request.form.get('token') if request.method == 'POST' else request.args.get('token', '')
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
