"""Real Flask routes with isolated, in-memory documents; no live account or AI calls."""
import contextlib
import importlib
import json
import hashlib
import os
import tempfile
import unittest
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from werkzeug.security import generate_password_hash

from app.core import document_store, storage
from app.core.model_manager import ModelManager


class SignInTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stack = contextlib.ExitStack()
        test_root = Path(__file__).resolve().parent
        cls.temp = cls.stack.enter_context(tempfile.TemporaryDirectory(dir=test_root, prefix='.signin-'))
        assert Path(cls.temp).resolve().parent == test_root
        cls.docs = {}
        cls.loads = Counter()
        cls.stack.enter_context(patch.dict(os.environ, {
            'FLASK_SECRET': 'isolated-session-regression-key', 'ARBY_HTTPS': 'true',
            'ARBY_ALLOW_ENV_KEYS': 'false', 'ARBY_STATE_BUCKET': '', 'ARBY_MIGRATING': 'false',
            'ARBY_PUBLIC_URL': 'https://localhost',
            'ARBY_ENV': 'development', 'ARBY_LOCAL_HOME': cls.temp, 'K_SERVICE': '',
        }))

        def load(name):
            cls.loads[name] += 1
            version, content = cls.docs.get(name, (None, None))
            return version, content, None

        def commit(work):
            if work.failed:
                return
            for name, content in work.pending.items():
                old = cls.docs.get(name, (0, None))[0] or 0
                cls.docs[name] = (old + 1, content)

        # Resolve logical names relative to the disposable kitchen. The checkout
        # itself may sit inside another directory named state.
        cls.stack.enter_context(patch.object(document_store, 'ROOT', Path(cls.temp) / 'state'))
        cls.stack.enter_context(patch.object(document_store, 'load', load))
        cls.stack.enter_context(patch.object(document_store.UnitOfWork, 'commit', commit))
        cls.stack.enter_context(patch.object(storage, '_legacy_read_text', return_value=None))
        cls.stack.enter_context(patch.object(storage, '_legacy_lock', lambda path: contextlib.nullcontext()))
        cls.server = importlib.import_module('app.web.server')
        cls.stack.enter_context(patch.object(cls.server, 'base_dir', cls.temp))
        cls.server.app.config.update(TESTING=True)
        cls.password = 'a disposable test passphrase'
        cls.user = {'id': 'session-fixture', 'name': 'Fixture', 'email': 'fixture@example.test',
                    'password_hash': generate_password_hash(cls.password), 'auth_version': 0}

    @classmethod
    def tearDownClass(cls):
        document_store.end_request_reads()
        cls.stack.close()

    def setUp(self):
        document_store.end_request_reads()
        self.docs.clear()
        self.docs['users.json'] = (1, json.dumps([self.user]))
        self.loads.clear()
        self.client = self.server.app.test_client()

    def post(self, url, data=None, client=None):
        client = client or self.client
        client.get('/login', base_url='https://localhost')
        with client.session_transaction() as saved:
            token = saved['csrf_token']
        return client.post(url, data={'csrf_token': token, **(data or {})}, base_url='https://localhost')

    def login(self, remember=True, client=None, **fields):
        data = {'email': self.user['email'], 'password': self.password, **fields}
        if remember:
            data['remember'] = 'on'
        return self.post('/login', data, client)

    def test_autofill_cannot_overwrite_a_password_sign_in_in_flight(self):
        self.client.get('/login', base_url='https://localhost')
        with self.client.session_transaction() as saved:
            csrf = saved['csrf_token']
        response = self.client.post('/api/passkeys/login/options', json={'autofill': True},
                                    headers={'X-CSRF-Token': csrf}, base_url='https://localhost')
        self.assertEqual(response.status_code, 200)
        self.assertFalse('Set-Cookie' in response.headers)

    def test_credential_manager_icons_work_without_starting_a_login_session(self):
        self.client.get('/login', base_url='https://localhost')
        assets = Path(self.server.app.static_folder)
        for icon in ('apple-touch-icon.png', 'apple-touch-icon-precomposed.png', 'favicon.ico'):
            with self.subTest(icon=icon), self.client.get('/' + icon, base_url='https://localhost') as response:
                self.assertEqual(response.status_code, 200)
                self.assertFalse('Set-Cookie' in response.headers)
                if icon.endswith('.ico'):
                    self.assertEqual(response.mimetype, 'image/x-icon')
                    self.assertEqual(response.data[22:], (assets / 'rb-192.png').read_bytes())
                else:
                    self.assertEqual(response.mimetype, 'image/png')
                    self.assertEqual(response.data, (assets / 'rb-180.png').read_bytes())

    def test_password_login_renders_the_real_homepage_with_bounded_reads(self):
        response = self.login()
        self.assertEqual(response.status_code, 302)
        self.loads.clear()
        response = self.client.get('/', base_url='https://localhost')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'id="heroQuote"', response.data)
        self.assertNotIn(b'What sounds <em>good?', response.data)
        self.assertIn(b'data-open="homePreferences"', response.data)
        self.assertIn(b'aria-label="Preferences"', response.data)
        self.assertIn(b'id="long_term_preferences"', response.data)
        self.assertIn(b'href="/cooking"', response.data)
        self.assertNotIn(b'href="/ideas" aria-label="Preferences"', response.data)
        self.assertIn(b'aria-label="Quick actions"', response.data)
        self.assertIn(b'id="chatComposer"', response.data)
        self.assertIn(b'class="chef-produce"', response.data)
        self.assertIn(b'<use href="#produce-orange"', response.data)
        self.assertNotIn(b'id="resumeChat"', response.data)
        self.assertIn(b'class="model-picker"', response.data)
        self.assertIn(b'id="askHistory"', response.data)
        self.assertNotIn(b'id="shuffleActions"', response.data)
        self.assertNotIn(b'id="voiceSheet"', response.data)
        self.assertIn(b'id="voiceRoom"', response.data)
        self.assertFalse(any('conversations' in path for path in self.loads))
        self.assertNotIn(b'Hello, Chef.', response.data)
        self.assertLessEqual(sum(self.loads.values()), 15, dict(self.loads))
        self.assertEqual(self.loads['users/session-fixture/model_config.json'], 1)

    def test_home_servings_only_patches_the_two_personal_defaults(self):
        self.login()
        path = 'users/session-fixture/preferences.json'
        before = {'long_term_preferences': 'Ginger', 'household_size': 3,
                  'data_context': {'use_inventory': False}}
        self.docs[path] = (1, json.dumps(before))
        self.client.get('/', base_url='https://localhost')
        with self.client.session_transaction() as saved:
            token = saved['csrf_token']

        def save(payload):
            return self.client.post('/settings/kitchen', json=payload,
                                    headers={'X-CSRF-Token': token}, base_url='https://localhost')

        changes = {'default_servings': 1.25, 'scale_suggestions': True}
        for invalid in ({'default_servings': True}, {'default_servings': 0}, {'default_servings': 101},
                        {'default_servings': 1.3}, {'scale_suggestions': 'no'}, {'household_size': 9}):
            self.assertEqual(save({**changes, **invalid}).status_code, 400)
        self.assertEqual(json.loads(self.docs[path][1]), before)
        self.assertEqual(save(changes).get_json(), changes)
        self.assertEqual(json.loads(self.docs[path][1]), {**before, **changes})

    def test_remember_and_session_cookies_expire_in_90_days(self):
        self.login()
        for name in ('remember_token', 'session'):
            cookie = self.client.get_cookie(name)
            self.assertIsNotNone(cookie)
            self.assertTrue(cookie.secure)
            self.assertTrue(cookie.http_only)
            self.assertEqual(cookie.same_site, 'Lax')
            remaining = cookie.expires - datetime.now(timezone.utc)
            self.assertLess(abs(remaining.total_seconds() - timedelta(days=90).total_seconds()), 10)

    def test_remember_restores_login_after_browser_session_is_lost(self):
        self.login()
        expires = self.client.get_cookie('remember_token').expires
        self.client.delete_cookie('session')
        response = self.client.get('/', base_url='https://localhost')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get_cookie('remember_token').expires, expires)
        with self.client.session_transaction() as saved:
            self.assertTrue(saved['remember_me'])

    def test_switching_networks_keeps_the_remembered_user_signed_in(self):
        self.login()
        response = self.client.get('/', base_url='https://localhost', environ_overrides={'REMOTE_ADDR':'192.0.2.40'})
        self.assertEqual(response.status_code, 200)

    def test_passkey_sign_in_honors_the_remember_checkbox(self):
        from webauthn.helpers import bytes_to_base64url
        credential_id = bytes_to_base64url(b'isolated-fixture-credential')
        key_id = hashlib.sha256(b'isolated-fixture-credential').hexdigest()
        self.docs['passkeys.json'] = (1, json.dumps({key_id:{'user':self.user['id'],
            'public_key':bytes_to_base64url(b'fixture-public-key'),'sign_count':0}}))
        for remember in (True, False):
            client = self.server.app.test_client()
            client.get('/login', base_url='https://localhost')
            with client.session_transaction() as saved:
                token = saved['csrf_token']
            headers = {'X-CSRF-Token':token}
            options = client.post('/api/passkeys/login/options', json={}, headers=headers, base_url='https://localhost')
            self.assertEqual(options.status_code, 200)
            # Device cryptography is a library concern; exercise the real route's session policy.
            with patch('app.web.passkeys.verify_authentication_response', return_value=SimpleNamespace(new_sign_count=1)):
                response = client.post('/api/passkeys/login/verify', json={'credential':{'id':credential_id},
                    'remember':remember,'next':'/calendar'}, headers=headers, base_url='https://localhost')
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json['url'], '/calendar')
            self.assertEqual(client.get_cookie('remember_token') is not None, remember)

    def test_unchecked_remember_is_a_session_only_login(self):
        self.login(remember=False)
        self.assertIsNone(self.client.get_cookie('remember_token'))
        self.assertIsNone(self.client.get_cookie('session').expires)
        self.client.delete_cookie('session')
        self.assertEqual(self.client.get('/', base_url='https://localhost').status_code, 302)

    def test_unchecking_remember_clears_a_previous_persistent_cookie(self):
        self.login()
        self.login(remember=False)
        self.assertIsNone(self.client.get_cookie('remember_token'))
        self.client.delete_cookie('session')
        self.assertEqual(self.client.get('/', base_url='https://localhost').status_code, 302)

    def test_logout_removes_both_cookies_and_does_not_sign_back_in(self):
        self.login()
        self.assertEqual(self.post('/logout').status_code, 302)
        self.assertIsNone(self.client.get_cookie('remember_token'))
        self.assertIsNone(self.client.get_cookie('session'))
        self.assertEqual(self.client.get('/', base_url='https://localhost').status_code, 302)

    def test_account_revocation_invalidates_saved_cookies_on_next_request(self):
        self.login()
        self.docs['users.json'] = (2, json.dumps([{**self.user, 'auth_version': 1}]))
        self.assertEqual(self.client.get('/', base_url='https://localhost').status_code, 302)
        self.client.delete_cookie('session')
        self.assertEqual(self.client.get('/', base_url='https://localhost').status_code, 302)

    def test_wrong_password_keeps_remember_choice_and_redirect_target(self):
        response = self.login(password='wrong password', next='/admin/recovery-email')
        self.assertIn(b'Invalid email or password', response.data)
        self.assertIn(b'value="/admin/recovery-email"', response.data)
        self.assertIn(b'id="remember" checked', response.data)
        self.assertIsNone(self.client.get_cookie('remember_token'))

    def test_external_redirect_is_rejected(self):
        self.assertEqual(self.login(next='https://example.test').location, '/')

    def test_model_selector_reads_configuration_once(self):
        manager = ModelManager(user_id='session-fixture', user_keys={})
        with patch.object(manager, 'load_config', return_value={}) as load_config:
            self.assertGreater(len(manager.get_available_models()), 10)
        self.assertEqual(load_config.call_count, 1)

    def test_request_read_cache_expires_and_commits_invalidate_it(self):
        self.docs['probe.json'] = (1, 'old')
        document_store.begin_request_reads()
        self.assertEqual(document_store.read('probe.json', lambda: None), 'old')
        self.assertEqual(document_store.read('probe.json', lambda: None), 'old')
        self.assertEqual(self.loads['probe.json'], 1)
        document_store.write('probe.json', 'new')
        self.assertEqual(document_store.read('probe.json', lambda: None), 'new')
        document_store.end_request_reads()
        self.docs['probe.json'] = (3, 'changed elsewhere')
        document_store.begin_request_reads()
        self.assertEqual(document_store.read('probe.json', lambda: None), 'changed elsewhere')

    def test_ios_native_redesign_chrome_and_screens(self):
        for route in ('/login', '/register'):
            response = self.client.get(route, base_url='https://localhost')
            self.assertEqual(response.status_code, 200)
            self.assertIn(b'viewport-fit=cover', response.data)
            self.assertIn(b'<meta name="color-scheme" content="light dark">', response.data)
            self.assertIn(b'ios-ui.js', response.data)
            self.assertIn(b'autocapitalize="none"', response.data)
            self.assertNotIn(b'unpkg.com/lucide', response.data)
            self.assertNotIn(b'fonts.googleapis.com', response.data)

        self.login()
        routes = ('/', '/calendar', '/pantry', '/library', '/ideas', '/settings',
                  '/plan/grocery', '/plan/view', '/plan/cook', '/cooking')
        for route in routes:
            response = self.client.get(route, base_url='https://localhost')
            self.assertEqual(response.status_code, 200, route)
            self.assertIn(b'ios-navbar', response.data, route)
            self.assertIn(b'sidebar-tools', response.data, route)
            self.assertNotIn(b'class="ios-tab-bar"', response.data, route)
            self.assertIn(b'ios-large-title', response.data, route)
            self.assertIn(b'ios-sheet', response.data, route)
            self.assertNotIn(b'unpkg.com/lucide', response.data, route)

        for grouped_route in ('/', '/pantry', '/ideas'):
            response = self.client.get(grouped_route, base_url='https://localhost')
            self.assertIn(b'ios-grouped-list', response.data, grouped_route)

        for sub_route in ('/settings', '/settings?tab=connections', '/ideas', '/plan/view'):
            response = self.client.get(sub_route, base_url='https://localhost')
            self.assertIn(b'close-tool', response.data, sub_route)
            if sub_route in ('/settings?tab=connections', '/plan/view'):
                self.assertIn(b'ios-back-button', response.data, sub_route)
        pantry = self.client.get('/pantry', base_url='https://localhost')
        self.assertIn(b'href="/pantry" aria-current="page"', pantry.data)
        self.assertNotIn(b'href="/plan/grocery" aria-current="page"', pantry.data)

        for cooking in ('/cooking', '/plan/cook'):
            response = self.client.get(cooking, base_url='https://localhost')
            self.assertIn(b'href="/cooking" aria-current="page"', response.data)
            self.assertNotIn(b'ios-back-button', response.data)
        shopping = self.client.get('/plan/grocery', base_url='https://localhost')
        self.assertIn(b'href="/plan/grocery" aria-current="page"', shopping.data)
        self.assertNotIn(b'ios-back-button', shopping.data)


class DocumentNamesTests(unittest.TestCase):
    def test_logical_document_names_never_stat_the_media_mount(self):
        with patch.object(Path, 'resolve', side_effect=AssertionError('Unexpected filesystem lookup')):
            name = document_store.name_for(document_store.ROOT / 'users' / 'fixture' / 'preferences.json')
            self.assertEqual(name, 'users/fixture/preferences.json')
            self.assertIsNone(document_store.name_for(document_store.ROOT / '..' / 'outside.json'))


if __name__ == '__main__':
    unittest.main()
