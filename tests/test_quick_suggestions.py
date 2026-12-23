"""Test the private Ask history and shortcut index."""
import json
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from app.core import quick_suggestions, storage
from app.core.assistant_workspace import AssistantWorkspace, WireReply, TitledWireReplyWithIdeas
from app.core.households import Households
from app.core.model_manager import ModelManager

if __package__:
    from .rb_database import KitchenTestCase
else:
    from rb_database import KitchenTestCase


class QuickSuggestionsTests(KitchenTestCase):
    def suggestions(self, client=None):
        response = self.get('/api/quick-suggestions', client)
        self.assertEqual(response.status_code, 200)
        self.assertIn('no-store', response.headers['Cache-Control'])
        return response.get_json()

    def ask(self, text, context=None, client=None):
        return self.api('/api/conversations/new/messages',
                        {'message': text, 'model_id': 'builtin', 'context': context or {}}, client)

    def test_ai_ideas_are_collected_once_with_an_existing_reply(self):
        self.register()
        self.post('/settings/kitchen', form={'includes_ai_sources': 'yes', 'ai_use_history': 'on'})
        prompt = {'message': 'Make a chickpea lunch', 'model_id': 'test', 'context': {'history': True}}
        reply = {'reply': 'Try roast chickpeas.', 'actions': [],
                 'next_chat_ideas': ['Plan crunchy chickpea lunches', 'Make citrus iced tea',
                                     'Make citrus iced tea', 'https://outside.example']}
        with patch.object(ModelManager, 'choose', return_value='test'), \
                patch.object(ModelManager, 'generate', return_value=reply) as provider:
            first = self.api('/api/conversations/new/messages', prompt)
            self.assertIs(provider.call_args.kwargs['schema'], TitledWireReplyWithIdeas)
            self.assertNotIn('next_chat_ideas', first['messages'][-1])
            self.assertEqual(self.suggestions()['ideas'], reply['next_chat_ideas'][:2])
            provider.assert_called_once()
            self.api(f"/api/conversations/{first['id']}/messages", prompt)
            self.assertIs(provider.call_args.kwargs['schema'], WireReply)
            self.assertEqual(provider.call_count, 2)
        self.post('/settings/kitchen', form={'includes_sources': '1'})
        self.assertEqual(self.suggestions()['ideas'], [])
        self.post('/settings/kitchen', form={'includes_sources': '1', 'use_history': 'on'})
        self.assertEqual(self.suggestions()['ideas'], [])

    def test_pick_up_recent_chat_and_open_fresh_after_six_hours(self):
        owner = self.register()
        now = datetime.now(timezone.utc)
        chat = self.ask('Add iced tea for tomorrow')
        path = self.state / 'users' / owner / 'conversations.json'
        reply = self.post('/api/conversations', {})
        self.assertEqual(reply.status_code, 201)
        blank = reply.get_json()
        self.assertEqual(self.get('/api/quick-suggestions?resume=1').get_json()['conversation']['id'], chat['id'])
        self.assertNotIn('conversation', self.suggestions())
        rows = storage.read_json(path, [])
        self.assertEqual(rows[0]['id'], blank['id'])
        rows[1]['messages'][-1]['created_at'] = (now - timedelta(hours=6, seconds=1)).isoformat()
        rows[1]['updated_at'] = now.isoformat()
        storage.write_json(path, rows)
        self.assertIsNone(self.get('/api/quick-suggestions?resume=1').get_json()['conversation'])
        self.assertEqual(len(self.get('/api/conversations').get_json()), 2)

    def test_only_successful_turns_rank_curated_prompts_without_chats_on_home(self):
        self.assertEqual(self.get('/api/quick-suggestions').status_code, 401)
        account = self.register()
        before = self.suggestions()
        self.assertEqual(before['personal_count'], 0)
        with patch.object(ModelManager, 'generate', side_effect=AssertionError('no inference')):
            request = {'message': 'Make me a StrawberrySecret smoothie', 'model_id': 'builtin',
                       'request_id': uuid.uuid4().hex}
            saved = self.api('/api/conversations/new/messages', request)
            self.assertEqual(self.api('/api/conversations/new/messages', request), saved)
            self.ask('A fresh mango smoothie')
            self.ask('Make me an espresso')
            with patch.object(AssistantWorkspace, 'conversations', side_effect=AssertionError('no archive read')):
                ideas = self.suggestions()
                page = self.get('/')
        self.assertEqual(ideas['labels'][:2], ['Smoothie', 'Coffee break'])
        self.assertCountEqual(before['labels'], ideas['labels'])
        self.assertEqual(ideas['personal_count'], 2)
        self.assertEqual(page.status_code, 200)
        self.assertLess(page.data.index(b'>Smoothie<'), page.data.index(b'>Dinner in 20<'))
        index = storage.read_json(self.state / 'users' / account / f'quick_topics_{account}.json', [])
        self.assertEqual(len(index), 3)
        self.assertNotIn('StrawberrySecret', json.dumps([index, ideas]) + page.get_data(as_text=True))

    def test_opt_out_failure_and_pasted_recipes_do_not_influence_ideas(self):
        self.register()
        self.ask('A mango smoothie', {'history': False})
        self.ask('No coffee or dessert')
        self.ask('Sunday pasta\n' + 'lots of ingredients ' * 50)
        with patch.object(AssistantWorkspace, '_respond', side_effect=ValueError('temporary failure')):
            response = self.post('/api/conversations/new/messages', {'message': 'Make soup'})
            self.assertEqual(response.status_code, 400)
        self.assertEqual(self.suggestions()['personal_count'], 0)
        prefs = {'includes_sources': '1', 'long_term_preferences': 'I like coffee. Avoid pasta.'}
        self.post('/settings/kitchen', form={**prefs, 'use_preferences': 'on'})
        self.ask('Make soup')
        ideas = self.suggestions()
        self.assertEqual(ideas['personal_count'], 1)
        self.assertEqual(ideas['labels'][0], 'Coffee break')
        self.post('/settings/kitchen', form={**prefs, 'use_history': 'on'})
        self.assertEqual(self.suggestions()['personal_count'], 0)

    def test_delete_and_age_retire_signals(self):
        self.register()
        soup = self.ask('Make tomato soup')
        self.ask('Make pasta')
        with self.client.session_transaction() as session:
            headers = {'X-CSRF-Token': session['csrf_token']}
        response = self.client.delete('/api/conversations/' + soup['id'], headers=headers, base_url=self.origin)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.suggestions()['personal_count'], 1)
        self.assertEqual(self.suggestions()['labels'][0], 'Pasta night')
        with patch.object(quick_suggestions, '_WINDOW', 0):
            self.assertEqual(self.suggestions()['personal_count'], 0)
        self.post('/settings/kitchen', form={'includes_sources': '1'})
        self.post('/settings/kitchen', form={'includes_sources': '1', 'use_history': 'on'})
        self.assertEqual(self.suggestions()['personal_count'], 0)

    def test_missing_optional_storage_never_blocks_home_or_chat(self):
        account = self.register()
        path = self.state / 'users' / account / f'quick_topics_{account}.json'
        storage.write_text(path, '{corrupt')
        self.assertEqual(self.suggestions()['personal_count'], 0)
        self.ask('Make some soup')
        self.assertEqual(self.suggestions()['labels'][0], 'Cozy soup')
        with patch.object(quick_suggestions, 'read_json', side_effect=OSError('unavailable')):
            self.assertEqual(self.get('/').status_code, 200)
            self.assertEqual(self.suggestions()['personal_count'], 0)
            self.ask('Make coffee')
        with patch.object(quick_suggestions, 'write_json', side_effect=OSError('unavailable')):
            self.ask('Make a smoothie')
        self.assertEqual(len(self.get('/api/conversations').get_json()), 3)
        self.assertEqual(self.suggestions()['labels'][0], 'Cozy soup')

    def test_reset_clears_topics_separately_from_saved_conversations(self):
        account = self.register()
        for target in ('history', 'ideas_prefs', 'all'):
            self.ask('Make a smoothie')
            self.assertEqual(self.suggestions()['personal_count'], 1)
            self.assertEqual(self.post('/settings/data/delete', form={'target': target}).status_code, 302)
            self.assertEqual(self.suggestions()['personal_count'], 0)
        self.assertEqual(len(self.get('/api/conversations').get_json()), 3)
        self.ask('Make a smoothie')
        self.assertTrue(self.server.user_manager.delete_user(account))
        path = self.state / 'users' / account / f'quick_topics_{account}.json'
        self.assertIsNone(storage.read_json(path, None))

    def test_shared_kitchen_members_never_share_shortcut_memory(self):
        owner = self.register()
        self.ask('Make a smoothie')
        viewer = self.app.test_client()
        self.get('/login', viewer)
        member = self.register(viewer, email=f'{uuid.uuid4().hex}@example.test')
        self.ask('Make coffee', client=viewer)
        token = Households(self.home).invite(owner, member, 'viewer', 'Weekend')
        self.post('/household', form={'action': 'accept', 'token': token}, client=viewer)
        ideas = self.suggestions(viewer)
        self.assertEqual((ideas['account'], ideas['kitchen'], ideas['personal_count']), (member, owner, 0))
        self.ask('Make salad', client=viewer)
        self.assertEqual(self.suggestions(viewer)['labels'][0], 'Fresh salad')
        self.assertEqual(self.suggestions()['labels'][0], 'Smoothie')
        self.post('/household', form={'action': 'switch', 'kitchen_id': member}, client=viewer)
        self.assertEqual(self.suggestions(viewer)['labels'][0], 'Coffee break')
