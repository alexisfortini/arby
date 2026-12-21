"""Owner-visible configuration checks. Values and user content never leave the service."""
import os
import re
from urllib.parse import urlsplit

from app.core.paths import BETA
from app.web.connectors import catalog_key, instacart_enabled, spoonacular_enabled
from app.web.recovery import recovery_status


def public_contact():
    address = os.environ.get('ARBY_SUPPORT_EMAIL','').strip()
    if not re.fullmatch(r'[a-zA-Z0-9._+-]+@[a-zA-Z0-9.-]+[.][a-zA-Z]{2,63}',address):
        address = ''
    return address, os.environ.get('ARBY_OPERATOR_NAME','').strip()[:150]


def check_setup(base_dir):
    address, operator = public_contact()
    secret = os.environ.get('FLASK_SECRET') or ''
    credential = os.environ.get('ARBY_CREDENTIAL_SECRET') or ''
    origin = urlsplit(os.environ.get('ARBY_PUBLIC_URL',''))
    secure_site = (origin.scheme == 'https' and bool(origin.hostname) and
                   not (origin.username or origin.password or origin.query or origin.fragment) and
                   os.environ.get('ARBY_HTTPS','').lower() in ('true','1'))
    checks = []

    def check(name, ok, ready, issue, *, extra=False):
        checks.append({'title':name, 'ok':bool(ok), 'detail':ready if ok else issue, 'optional':extra})

    check('Public website',secure_site,'HTTPS address and secure cookies enabled.','Set the HTTPS address and enable secure cookies.')
    check('Session secret',len(secret)>=32,'A session secret is configured.','Set a unique, random FLASK_SECRET of at least 32 characters.')
    check('Credential encryption',len(credential)>=32 and secret!=credential,
          'A separate credential secret is configured.','Use a dedicated ARBY_CREDENTIAL_SECRET before connecting live accounts. Plan key rotation first.')
    check('Owner access',os.environ.get('ARBY_OWNER_ID') or os.environ.get('ADMIN_PASSWORD'),
          'An administrator is configured. Verify the account is accessible.','Set an owner account ID or administrator password in the deployment settings.')
    check('Support contact',address and operator,'An operator and email are configured. Check the inbox.',
          'Set ARBY_OPERATOR_NAME and ARBY_SUPPORT_EMAIL to publish support details.')
    check('Recovery email',recovery_status(base_dir),'Sender configured. Test inbox delivery separately.',
          'Connect a sender and check delivery with a test account.')
    check('Release channel',not BETA and os.getenv('ARBY_ENV')=='production',
          'This process is outside the isolated beta.','Local or test environment. Confirm the intended account and data store.')
    check('Recipe catalog',catalog_key() and catalog_key()!='1','Key configured. Confirm commercial rights and attribution.',
          'Originals and public imports available. Catalog access needs a licensed key for release.',extra=True)
    check('Spoonacular',spoonacular_enabled(),'Discovery-only search enabled. Reconfirm partnership and usage terms.',
          'Needs an approved agreement before you enable discovery links.',extra=True)
    check('iPhone passkeys',re.fullmatch(r'[A-Z0-9]{10}\.[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+',os.getenv('ARBY_APPLE_APP_ID','')),
          'App identifier configured. Verify the signed app and domain association.',
          'Configure an Apple app identifier and an associated domain before native passkey testing.',extra=True)
    check('Instacart',instacart_enabled() and os.getenv('INSTACART_ENV')=='production',
          'Production key configured. Verify an approved list handoff.','Copy and store links are available. Partner setup enables shopping pages.',extra=True)
    return checks
