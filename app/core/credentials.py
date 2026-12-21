"""Account-bound encryption for newly connected provider and mail credentials.

An independent master secret can be injected at runtime. The session secret
is the local fallback. Rotating either requires rewrapping the credentials
first, or users must reconnect. No credentials are sent back to a browser.
"""
import base64
import os

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

PREFIX = 'rb1.'
_master = None
_previous_mail_root = None


def configure(session_secret):
    global _master, _previous_mail_root
    root = os.environ.get('ARBY_CREDENTIAL_SECRET', '').strip()
    hosted_beta = os.environ.get('K_SERVICE') and os.environ.get('ARBY_PREVIEW_CHANNEL')
    if hosted_beta and (len(root) < 32 or root == os.environ.get('FLASK_SECRET')):
        raise RuntimeError('Set a separate encryption secret before deploying the beta.')
    value = root or session_secret
    _master = value.encode() if isinstance(value, str) else value
    # A mail connection predating the beta key split is separate from model access.
    # Never use the old session key for AI. Users reconnect those keys explicitly.
    _previous_mail_root = session_secret if hosted_beta else None


def validate_api_key(value, provider):
    if not isinstance(value, str) or not value.isascii() or not value.isprintable() or any(c.isspace() for c in value):
        raise ValueError('Paste one API key without spaces or extra lines.')
    # Catch obvious mistakes without relying on static formats for new credentials.
    for prefix, owner in (('sk-ant-', 'anthropic'), ('sk-', 'openai'), ('xai-', 'xai'),
                          ('AIza', 'google'), ('AQ.', 'google')):
        if value.startswith(prefix):
            if provider != owner:
                raise ValueError('This looks like a key for another provider. Check your selection.')
            break


def _cipher(user_id, purpose, root=None):
    if not _master or not user_id:
        raise ValueError('Credential storage is unavailable. Check the server configuration.')
    domain = os.environ.get('ARBY_PREVIEW_CHANNEL') or 'live'
    info = f'RB/credentials/v1/{domain}/{user_id}/{purpose}'.encode()
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=info).derive(root or _master)
    return Fernet(base64.urlsafe_b64encode(key))


def seal(value, user_id, purpose):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 8192:
        raise ValueError('Enter a valid credential.')
    return PREFIX + _cipher(user_id, purpose).encrypt(value.strip().encode()).decode()


def unlock(value, user_id, purpose):
    if not value or not isinstance(value, str) or not value.startswith(PREFIX):
        return None
    try:
        return _cipher(user_id, purpose).decrypt(value[len(PREFIX):].encode()).decode()
    except (InvalidToken, ValueError):
        if purpose == 'mail' and _previous_mail_root:
            try:
                return _cipher(user_id, purpose, _previous_mail_root).decrypt(value[len(PREFIX):].encode()).decode()
            except (InvalidToken, ValueError):
                pass
        return None
