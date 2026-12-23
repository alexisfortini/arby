"""Password recovery on a disposable kitchen. Mock only the device assertion."""
import hashlib
import os
from types import SimpleNamespace
from unittest.mock import patch

from webauthn.helpers import bytes_to_base64url
from app.core import storage

if __package__:
    from .rb_database import KitchenTestCase
else:
    from rb_database import KitchenTestCase


class PasskeyRecoveryTests(KitchenTestCase):
    def setUp(self):
        super().setUp()
        self.owner = self.register()
        self.visitor = self.app.test_client()
        self.get('/forgot-password', self.visitor)
        self.key = b'fixture-credential'
        self.key_id = hashlib.sha256(self.key).hexdigest()
        self.keys = self.state / 'passkeys.json'
        self.challenges = self.state / 'passkey_challenges.json'
        self.handle = bytes_to_base64url(self.owner.encode())
        self.credential = {'id': bytes_to_base64url(self.key), 'response': {'userHandle': self.handle}}
        storage.write_json(self.keys, {self.key_id: {
            'credential_id': self.credential['id'], 'user': self.owner,
            'public_key': bytes_to_base64url(b'fixture-public-key'), 'sign_count': 0,
        }})
        self.verified = SimpleNamespace(new_sign_count=1, credential_id=self.key, user_verified=True)
        self.path = '/reset-password?passkey=1'
        self.form = {'account': self.owner, 'password': 'new-passphrase-for-testing',
                     'confirm_password': 'new-passphrase-for-testing'}

    def approve(self):
        options = self.api('/api/passkeys/recover/options', {}, self.visitor)
        self.assertEqual(options['userVerification'], 'required')
        self.assertNotIn(self.owner, str(options))
        with patch('app.web.passkeys.verify_authentication_response', return_value=self.verified) as verify:
            result = self.api('/api/passkeys/recover/verify', {
                'credential': self.credential, 'remember': True, 'next': '/calendar',
            }, self.visitor)
        self.assertEqual(result, {'status': 'ok', 'url': self.path})
        self.assertTrue(verify.call_args.kwargs['require_user_verification'])
        self.assertEqual(verify.call_args.kwargs['expected_origin'], self.origin)
        self.assertEqual(verify.call_args.kwargs['expected_rp_id'], 'localhost')
        self.assertEqual(bytes_to_base64url(verify.call_args.kwargs['expected_challenge']), options['challenge'])
        self.assertEqual(storage.read_json(self.keys, {})[self.key_id]['sign_count'], 1)

    def test_new_verification_only_allows_reset_without_smtp_and_signs_out_existing_sessions(self):
        with patch.dict(os.environ, {'EMAIL_SENDER': '', 'EMAIL_PASSWORD': ''}):
            page = self.get('/forgot-password', self.visitor)
            self.assertIn(b'Reset with a passkey', page.data)
            self.assertNotIn(b'Send recovery link', page.data)
        self.assertEqual(self.get(self.path, self.client).location, '/forgot-password')
        self.assertEqual(self.post(self.path, form=self.form, client=self.visitor).location, '/forgot-password')
        manager = self.server.user_manager
        old_link = manager.create_reset_token(self.email)
        self.approve()
        self.assertEqual(self.get('/api/session', self.visitor).status_code, 401)
        self.assertIsNone(self.visitor.get_cookie('remember_token'))
        page = self.get(self.path, self.visitor)
        self.assertEqual(page.status_code, 200)
        self.assertIn(self.email.encode(), page.data)
        self.assertNotIn(b'name="token"', page.data)
        self.assertEqual(page.headers['Cache-Control'], 'no-store')
        self.assertEqual(page.headers['Referrer-Policy'], 'no-referrer')
        self.assertEqual(self.get(self.path, self.client).location, '/forgot-password')
        for changes in ({'password': 'short', 'confirm_password': 'short'}, {'confirm_password': 'different'}):
            response = self.post(self.path, form={**self.form, **changes}, client=self.visitor)
            self.assertEqual(response.status_code, 200)
            self.assertIsNotNone(manager.verify_login(self.email, self.password))
        old_cookie = self.visitor.get_cookie('session').value
        response = self.post(self.path, form=self.form, client=self.visitor)
        self.assertEqual(response.location, '/login')
        self.assertEqual(self.get('/api/session', self.visitor).status_code, 401)
        self.assertEqual(self.get('/').location, '/login')
        self.assertIsNone(manager.verify_login(self.email, self.password))
        self.assertEqual(manager.verify_login(self.email, self.form['password']).id, self.owner)
        self.assertIsNotNone(manager.reset_password(old_link)[1])
        self.visitor.set_cookie('session', old_cookie)
        self.assertEqual(self.post(self.path, form=self.form, client=self.visitor).location, '/forgot-password')

    def test_verification_is_single_use_and_specific_to_recovery(self):
        for intent, wrong_intent in (('login', 'recover'), ('recover', 'login')):
            self.api(f'/api/passkeys/{intent}/options', {}, self.visitor)
            with patch('app.web.passkeys.verify_authentication_response', return_value=self.verified) as verify:
                for purpose in (wrong_intent, intent):
                    result = self.post(f'/api/passkeys/{purpose}/verify', {'credential': self.credential}, client=self.visitor)
                    self.assertEqual(result.status_code, 400)
                verify.assert_not_called()
        self.assertEqual(self.get(self.path, self.visitor).location, '/forgot-password')
        self.assertEqual(self.get('/api/session', self.visitor).status_code, 401)

    def test_autofill_does_not_replace_recovery_or_manual_sign_in(self):
        self.approve()
        response = self.post('/api/passkeys/login/options', {'autofill': True}, client=self.visitor)
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('Set-Cookie', response.headers)
        self.assertIn(self.email.encode(), self.get(self.path, self.visitor).data)
        manual = self.api('/api/passkeys/login/options', {}, self.visitor)
        self.api('/api/passkeys/login/options', {'autofill': True}, self.visitor)
        with patch('app.web.passkeys.verify_authentication_response', return_value=self.verified) as verify:
            self.api('/api/passkeys/login/verify', {'credential': self.credential}, self.visitor)
        self.assertEqual(bytes_to_base64url(verify.call_args.kwargs['expected_challenge']), manual['challenge'])

    def test_autofill_challenge_is_bound_to_browser_and_purpose_and_single_use(self):
        self.assertIn(b'autocomplete="username webauthn"', self.get('/login', self.visitor).data)
        self.assertNotIn(b'webauthn', self.get('/register', self.visitor).data)
        options = self.api('/api/passkeys/login/options', {'autofill': True}, self.visitor)
        data = {'autofillId': options['autofillId'], 'credential': self.credential, 'next': '/pantry'}
        old_cookie = self.visitor.get_cookie('session').value
        with patch('app.web.passkeys.verify_authentication_response', return_value=self.verified) as verify:
            path = '/api/passkeys/login/verify'
            self.assertEqual(self.post(path, data, client=self.client).status_code, 400)
            self.assertEqual(self.post('/api/passkeys/recover/verify', data, client=self.visitor).status_code, 400)
            verify.assert_not_called()
            self.assertEqual(self.api(path, data, self.visitor)['url'], '/pantry')
            self.assertEqual(bytes_to_base64url(verify.call_args.kwargs['expected_challenge']), options['challenge'])
            self.visitor.set_cookie('session', old_cookie)
            self.assertEqual(self.post(path, data, client=self.visitor).status_code, 400)
            verify.assert_called_once()

    def test_wrong_or_missing_handle_failed_verification_and_wrong_key_do_not_authorize(self):
        for handle, verified, key in ((None, True, self.key), ('different', True, self.key),
                                      (self.handle, False, self.key), (self.handle, True, b'other')):
            self.api('/api/passkeys/recover/options', {}, self.visitor)
            self.credential['response'] = {'userHandle': handle}
            self.verified.user_verified = verified
            self.verified.credential_id = key
            with patch('app.web.passkeys.verify_authentication_response', return_value=self.verified):
                result = self.post('/api/passkeys/recover/verify', {'credential': self.credential}, client=self.visitor)
                self.assertEqual(result.status_code, 400)
            self.assertEqual(self.get(self.path, self.visitor).location, '/forgot-password')
        self.assertEqual(storage.read_json(self.keys, {})[self.key_id]['sign_count'], 0)

    def test_rechecks_account_credential_and_expiry_at_save(self):
        for change in ('expired', 'other account', 'older version', 'removed'):
            self.approve()
            form = self.form.copy()
            if change == 'expired':
                with self.visitor.session_transaction() as session:
                    nonce = session['passkey_challenge']
                rows = storage.read_json(self.challenges, {})
                rows[nonce]['expires'] = 0
                storage.write_json(self.challenges, rows)
            elif change == 'other account':
                form['account'] = 'another-account'
            elif change == 'older version':
                self.server.user_manager.revoke_sessions(self.owner)
            elif change == 'removed':
                storage.write_json(self.keys, {})
            response = self.post(self.path, form=form, client=self.visitor)
            self.assertEqual(response.location, '/forgot-password')
            self.assertIsNotNone(self.server.user_manager.verify_login(self.email, self.password))

    def test_anonymous_calls_require_csrf_and_are_rate_limited(self):
        path = '/api/passkeys/recover/options'
        self.assertEqual(self.visitor.post(path, json={}, base_url=self.origin).status_code, 400)
        for _ in range(15):
            self.api(path, {}, self.visitor)
        self.assertEqual(self.post(path, {}, client=self.visitor).status_code, 429)
