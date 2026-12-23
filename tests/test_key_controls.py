"""No network or real credentials. Check the controls as a signed-in member."""
import os
from unittest.mock import patch

from bs4 import BeautifulSoup

from app.core import credentials
from app.core.allowance import INCLUDED_ID, PersonalLimits
from app.core.model_manager import GeminiProvider, ModelManager, OpenAIProvider

if __package__:
    from .rb_database import KitchenTestCase
else:
    from rb_database import KitchenTestCase


class PersonalControlTests(KitchenTestCase):
    def setUp(self):
        super().setUp()
        self.uid = self.register()
        self.limits = PersonalLimits(self.uid)

    def connect(self):
        secret = 'sk-test-only-not-a-real-provider-key'
        response = self.post('/settings', form={'permission': 'openai', 'openai_key': secret})
        self.assertEqual(response.status_code, 302)
        for url in ('/settings?tab=models','/settings?tab=connections','/settings/export'):
            self.assertNotIn(secret.encode(), self.get(url).data)

    def test_connection_destination_and_permission(self):
        for key in ('sk-ant-demo', 'xai-example', 'AIzaTest', 'sk-a secret', 'sk-fake\npaste'):
            r = self.post('/settings', form={'permission': 'openai', 'openai_key': key})
            self.assertEqual(r.status_code, 400)
            self.assertNotIn(key.encode(), r.data)
        self.assertEqual(self.post('/settings', form={'openai_key': 'sk-example'}).status_code, 400)
        self.assertIn(b'Add API key', self.get('/settings?tab=connections').data)

    def test_agent_defaults_to_helium_at_medium_and_honors_a_new_pin(self):
        key = 'AIza-local-fixture'
        response = self.post('/settings', form={'permission':'google', 'gemini_key':key})
        self.assertEqual(response.status_code, 302)
        self.assert_agent_models('gemini-helium')
        manager = ModelManager(user_id=self.uid, base_dir=str(self.home), user_keys={'google':key})
        manager.save_config({'core_model':'gemini-4-hydrogen'})
        selected = self.assert_agent_models('gemini-helium')
        context = {'providerOptIn': True, 'expectedRecipient': selected['data-recipient']}
        with patch.object(GeminiProvider, 'generate', return_value={'reply':'Try mint tea.', 'actions':[]}) as send:
            for effort in (None, 'low', 'high'):
                reply = self.api('/api/conversations/new/messages', {
                    'message':'Tell me a joke about mint.',
                    'model_id':'gemini-helium', 'context':{**context, 'effort':effort},
                })
                self.assertEqual(send.call_args.kwargs['effort'], effort or 'medium')
                self.assertEqual(reply['messages'][-1]['effort'], effort or 'medium')
            self.assertEqual(self.post('/api/conversations/new/messages', {
                'message':'Another joke', 'model_id':'gemini-helium', 'context':{**context, 'effort':['high']},
            }).status_code, 400)
            self.assertEqual(send.call_count, 3)
        self.api('/settings/assistant', {'core_model':'gemini-4-hydrogen'})
        self.assert_agent_models('gemini-4-hydrogen')
        self.api('/settings/assistant', {'core_model':'gemini-4-neon'})
        page = BeautifulSoup(self.get('/chat?new=1').data, 'html.parser')
        self.assertEqual(page.select_one('#chatModel option[selected]')['value'], 'gemini-4-neon')

    def test_live_helium_uses_low_without_replacing_typed_effort(self):
        self.post('/settings', form={'permission':'google', 'gemini_key':'AIza-local-fixture'})
        selected = self.assert_agent_models('gemini-helium')
        context = {'providerOptIn':True, 'expectedRecipient':selected['data-recipient'], 'live':True}
        with patch.object(GeminiProvider, 'generate', return_value={'reply':'Try mint tea.', 'actions':[]}) as send:
            for extra, spoken, typed in (({}, 'low', 'medium'), ({'effort':'low','typedEffort':'high'}, 'low', 'high')):
                reply = self.api('/api/conversations/new/messages', {
                    'message':'Tell me a joke about mint.', 'model_id':'gemini-helium', 'context':{**context, **extra},
                })
                self.assertEqual(send.call_args.kwargs['effort'], spoken)
                self.assertNotIn('typed_effort', send.call_args.kwargs)
                self.assertEqual(reply['messages'][-1]['effort'], spoken)
                self.assertEqual(reply['messages'][-1]['typed_effort'], typed)
            self.assertEqual(self.post('/api/conversations/new/messages', {
                'message':'Another joke', 'model_id':'gemini-helium', 'context':{**context, 'typedEffort':['high']},
            }).status_code, 400)
            self.assertEqual(send.call_count, 2)

    def test_chat_menu_follows_connected_models_and_latest_stable_grok(self):
        from app.web.kitchen import engine_options
        from app.core.storage import write_json

        manager = ModelManager(user_id=self.uid, base_dir=str(self.home),
                               user_keys=dict.fromkeys(('google', 'openai', 'anthropic', 'xai'), 'fixture'))
        def visible():
            return [m['id'] for m in engine_options(manager, for_chat=True) if m['curated']]
        picks = ['gemini-helium', 'gemini-4-hydrogen', 'gemini-4-neon', 'gemini-4-carbon',
                 'gpt-6.3-astra', 'gpt-6.2-sol', 'gpt-6.1-terra',
                 'claude-sonnet-5-5', 'claude-opus-5-5', 'claude-fable-5-2']
        self.assertEqual(visible(), picks + ['grok-4.7'])
        self.assertEqual(manager.choose_chat(), 'gemini-helium')
        self.assertEqual(manager.choose_chat('gemini-4-neon'), 'gemini-4-neon')
        versions = ['grok-4.20','grok-4.7','grok-5-preview','grok-9-image','grok-6-0709']
        def discovered():
            write_json(manager.catalog_path, {'xai':{'models':{mid:mid for mid in versions}}})
        discovered()
        self.assertEqual(visible(), picks + ['grok-4.7'])
        versions.extend(['grok-4.10','grok-4.9'])
        discovered()
        self.assertEqual(visible(), picks + ['grok-4.10'])
        versions.append('grok-5')
        discovered()
        self.assertEqual(visible(), picks + ['grok-5'])
        manager.save_config({'hidden_ids':['gemini-helium','grok-5']})
        self.assertEqual(visible(), picks[1:] + ['grok-4.10'])
        self.assertEqual(manager.choose_chat(), 'gemini-4-hydrogen')

    def assert_agent_models(self, default):
        page = BeautifulSoup(self.get('/chat?new=1').data, 'html.parser')
        menu = page.select_one('#chatModel')
        self.assertEqual([o['value'] for o in menu.select('option:not([hidden])')],
                         ['builtin', 'gemini-helium', 'gemini-4-hydrogen', 'gemini-4-neon', 'gemini-4-carbon'])
        self.assertEqual(menu.select_one('option[value="gemini-helium"]').get_text(strip=True), 'Gemini 4 Helium')
        self.assertEqual(page.select_one('#chatEffort option[selected]')['value'], 'medium')
        selected = menu.select_one('option[selected]')
        self.assertEqual(selected['value'], default)
        return selected

    def test_personal_connection_uses_every_model_once_and_protects_shared_credits(self):
        with patch.dict(os.environ, ARBY_INCLUDED_PROVIDER='openai', ARBY_AI_FREE_KITCHENS=self.uid,
                        ARBY_INCLUDED_KEY='host-fixture'):
            manager = ModelManager(user_id=self.uid, base_dir=str(self.home), user_keys={'openai':'personal'})
            pool = manager.allowance
            form = {'action':'enable','model':pool.model,'permission':'yes'}
            self.assertEqual(self.post('/settings/pro', form=form).status_code, 302)
            self.assertIn(INCLUDED_ID.encode(), self.get('/').data)
            self.connect()
            self.assertEqual(manager.choose(), 'gpt-6-luna')
            self.assertEqual(self.post('/settings/pro', form=form).status_code, 400)
            self.assertIn(b'Shared credits stay untouched', self.get('/settings/pro').data)
            self.assertNotIn(b'Enable included AI', self.get('/settings/pro').data)
            for route, selector in [('/', '#chatModel'),
                                    ('/settings?tab=models','#assistantSettings select[name=core_model]'),
                                    ('/library/import-review?kind=text','#importModel')]:
                page = BeautifulSoup(self.get(route).data, 'html.parser')
                menu = page.select_one(selector)
                self.assertIsNotNone(menu, route)
                ids = [o['value'] for o in menu.select('option')]
                self.assertEqual(ids.count('gpt-6-luna'), 1)
                self.assertIn('gpt-6.1-terra', ids)
                self.assertNotIn(INCLUDED_ID, ids)
                if route == '/':
                    self.assertNotIn('auto', ids)
                    self.assertEqual(menu.select_one('option[selected]')['value'], 'gpt-6.1-terra')
                    self.assertTrue(menu.select_one('option[value="gpt-6-luna"]').has_attr('hidden'))
            with patch.object(OpenAIProvider, 'generate', autospec=True, return_value={'name':'Tea'}) as send:
                with self.assertRaises(ValueError):
                    manager.generate(INCLUDED_ID, 'recipe', 'text')
                with self.assertRaises(ValueError):
                    manager.generate_image(INCLUDED_ID, 'recipe', b'jpg', None)
                send.assert_not_called()
                for mid in ('gpt-6-luna','gpt-6.1-terra'):
                    manager.generate(mid, 'recipe', 'text')
                    self.assertEqual(send.call_args.args[0].key, 'personal')
                self.assertEqual(send.call_count, 2)
            self.assertEqual(pool.status()['left'], 5)
            self.assertEqual(self.limits.status()['used'], 2)
            self.assertEqual(self.post('/settings', form={'openai_key': ''}).status_code, 302)
            self.assertIn(INCLUDED_ID.encode(), self.get('/').data)
            self.assertEqual(self.limits.status()['used'], 2)

    def test_pinned_shared_model_is_not_rebilled_to_a_personal_key(self):
        with patch.dict(os.environ, ARBY_INCLUDED_PROVIDER='openai', ARBY_AI_FREE_KITCHENS=self.uid,
                        ARBY_INCLUDED_KEY='host-fixture'):
            pool = ModelManager(user_id=self.uid, base_dir=str(self.home)).allowance
            pool.choose('enable', pool.model)
            self.api('/settings/assistant', {'core_model':INCLUDED_ID})
            self.connect()
            manager = ModelManager(user_id=self.uid, base_dir=str(self.home), user_keys={'openai':'personal'})
            self.assertEqual(manager.choose(), 'builtin')
            with self.assertRaises(ValueError):
                manager.choose(INCLUDED_ID)
            settings = BeautifulSoup(self.get('/settings?tab=models').data, 'html.parser')
            self.assertIsNotNone(settings.select_one('select[name=core_model] option[selected][disabled]'))
            self.api('/settings/assistant', {'librarian_model':'gpt-6-luna'})
            self.assertEqual(manager.load_config()['core_model'], INCLUDED_ID)
            self.assertEqual(manager.choose(), 'builtin')
            self.api('/settings/assistant', {'core_model':'auto'})
            self.assertEqual(manager.choose(), 'gpt-6-luna')
            self.assertEqual(self.limits.status()['used'], 0)

    def test_unrelated_provider_grant_remains_available(self):
        with patch.dict(os.environ, ARBY_INCLUDED_PROVIDER='google', ARBY_AI_FREE_KITCHENS=self.uid,
                        ARBY_INCLUDED_KEY='host-fixture'):
            self.connect()
            manager = ModelManager(user_id=self.uid, base_dir=str(self.home), user_keys={'openai':'personal'})
            manager.allowance.choose('enable', manager.allowance.model)
            self.assertEqual(manager.choose(INCLUDED_ID), INCLUDED_ID)
            self.assertEqual(manager.choose('gpt-6-luna'), 'gpt-6-luna')
            self.assertIn(INCLUDED_ID.encode(), self.get('/').data)

    def test_first_connection_can_enable_personal_sources_without_replacing_saved_choices(self):
        from app.core.model_context import SOURCE_FIELDS
        from app.core.storage import read_json
        prefs = self.state / 'users' / self.uid / 'preferences.json'
        form = {'permission':'openai', 'openai_key':'sk-example', 'source_defaults':'reviewed'}
        self.assertEqual(self.post('/settings', form={**form, 'use_own_sources':'yes'}).status_code,302)
        selected = read_json(prefs, {})['ai_sources'][self.uid]
        self.assertEqual(selected, {field: True for field, _ in SOURCE_FIELDS.values()})
        self.assertEqual(self.post('/settings/kitchen', form={'includes_ai_sources':'yes'}).status_code,302)
        self.assertEqual(self.post('/settings', form={**form, 'use_own_sources':'yes'}).status_code,302)
        self.assertEqual(read_json(prefs, {})['ai_sources'][self.uid], dict.fromkeys(selected, False))

    def test_limits_persist_and_protect_increases(self):
        self.connect()
        self.limits.reserve()
        with self.client.session_transaction() as s:
            s.pop('verified_at', None)
        self.assertEqual(self.post('/settings', form={'openai_key': ''}).status_code, 400)
        url = '/settings/ai-limits'
        self.assertEqual(self.post(url, form={'action':'pause'}).status_code, 302)
        self.assertTrue(self.limits.status()['paused'])
        up = dict(daily='2', monthly='4')
        for password in ('', 'wrong'):
            self.assertEqual(self.post(url, form={**up, 'current_password':password}).status_code,400)
        self.assertTrue(self.limits.status()['paused'])
        self.assertEqual(self.post(url, form={**up, 'current_password':self.password}).status_code,302)
        self.assertEqual(self.limits.status()['left'],1)
        self.assertEqual(self.post(url, form=dict(daily='9',monthly='31')).status_code,400)
        self.assertEqual(self.limits.status()['left'],1)
        self.assertEqual(self.post('/settings', form={'openai_key': ''}).status_code, 302)
        self.connect()
        self.assertEqual(self.limits.status()['left'],1)
        self.assertTrue(self.server.user_manager.wipe_user_data(self.uid)[0])
        self.assertEqual(self.limits.status()['left'],1)

    def test_only_reviewed_selected_models_are_tested(self):
        self.connect()
        self.limits.configure(1, 1)
        page = BeautifulSoup(self.get('/settings?tab=models').data,'html.parser')
        selected = [dict(model_id=x['data-test'],recipient=x['data-recipient']) for x in page.select('[data-test]')]
        self.assertGreaterEqual(len(selected),2)
        single = dict(selected[0],confirmed=True)
        multi = dict(confirmed=True,models=selected[:2])
        with patch.object(OpenAIProvider,'ping',return_value=None) as ping:
            for body in ({},dict(multi, confirmed=False),dict(multi,models=selected[:1]*2)):
                self.assertEqual(self.post('/api/test_all',body).status_code,400)
            self.assertEqual(self.post('/api/test_all',multi).status_code,429)
            self.assertEqual(self.post('/api/test_model',dict(single,recipient='old')).status_code,400)
            ping.assert_not_called()
            self.assertEqual(self.api('/api/test_model', single)['limits']['left'],0)
            self.assertEqual(self.post('/api/test_model',single).status_code,429)
            ping.assert_called_once()
        self.assertEqual(self.limits.status()['used'],1)

    def test_catalog_refresh_only_when_connected_and_stale(self):
        self.assertNotIn(b'model-catalog.js',self.get('/').data)
        self.connect()
        secret = 'sk-test-only-not-a-real-provider-key'
        with patch('app.core.model_catalog.fetch_models',return_value={'gpt-demo':'GPT demo'}) as read:
            for page in ['/', '/settings?tab=connections', '/settings?tab=models']:
                self.assertIn(b'data-refresh="1"', self.get(page).data)
            read.assert_not_called()
            for _ in range(2):
                result = self.api('/api/models/refresh', {'automatic':True})
                self.assertEqual(result['models'][0]['name'],'GPT demo')
                self.assertEqual(result['tested'],0)
                self.assertNotIn(secret,str(result))
            read.assert_called_once()
            self.assertNotIn(b'model-catalog.js',self.get('/').data)
            self.assertIn(b'GPT demo',self.get('/').data)
            self.assertEqual(self.limits.status()['used'],0)
            self.assertEqual(self.post('/settings',form={'permission':'openai','openai_key':'sk-new-demo'}).status_code,302)
            home = self.get('/').data
            self.assertIn(b'data-refresh="1"',home)
            self.assertNotIn(b'GPT demo',home)

    def test_beta_requires_independent_secret(self):
        try:
            with patch.dict(os.environ, K_SERVICE='cloud-test', ARBY_PREVIEW_CHANNEL='rb2', ARBY_CREDENTIAL_SECRET=''):
                with self.assertRaises(RuntimeError):
                    credentials.configure(b'old')
                os.environ['ARBY_CREDENTIAL_SECRET'] = 'example-value-' * 4
                credentials.configure(b'old')
                encrypted = credentials.seal('fake',self.uid,'xai')
                self.assertEqual(credentials.unlock(encrypted,self.uid,'xai'),'fake')
                self.assertIsNone(credentials.unlock(encrypted,self.uid,'google'))
                os.environ['ARBY_CREDENTIAL_SECRET'] = 'changed-value-' * 4
                credentials.configure(b'old')
                self.assertIsNone(credentials.unlock(encrypted,self.uid,'xai'))
        finally:
            credentials.configure(self.app.secret_key)
