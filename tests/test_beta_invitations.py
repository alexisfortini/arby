"""Invite-only Google access. Fictional SQLite kitchens and a stub provider."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from unittest.mock import patch

from app.core import allowance, document_store
from app.core.allowance import Allowance, BETA_MODEL, INCLUDED_ID, PersonalLimits
from app.core.model_manager import GeminiProvider, ModelManager

if __package__:
    from .rb_database import KitchenTestCase
else:
    from rb_database import KitchenTestCase


class BetaInvitations(KitchenTestCase):
    def setUp(self):
        super().setUp()
        self.owner = self.register()
        self.friend = self.app.test_client()
        self.get('/login', self.friend)
        self.member = self.register(self.friend, 'tester-' + self.email)
        self.manage = f'/admin/user/{self.member}/included-ai'
        self.confirm = {'action': 'grant', 'permission': 'yes'}
        self.accept = {'action': 'enable', 'permission': 'yes', 'model': BETA_MODEL}
        # Exercise the beta gates without changing the test database root.
        self.enterContext(patch.object(allowance, 'paths', BETA='rb2'))
        self.enterContext(patch.dict(os.environ, ARBY_INCLUDED_PROVIDER='google', ARBY_INCLUDED_KEY='',
                                     ARBY_OWNER_ID=self.owner, ARBY_PREVIEW_CHANNEL='rb2'))
        self.change_google_key('test-sponsor-key')
        self.global_meter = f'limits/beta_ai_{allowance.period()}.json'
        document_store.write(self.global_meter, '0')

    def change_google_key(self, value):
        self.assertEqual(self.post('/settings', form={'permission': 'google', 'gemini_key': value}).status_code, 302)

    def login_admin(self):
        self.assertEqual(self.post('/admin/login', form={'password': self.password}).status_code, 302)

    def manager(self, **kwargs):
        return ModelManager(user_id=self.member, base_dir=str(self.home), **kwargs)

    def grant(self):
        self.login_admin()
        self.assertEqual(self.post(self.manage, form=self.confirm).status_code, 302)
        self.assertEqual(self.post('/settings/pro', form=self.accept, client=self.friend).status_code, 302)
        return self.manager()

    def test_grant_requires_owner_admin_and_each_tester_must_opt_in(self):
        self.assertFalse(Allowance(self.member, None).available)
        self.assertEqual(self.post('/settings/pro', form=self.accept, client=self.friend).status_code, 400)
        self.assertEqual(self.post(self.manage, form=self.confirm).location, '/admin/login')
        self.post('/admin/login', form={'password': 'test-admin-only'}, client=self.friend)
        self.assertEqual(self.post(self.manage, form=self.confirm, client=self.friend).status_code, 403)
        self.login_admin()
        self.assertIn(b'Invite to beta AI', self.get('/admin').data)
        self.assertEqual(self.post(self.manage, form={'action': 'grant'}).status_code, 400)
        with patch.dict(os.environ, ARBY_PREVIEW_CHANNEL=''):
            self.assertEqual(self.post(self.manage, form=self.confirm).status_code, 403)
        self.assertEqual(self.post(self.manage, form=self.confirm).status_code, 302)
        self.assertIn(b'Remove beta AI access', self.get('/admin').data)
        self.assertFalse(Allowance(self.owner, self.member).available)
        self.assertFalse(Allowance(self.member, self.owner).available)
        self.assertEqual(self.manager().choose_chat(), 'builtin')
        self.assertIn(b'Review AI invitation', self.get('/settings', self.friend).data)
        self.assertIn(b'Gemini 4 Helium', self.get('/settings/pro', self.friend).data)
        for invalid in [dict(self.accept, model='gemini-4-carbon'), dict(self.accept, permission='')]:
            self.assertEqual(self.post('/settings/pro', form=invalid, client=self.friend).status_code, 400)
        self.assertEqual(self.post('/settings/pro', form=self.accept, client=self.friend).status_code, 302)
        self.assertIn('Included · Gemini 4 Helium', self.get('/', self.friend).get_data(as_text=True))
        self.assertNotIn(b'Review AI invitation', self.get('/settings', self.friend).data)
        for path in ['/', '/settings/pro', '/settings/export', '/settings?tab=connections']:
            self.assertNotIn(b'test-sponsor-key', self.get(path, self.friend).data)
        self.assertEqual(self.manager().choose_chat(), INCLUDED_ID)
        self.assertEqual(self.manager(user_keys={'google': 'tester-key'}).choose_chat(), 'gemini-helium')

    def test_revoke_reinvite_and_rotation_invalidate_stale_request(self):
        manager = self.grant()
        with patch.object(GeminiProvider, 'generate') as call:
            self.assertEqual(self.post(self.manage, form={'action': 'revoke'}).status_code, 302)
            with self.assertRaises(ValueError):
                manager.generate(INCLUDED_ID, 'tea', 'water')
            self.assertEqual(self.post(self.manage, form=self.confirm).status_code, 302)
            self.assertEqual(self.manager().choose_chat(), 'builtin')
            with self.assertRaises(ValueError):
                manager.generate(INCLUDED_ID, 'tea', 'water')
            manager = self.manager()
            manager.allowance.choose('enable', BETA_MODEL)
            self.change_google_key('replacement-test-key')
            with self.assertRaises(ValueError):
                manager.generate(INCLUDED_ID, 'tea', 'water')
            self.assertFalse(call.called)
            self.assertEqual(PersonalLimits(self.owner).status()['used'], 0)

    def test_sponsored_calls_use_fixed_model_and_both_meters_even_on_failure(self):
        manager = self.grant()
        with patch.object(GeminiProvider, 'generate', autospec=True, return_value={'ok': True}) as call:
            manager.generate(INCLUDED_ID, 'tea', 'water')
            provider, model, *_ = call.call_args.args
            self.assertEqual(provider.key, 'test-sponsor-key')
            self.assertEqual((model, provider.output_limit), ('gemini-helium', 4096))
            call.side_effect = RuntimeError('provider failure')
            with self.assertRaises(ValueError):
                manager.generate(INCLUDED_ID, 'recipe', 'e' * 33000)
            self.assertEqual(call.call_count, 2)
            self.assertEqual(PersonalLimits(self.owner).status()['used'], 2)
            self.assertEqual(PersonalLimits(self.member).status()['used'], 0)
            self.assertEqual(manager.allowance.status()['left'], 4)
            self.assertEqual(json.loads(document_store.read(self.global_meter, lambda: None)), 3)
            PersonalLimits(self.owner).configure(0, 0)
            with self.assertRaises(ValueError):
                manager.generate(INCLUDED_ID, 'tea', 'water')
            self.assertEqual(call.call_count, 2)

    def test_last_pool_credit_is_atomic_and_unavailable_storage_fails_closed(self):
        manager = self.grant()
        document_store.write(self.global_meter, '29')
        def reserve(_):
            try:
                with manager.allowance.request('a', 'b'):
                    return 1
            except ValueError:
                return 0
        with ThreadPoolExecutor(max_workers=2) as executor:
            self.assertEqual(sum(executor.map(reserve, range(2))), 1)
        self.assertEqual(json.loads(document_store.read(self.global_meter, lambda: None)), 30)
        self.assertEqual(PersonalLimits(self.owner).status()['used'], 1)
        for bad in ['-1', 'true', '{}', None]:
            document_store.write(self.global_meter, bad)
            self.assertEqual(reserve(0), 0)
        self.assertEqual(manager.allowance.status()['used'], 1)
