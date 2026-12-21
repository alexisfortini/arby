"""A real Flask app and a disposable SQLite home. No customer data or provider calls."""
import contextlib
import importlib
import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
import uuid
from unittest.mock import patch

from app.core import credentials, document_store, paths, storage, trial


class KitchenTestCase(unittest.TestCase):
    origin = 'https://localhost'
    password = 'test-kitchen-password'
    day = '2027-03-21'

    @classmethod
    def setUpClass(cls):
        stack = contextlib.ExitStack()
        cls.addClassCleanup(stack.close)
        cls.home = Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        cls.state = cls.home / 'state'
        if paths.BETA or paths.PROJECT == cls.home:
            raise RuntimeError('Only disposable local kitchens can be used for this test.')
        stack.enter_context(patch.dict(os.environ, {
            'ARBY_DATABASE': 'sqlite', 'ARBY_ENV': 'development',
            'ARBY_LOCAL_HOME': str(cls.home), 'ARBY_STATE_BUCKET': '', 'K_SERVICE': '',
            'FLASK_SECRET': 'isolated-kitchen-test', 'ARBY_CREDENTIAL_SECRET': '',
            'ARBY_PUBLIC_URL': cls.origin, 'ARBY_HTTPS': 'true', 'ARBY_MIGRATING': 'false',
            'REGISTRATION_SECRET': '', 'ARBY_ALLOW_ENV_KEYS': 'false',
            'ARBY_OWNER_ID': '', 'ADMIN_PASSWORD': 'test-admin-only',
            'INSTACART_API_KEY': '', 'THEMEALDB_API_KEY': '', 'SPOONACULAR_API_KEY': '',
        }))
        stack.enter_context(patch.object(document_store, 'ROOT', cls.state))
        stack.enter_context(patch.object(credentials, '_master', None))
        stack.enter_context(patch.object(trial, '_sessions', {}))
        if paths.data_home() != cls.home:
            raise RuntimeError('The test app is missing its isolated home.')
        import app.web
        old = sys.modules.pop('app.web.server', None)

        def restore_module():
            document_store.end_request_reads()
            if old is None:
                sys.modules.pop('app.web.server', None)
                if hasattr(app.web, 'server'):
                    del app.web.server
            else:
                sys.modules['app.web.server'] = old
                app.web.server = old

        stack.callback(restore_module)
        cls.server = importlib.import_module('app.web.server')
        assert Path(cls.server.base_dir) == cls.home
        assert Path(cls.server.user_manager.state_dir) == cls.state
        assert document_store.backend() == 'sqlite'
        cls.app = cls.server.app
        cls.app.config.update(TESTING=True)

    def setUp(self):
        document_store.end_request_reads()
        storage.write_json(self.state / 'security_attempts.json', {})
        self.client = self.app.test_client()
        self.email = f'{uuid.uuid4().hex}@example.test'
        self.assertEqual(self.get('/login').status_code, 200)

    def get(self, url, client=None):
        return (client or self.client).get(url, base_url=self.origin)

    def post(self, url, body=None, *, form=None, client=None):
        client = client or self.client
        with client.session_transaction() as session:
            token = session.get('csrf_token')
        if not token:
            self.get('/', client)
            with client.session_transaction() as session:
                token = session['csrf_token']
        args = {'json': body if body is not None else {}} if form is None else {'data': form}
        return client.post(url, base_url=self.origin, headers={'X-CSRF-Token': token}, **args)

    def api(self, url, body=None, client=None):
        response = self.post(url, body, client=client)
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True)[:180])
        return response.get_json()

    def guest(self, client=None):
        from unittest.mock import patch
        with patch.dict(self.app.config, LEGACY_TRIAL_FIXTURE=True):
            return self.api('/try', {'next': '//example.test'}, client=client)['id']

    def register(self, client=None, email=None):
        email = email or self.email
        response = self.post('/register', form={'email': email, 'password': self.password,
                            'name': 'Kitchen tester', 'remember': 'on'}, client=client)
        self.assertEqual(response.status_code, 302, response.get_data(as_text=True)[:180])
        self.assertEqual(response.location, '/')
        self.assertEqual(self.get('/', client).status_code, 200)
        return self.server.user_manager.get_user_by_email(email).id

    def export(self, client=None):
        response = self.get('/settings/export', client)
        self.assertEqual(response.status_code, 200)
        return response.get_json()

    def calendar(self, client=None):
        return self.export(client)['data']['calendar.json'] or {}

    def add(self, name='Mint tea', day=None, **extra):
        return self.api('/api/kitchen/entry', {'name': name, 'date': day or self.day, **extra})

    def preview(self, snapshot):
        source = io.BytesIO(json.dumps(snapshot).encode())
        response = self.post('/settings/backups', form={'action': 'preview', 'backup': (source, 'kitchen.json')})
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True)[:180])
        match = re.search(rb'name="basis" value="([0-9a-f]+)"', response.data)
        self.assertIsNotNone(match)
        return match[1].decode()
