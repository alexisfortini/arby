"""Invite-only sponsored access. Fictional SQLite kitchens and a stub provider."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from unittest.mock import patch

from bs4 import BeautifulSoup
from app.core import allowance, document_store, sponsored_budget as budget, sponsored_rates as rates
from app.core.allowance import Allowance, BETA_MODEL, INCLUDED_ID, PersonalLimits
from app.core.model_manager import GeminiProvider, ModelManager, OpenAIProvider, AnthropicProvider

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
        # Exercise the beta gates without changing the test database root.
        self.enterContext(patch.object(allowance, 'paths', BETA='rb2'))
        self.enterContext(patch.dict(os.environ, ARBY_INCLUDED_PROVIDER='google', ARBY_INCLUDED_KEY='',
                                     ARBY_OWNER_ID=self.owner, ARBY_PREVIEW_CHANNEL='rb2'))
        self.change_google_key('test-sponsor-key')
        self.global_meter = f'limits/beta_spending_{allowance.period()}.json'
        document_store.write(self.global_meter, json.dumps(dict(usage={}, holds={}, paused=False)))

    @property
    def accept(self):
        return dict(action='enable', permission='yes', model=BETA_MODEL,
                    invitation=Allowance(self.member, None).invitation or '')

    def change_google_key(self, value):
        self.assertEqual(self.post('/settings', form={'permission': 'google', 'gemini_key': value}).status_code, 302)

    def login_admin(self):
        self.assertEqual(self.post('/admin/login', form={'password': self.password}).status_code, 302)

        page = BeautifulSoup(self.get('/admin').data, 'html.parser')
        self.confirm['offer'] = page.select_one('input[name="offer"]')['value']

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
        self.assertEqual(self.post('/settings/pro', form=dict(self.accept, invitation='stale'), client=self.friend).status_code, 400)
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

    def test_missing_usage_reserves_without_retry_and_owner_pause_stops_further_calls(self):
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
            self.assertEqual(PersonalLimits(self.owner).status()['used'], 0)
            self.assertEqual(PersonalLimits(self.member).status()['used'], 0)
            expected = rates.reserve(model, 'tea', 'water') + rates.reserve(model, 'recipe', 'e' * 33000)
            self.assertEqual(self.ledger().total(self.member), (expected, expected))
            self.assertIn(b'unconfirmed calls', self.get('/admin').data)
            PersonalLimits(self.owner).configure(0, 0)
            with self.assertRaises(ValueError):
                manager.generate(INCLUDED_ID, 'tea', 'water')
            self.assertEqual(call.call_count, 2)

    def ledger(self):
        return budget.Budget(document_store.UnitOfWork(), allowance.period())

    def test_final_usage_is_charged_once_even_after_a_parse_error_or_rollover(self):
        manager = self.grant()
        seen = {}
        def charged(provider, model, *args, **kwargs):
            seen['report'] = provider.usage_callback
            provider.usage_callback(input_tokens=2000, output_tokens=500, cached_tokens=250)
            raise RuntimeError('invalid response')
        with patch.object(GeminiProvider, 'generate', autospec=True, side_effect=charged):
            with self.assertRaises(ValueError):
                manager.generate(INCLUDED_ID, 'tea', 'water')
        amount = rates.cost(BETA_MODEL, input_tokens=2000, output_tokens=500, cached_tokens=250)
        self.assertEqual(self.ledger().total(self.member), (amount, 0))
        seen['report'](input_tokens=1000, output_tokens=400)
        self.assertEqual(self.ledger().total(self.member), (amount, 0))
        with patch.object(GeminiProvider, 'generate', autospec=True, return_value={}) as send:
            manager.generate(INCLUDED_ID, 'tea', 'water')
            delayed = send.call_args.args[0].usage_callback
        with patch.object(allowance, 'period', return_value='2030-04'):
            delayed(input_tokens=2000, output_tokens=500, cached_tokens=250)
            self.assertEqual(self.ledger().total(self.member), (0, 0))
        self.assertEqual(self.ledger().total(self.member), (2 * amount, 0))
        self.assertIn(b'4000 input', self.get('/admin').data)
        self.assertIn(b'Usage by model', self.get('/settings/pro', self.friend).data)

    def test_cap_race_warning_reinvite_and_invalid_storage(self):
        manager = self.grant()
        hold = rates.reserve(BETA_MODEL, 'a', 'b')
        self.ledger().hold(self.member, BETA_MODEL, budget.PERSON - hold)
        self.assertTrue(manager.allowance.status()['warning'])
        self.assertIn(b'last 20%', self.get('/settings/pro', self.friend).data)
        def reserve(_):
            try:
                with manager.allowance.request('a', 'b', provider_class=GeminiProvider):
                    return 1
            except ValueError:
                return 0
        with ThreadPoolExecutor(max_workers=2) as executor:
            self.assertEqual(sum(executor.map(reserve, range(2))), 1)
        self.assertEqual(self.ledger().total(self.member)[0], budget.PERSON)
        self.assertEqual(self.post(self.manage, form={'action':'revoke'}).status_code, 302)
        self.assertEqual(self.grant().allowance.status()['left'], 0)
        with patch.object(GeminiProvider, 'generate') as send:
            with self.assertRaises(ValueError):
                self.manager().generate(INCLUDED_ID, 'a', 'b')
            send.assert_not_called()
        for bad in ['-1', 'true', '{}', None, '{"usage":{},"holds":{},"paused":-1}']:
            document_store.write(self.global_meter, bad)
            self.assertEqual(reserve(0), 0)
            self.assertTrue(manager.allowance.status()['paused'])

    def test_sponsored_turn_and_rating_with_low_credit_warning(self):
        manager = self.grant()
        self.ledger().hold(self.member, BETA_MODEL, budget.PERSON * 4 // 5)
        model = next(m for m in manager.get_available_models() if m['id'] == INCLUDED_ID)
        def respond(provider, model, *args, **kwargs):
            provider.usage_callback(input_tokens=1500, output_tokens=450)
            return {'reply':'Keep the stems in water.'}
        payload = dict(message='How do I keep my basil fresh?', model_id=INCLUDED_ID,
                       context=dict(providerOptIn=True, expectedRecipient=model['recipient']))
        with patch.object(GeminiProvider, 'generate', autospec=True, side_effect=respond) as send:
            result = self.api('/api/conversations/new/messages', payload, self.friend)
            self.assertTrue(0 < result['credits_left'] < 40)
            msg = result['messages'][-1]
            self.assertEqual(msg['answered_by']['model'], BETA_MODEL)
            self.assertEqual(send.call_args.kwargs['effort'], 'medium')
            vote = f"/api/conversations/{result['id']}/messages/{msg['id']}/rating"
            self.api(vote, dict(rating='up'), self.friend)
            self.assertIn(b'1 helpful', self.get('/admin').data)
            self.assertEqual(send.call_count, 1)
            self.assertNotIn('credits_left', self.get('/api/conversations/' + result['id'], self.friend).get_json())

    def test_pool_and_individual_provider_caps(self):
        for member in ('one', 'two'):
            self.ledger().hold(member, 'gpt-6.2-sol', budget.PERSON)
        with self.assertRaises(ValueError):
            self.ledger().hold('three', 'gpt-6.2-sol', budget.PERSON)
        for member in ('three', 'four'):
            self.ledger().hold(member, BETA_MODEL, budget.PERSON)
        with self.assertRaises(ValueError):
            self.ledger().hold('five', BETA_MODEL, 1)
        self.assertEqual(self.ledger().total()[0], 8 * rates.DOLLAR)

    def test_shared_sponsored_budget_all_providers_and_personal_key_override(self):
        for name, value in [('openai', 'sk-test-key'), ('anthropic', 'sk-ant-fixture'), ('xai', 'xai-fixture')]:
            response = self.post('/settings', form={'permission':name, name + '_key':value})
            self.assertEqual(response.status_code, 302)
        manager = self.grant()
        choices = manager.allowance.sponsored_models
        self.assertEqual({m[0] for m in choices.values()}, set(rates.RATES))
        self.assertEqual(manager.choose_chat(), INCLUDED_ID)
        self.assertIn(b'Included', self.get('/chat', self.friend).data)
        expected = 0
        def consume(provider, model, *args, **kwargs):
            provider.usage_callback(input_tokens=1500, output_tokens=450, cached_tokens=0)
            return {'ok':True}
        with patch.object(GeminiProvider, 'generate', autospec=True, side_effect=consume), \
                patch.object(OpenAIProvider, 'generate', autospec=True, side_effect=consume), \
                patch.object(AnthropicProvider, 'generate', autospec=True, side_effect=consume):
            for alias, (model, provider, label) in choices.items():
                self.assertEqual(manager.choose_chat(alias), alias)
                manager.generate(alias, 'test', 'prompt')
                expected += rates.cost(model, input_tokens=1500, output_tokens=450)
                self.assertEqual(self.ledger().total(self.member), (expected, 0))
            with self.assertRaises(ValueError):
                manager.generate('arby-included:openai:unknown', 'test', 'prompt')
            with self.assertRaises(ValueError):
                manager.add_custom_model('arby-included:google:gemini-4-neon', 'custom', 'google')
        own = self.manager(user_keys={'openai':'personal'})
        included = {m['provider'] for m in own.get_available_models() if m.get('included')}
        self.assertEqual(included, {'google', 'anthropic', 'xai'})
        with self.assertRaises(ValueError):
            own.generate('arby-included:openai:gpt-6.2-sol', 'test', 'prompt')
        self.assertIn(b'Included', self.get('/chat', self.friend).data)
        raw = document_store.read(self.global_meter, lambda: None)
        for secret in [self.member, 'test-sponsor-key', 'sk-test-key', 'prompt']:
            self.assertNotIn(secret, raw)
